"""Ausgefallenes Hygrometer: Rückfall auf den internen Fühler des Aqara E1."""

from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.heizplan.const import CONF_ROOMS, DOMAIN

SELECT = "select.thermostat_wohnzimmer_sensor"
NUMBER = "number.thermostat_wohnzimmer_external_temperature_input"
TEMP = "sensor.rk_wohnzimmer_temperature"
HUMIDITY = "sensor.rk_wohnzimmer_humidity"
LAST_SEEN = "sensor.rk_wohnzimmer_last_seen"
ROOM = {
    "id": "wohnzimmer", "name": "Wohnzimmer",
    "climate": "climate.thermostat_wohnzimmer", "temp_sensor": TEMP,
}


class Env:
    def __init__(self, hass, freezer):
        self.hass, self.freezer = hass, freezer
        self.follow = True  # Thermostat übernimmt die Auswahl sofort

    async def start(self):
        entry = MockConfigEntry(domain=DOMAIN, data={CONF_ROOMS: [ROOM]}, unique_id=DOMAIN)
        entry.add_to_hass(self.hass)
        assert await self.hass.config_entries.async_setup(entry.entry_id)
        await self.hass.async_block_till_done(wait_background_tasks=True)
        self.numbers = async_mock_service(self.hass, "number", "set_value")
        self.selects = []

        async def select_option(call):
            self.selects.append(call.data["option"])
            if self.follow:
                self.hass.states.async_set(SELECT, call.data["option"])

        self.hass.services.async_register("select", "select_option", select_option)

    async def tick(self, **delta):
        self.freezer.tick(timedelta(**delta))
        async_fire_time_changed(self.hass)
        await self.hass.async_block_till_done(wait_background_tasks=True)

    @property
    def status(self):
        return self.hass.data[DOMAIN].room_status("wohnzimmer")


@pytest.fixture
async def env(hass, freezer):
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-12-23 22:30:00+01:00")
    source = MockConfigEntry(domain="mqtt")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("mqtt", "rk_wohnzimmer")}
    )
    for entity_id in (TEMP, HUMIDITY, LAST_SEEN):
        name = entity_id.split(".")[1]
        entry = er.async_get(hass).async_get_or_create(
            "sensor", "mqtt", name, device_id=device.id, suggested_object_id=name
        )
        assert entry.entity_id == entity_id
    hass.states.async_set(ROOM["climate"], "heat", {"temperature": 21})
    hass.states.async_set(SELECT, "external")
    hass.states.async_set(NUMBER, "20")
    hass.states.async_set(TEMP, "23.1")
    hass.states.async_set(HUMIDITY, "45")
    env = Env(hass, freezer)
    await env.start()
    return env


async def test_frozen_value_falls_back_and_recovers(hass, env):
    await env.tick(minutes=119)
    assert env.selects == [] and env.numbers
    assert not env.status["sensor_fallback"]

    await env.tick(minutes=1)
    assert env.selects == ["internal"]
    assert env.status["sensor_fallback"]
    assert env.status["sensor_last_seen"] == "2026-12-23T22:30:00+01:00"

    # Der alte Wert wird nicht weiter gesendet und nicht zurück auf external gestellt.
    env.numbers.clear()
    for _ in range(10):
        await env.tick(minutes=1)
    assert env.numbers == [] and env.selects == ["internal"]

    hass.states.async_set(TEMP, "16.2")
    await env.tick(minutes=1)
    assert env.selects == ["internal", "external"]
    assert [c.data["value"] for c in env.numbers] == [16.2]
    assert not env.status["sensor_fallback"]
    assert env.status["sensor_last_seen"] is None
    assert env.status["sensor_resets"] == 0


async def test_constant_temperature_is_fine_while_device_reports(hass, env):
    for humidity in range(50, 56):
        await env.tick(minutes=59)
        hass.states.async_set(HUMIDITY, str(humidity))
        await env.tick(minutes=1)
    assert env.selects == [] and not env.status["sensor_fallback"]


async def test_last_seen_beats_cached_value_after_restart(hass, env):
    # Zwischengespeicherter Wert wirkt frisch, last_seen verrät den Ausfall.
    hass.states.async_set(LAST_SEEN, (dt_util.utcnow() - timedelta(hours=3)).isoformat())
    hass.states.async_set(TEMP, "23.1", force_update=True)
    await env.tick(minutes=1)
    assert env.selects == ["internal"]


async def test_recent_last_seen_keeps_external(hass, env):
    for _ in range(4):
        await env.tick(minutes=59)
        hass.states.async_set(LAST_SEEN, dt_util.utcnow().isoformat())
        await env.tick(minutes=1)
    assert env.selects == []


@pytest.mark.parametrize("bad", ["unavailable", "unknown", "nan", None])
async def test_missing_value_falls_back_after_grace(hass, env, bad):
    if bad is None:
        hass.states.async_remove(TEMP)
    else:
        hass.states.async_set(TEMP, bad)
    await env.tick(minutes=1)
    await env.tick(minutes=9)
    assert env.selects == []
    await env.tick(minutes=1)
    assert env.selects == ["internal"]


async def test_short_dropout_is_ignored(hass, env):
    hass.states.async_set(TEMP, "unavailable")
    await env.tick(minutes=5)
    hass.states.async_set(TEMP, "22")
    await env.tick(minutes=1)
    hass.states.async_set(TEMP, "unavailable")
    await env.tick(minutes=6)
    assert env.selects == []


async def test_stale_then_unavailable_stays_internal(hass, env):
    await env.tick(hours=2)
    hass.states.async_set(TEMP, "unavailable")
    await env.tick(minutes=1)
    assert env.selects == ["internal"] and env.status["sensor_fallback"]


async def test_slow_thermostat_is_not_counted_as_reset(hass, env):
    await env.tick(hours=2)
    env.follow = False
    hass.states.async_set(TEMP, "17")
    await env.tick(minutes=1)
    await env.tick(minutes=1)
    assert env.selects == ["internal", "external", "external"]
    env.numbers.clear()
    hass.states.async_set(SELECT, "external")
    await env.tick(minutes=1)
    assert [c.data["value"] for c in env.numbers] == [17.0]
    assert env.status["sensor_resets"] == 0

    # Ein echter Rücksprung wird danach wieder gezählt.
    hass.states.async_set(SELECT, "internal")
    await env.tick(minutes=1)
    assert env.status["sensor_resets"] == 1
