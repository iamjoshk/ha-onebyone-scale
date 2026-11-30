# 1byone Health Scale — Home Assistant integration

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Validate](https://github.com/iamjoshk/ha-onebyone-scale/actions/workflows/validate.yml/badge.svg)](https://github.com/iamjoshk/ha-onebyone-scale/actions/workflows/validate.yml)
[![GitHub release](https://img.shields.io/github/v/release/iamjoshk/ha-onebyone-scale)](https://github.com/iamjoshk/ha-onebyone-scale/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Local, no-cloud Home Assistant integration for the **1byone "Health Scale"**
body-composition Bluetooth scale (the model that advertises itself as
`Health Scale` over BLE).

It connects to the scale using Home Assistant's built-in Bluetooth stack,
performs the vendor handshake, and exposes the measured **weight** and
**impedance** as sensors. Choose the scale display unit (kg, lb, or st) during
setup and change it later in the integration options. The integration provides
weight sensors in all three units, enabling only the selected unit by default.
An event is fired on every finalized weigh-in so you can build automations on
top (e.g. attribute the reading to a person — an example is included).

## Features

- **Fully local** — Bluetooth only. No cloud, no vendor app, no account.
- **Auto-discovery** of the scale, with manual MAC entry as a fallback.
- Sensors: **Weight** (kg, lb, and st), **Impedance** (Ω), **Last measured**
  (timestamp).
- **Catches missed weigh-ins**: if Home Assistant wasn't connected while you
  stepped on the scale, the stored measurement is read from the scale's
  memory on the next connection (recent ones only, so old history is never
  replayed).
- **De-duplication**: a weigh-in seen both live and via the history read fires
  only one event.
- Values are **restored across Home Assistant restarts**.
- **Battery friendly**: connects on demand (when the scale starts advertising)
  and disconnects as soon as it is idle.
- English and Italian translations.

## Requirements

- Home Assistant **2024.8 or newer**.
- A Bluetooth adapter reachable by Home Assistant and within range of the
  scale — either a local adapter or an ESPHome Bluetooth proxy with
  **active connections** enabled. The scale needs an *active* BLE connection,
  so passive-only proxies will not work.

## Installation

### HACS (recommended)

1. In HACS, open **⋮ → Custom repositories** and add
   `https://github.com/iamjoshk/ha-onebyone-scale` with category
   **Integration** — or click:

   [![Open your Home Assistant instance and add this repository to HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iamjoshk&repository=ha-onebyone-scale&category=integration)

2. Search for **1byone Health Scale** in HACS and install it.
3. Restart Home Assistant.

### Manual

1. Download `onebyone_scale.zip` from the
   [latest release](https://github.com/iamjoshk9/ha-onebyone-scale/releases/latest)
   and extract it into `<config>/custom_components/onebyone_scale/`.
2. Restart Home Assistant.

## Setup

Step on the scale to wake it — Home Assistant should discover it and offer to
set it up. Otherwise go to **Settings → Devices & services → Add integration →
1byone Health Scale**:

- If the scale is awake it appears in the discovery list — just pick it.
- If it is asleep, enter its Bluetooth MAC address manually
  (format `AA:BB:CC:DD:EE:FF`).

That's it — step on the scale and the sensors populate within a few seconds.

## Entities

| Entity | Description |
| --- | --- |
| `sensor.health_scale_weight` | Weight in kg, updated live while you stand on the scale. |
| `sensor.health_scale_weight_lb` | Weight in lb; disabled by default unless lb is selected for the scale display. |
| `sensor.health_scale_weight_st` | Weight in st; disabled by default unless st is selected for the scale display. |
| `sensor.health_scale_impedance` | Body impedance in Ω (only measured barefoot). |
| `sensor.health_scale_last_measured` | Timestamp of the last finalized weigh-in. |

## The measurement event

Every finalized (stabilized) weigh-in fires an `onebyone_scale_measurement`
event:

```yaml
event_type: onebyone_scale_measurement
data:
  address: "AA:BB:CC:DD:EE:FF"
  name: "Health Scale"
  weight: 72.35        # kg
  impedance: 512.0     # ohm — null if not measured (e.g. weighing with socks on)
  timestamp: "2026-07-09T18:26:44+00:00"
```

Use it as an event trigger in your automations:

```yaml
automation:
  - alias: Log every weigh-in
    trigger:
      - platform: event
        event_type: onebyone_scale_measurement
    action:
      - service: notify.persistent_notification
        data:
          message: "New weigh-in: {{ trigger.event.data.weight }} kg"
```

## Attributing weigh-ins to people

The scale has no idea who is standing on it, so the integration exposes raw
measurements and leaves attribution to you. A ready-made example package is
included in
[`ha-config/packages/onebyone_scale_persons.yaml`](ha-config/packages/onebyone_scale_persons.yaml).
It attributes each weigh-in to one of two people ("Person A" / "Person B") by
comparing the weight against each person's last known weight, within a
configurable percentage tolerance, and tracks slow weight changes over time.
It also provides a drop-down to seed the profiles and to correct a wrong
attribution.

To use it:

1. Copy the file into `<config>/packages/` and enable packages in your
   `configuration.yaml`:

   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```

2. Rename **Person A** / **Person B** to your household members.
3. Restart Home Assistant, then seed each profile: pick a person in the
   **Assign next weigh-in to** drop-down and step on the scale (repeat for the
   other person). From then on recognition is automatic.

## Limitations

- The scale must be reachable with an **active** BLE connection (see
  [Requirements](#requirements)).
- Body-composition metrics (fat/water/muscle percentages) are **not**
  computed; the integration exposes the raw impedance instead, so you can feed
  it into whatever formula or tooling you prefer.
- Measurement frames and event weights are always in **kilograms**. The
  integration also provides lb and st weight sensors, and configures the scale
  display independently.

## Troubleshooting

- **Nothing happens when I step on the scale** — check that the scale is in
  Bluetooth range of an adapter/proxy, and that the proxy supports active
  connections. The integration logs at debug level under
  `custom_components.onebyone_scale`; enable it with:

  ```yaml
  logger:
    logs:
      custom_components.onebyone_scale: debug
  ```

- **The scale shows up as unavailable in the 1byone app** — expected: only one
  device can be connected at a time, and this integration connects whenever
  the scale is awake. The app is not needed for anything.

## How it works (protocol)

The scale exposes the vendor GATT service `0xFFF0` (notify on `0xFFF4`, write
on `0xFFF1`). On every connection the integration sets the unit/user group,
syncs the scale's clock, and reads (then clears) the stored measurement
history before listening for live frames. The protocol was derived from the
[openScale](https://github.com/oliexdev/openScale) project's `OneByoneHandler`.

## Development

A `docker-compose.yml` is included that runs a local Home Assistant instance
with the component mounted read-only — edit on the host, restart the
container, test. It uses [`ha-config/`](ha-config/) as the Home Assistant
config directory, which ships a sample
[`configuration.yaml`](ha-config/configuration.yaml) with packages enabled and
debug logging for the integration already turned on (the rest of the instance
state stays local and gitignored). Note that Bluetooth does not work inside Docker on macOS;
the setup is meant for testing loading, the config flow (manual MAC path),
entities and translations. See the comments in the file for enabling real BLE
on a Linux host.

Contributions are welcome — CI validates every PR with
[hassfest](https://developers.home-assistant.io/blog/2020/04/16/hassfest),
the [HACS action](https://github.com/hacs/action) and
[ruff](https://docs.astral.sh/ruff/).

## Credits

- Protocol reference: [openScale](https://github.com/oliexdev/openScale).

## Disclaimer

This is an independent, community-developed project and is not affiliated
with, endorsed by, or sponsored by 1byone. All product names, logos, and
trademarks used in this project are the property of their respective owners
and are used for identification purposes only.

## License

[MIT](LICENSE)
