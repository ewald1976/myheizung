# Heizplan

Custom Integration für Home Assistant: Wochenpläne pro Raum, Ausnahmen, gemeinsame
Temperaturen für „Warm“ und „Nacht“ – bedienbar über eine einzige Dashboard-Karte.

## Funktionen

- **Wochenplan pro Raum**: Warm-Zeiträume pro Wochentag; außerhalb gilt „Nacht“.
- **Zwei Temperaturen für alle Räume**: Warm (Standard 23 °C) und Nacht (18 °C), in der Karte änderbar.
- **Ausnahmen** mit Zeitraum, Räumen, Modus und Notiz (z. B. Homeoffice, Urlaub, Besuch).
  Schnellaktionen in der Karte: „2 Std. warm“, „Heute kühl lassen“, „Zurück zum Plan“.
- **Manuelle Temperatur pro Raum**: Drei Presets (18/23/25 °C, in der Karte konfigurierbar) setzen
  sofort eine feste Temperatur – ohne Zeitraum wählen zu müssen. Bei aktivem Plan gilt sie bis
  zum nächsten planmäßigen Wechsel und springt dann automatisch zurück; „Zurück zum Plan“ beendet
  sie auch vorzeitig. Ist der Plan pausiert (z. B. weil noch kein verlässlicher Wochenplan
  feststeht), bleiben die Presets trotzdem nutzbar – die gewählte Temperatur bleibt dann einfach
  bestehen, bis man sie manuell ändert oder aufhebt.
- **Plan pro Raum pausieren** (z. B. im Sommer).
- **Handverstellung bleibt**: Heizplan setzt das Thermostat nur beim Wechsel Warm ↔ Nacht.
  Wer am Thermostat dreht, behält die Temperatur bis zum nächsten Wechsel.
- **Externer Temperatursensor (Aqara E1)**: Überträgt die Hygrometer-Temperatur (bei Änderung,
  spätestens alle 5 Minuten) und stellt `select.*_sensor` automatisch zurück auf `external`,
  wenn das Thermostat auf `internal` springt. Die Karte zeigt das 24 h lang als Hinweis an.
- **Rückfall bei ausgefallenem Hygrometer**: Kommt 2 Stunden lang kein Lebenszeichen oder ist
  der Wert 10 Minuten lang nicht verfügbar, stellt Heizplan `select.*_sensor` auf `internal` und
  zeigt das in der Karte an. Sobald das Hygrometer wieder sendet, geht es zurück auf `external`.
  Als Lebenszeichen zählen alle Messwerte des Geräts. Empfohlen ist zusätzlich `last_seen` in
  Zigbee2MQTT (`ISO_8601`) samt der in HA zunächst deaktivierten Entität `sensor.*_last_seen`:
  Ohne sie wirkt ein alter Wert nach einem Neustart erneut bis zu 2 Stunden lang aktuell.

## Installation

**Über HACS (empfohlen)**: Dieses Repository als benutzerdefiniertes Repository
(Typ „Integration“) hinzufügen, „Heizplan“ installieren, Home Assistant neu starten.

**Manuell**: `custom_components/heizplan` nach `/config/custom_components/heizplan` kopieren
(z. B. über die Samba-Freigabe) und Home Assistant neu starten.

Danach: *Einstellungen → Geräte & Dienste → Integration hinzufügen → Heizplan*,
Thermostate wählen und pro Thermostat optional das Hygrometer.

## Karte

Die Karte wird von der Integration automatisch als Dashboard-Ressource eingetragen.
Nach einem Update der Integration Home Assistant neu starten und das Dashboard in
der Companion-App einmal neu laden.

Bei `lovelace: resource_mode: yaml` kann die Integration die Ressourcenliste
nicht bearbeiten. Dann diese Ressource in `configuration.yaml` ergänzen:

```yaml
lovelace:
  resource_mode: yaml
  resources:
    - url: /heizplan_static/0.4.3/heizplan-card-loader.js
      type: js
```

Kartenkonfiguration:

```yaml
type: custom:heizplan-card
# optional:
title: Heizung          # "" blendet den Titel aus
rooms: [buro]           # nur bestimmte Räume anzeigen
presets: [18, 21, 23]   # eigene Presets statt 18/23/25 °C
```

### Alternative für die Companion-App

Wenn die App die benutzerdefinierte Karte beim Laden nicht zuverlässig
registriert, kann dieselbe Heizplan-Oberfläche in einer eingebauten `iframe`-Karte
laufen. Deren Skripte laden innerhalb des Frames in fester Reihenfolge; für
die Dashboard-Karte selbst ist keine Custom-Element-Registrierung nötig:

```yaml
type: iframe
url: /heizplan_static/0.4.3/heizplan-frame.html?room=buro&title=
grid_options:
  columns: 12
  rows: 10
```

`room=buro` begrenzt die Anzeige auf einen Raum; ohne `room` werden alle Räume
gezeigt. Mehrere Räume sind über wiederholte `room`-Parameter möglich. Die
Karte nutzt die bestehende Home-Assistant-Sitzung und funktioniert daher nur
innerhalb eines Home-Assistant-Dashboards.

## Entities

Pro Raum legt Heizplan ein eigenes Gerät „Heizplan <Raum>“ an, das sich einem Bereich
zuordnen lässt. Die globalen Temperaturen hängen am Gerät „Heizplan“.

| Entity | Zweck |
|---|---|
| `sensor.heizplan_<raum>_solltemperatur` | aktuelle Solltemperatur, Attribute: Modus, Quelle, nächster Wechsel, Sensor-Korrekturen |
| `switch.heizplan_<raum>_plan_aktiv` | Plan für den Raum an/aus |
| `number.heizplan_warm_temperatur`, `number.heizplan_nacht_temperatur` | globale Temperaturen |

Dienste für eigene Automationen: `heizplan.add_exception`, `heizplan.delete_exception`,
`heizplan.set_override`, `heizplan.clear_override`.

## Entwicklung

```bash
python3 -m unittest tests/test_logic.py           # reine Logik, ohne HA
pip install pytest-homeassistant-custom-component
pytest                                            # inkl. Integrationstests
```
