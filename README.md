# ESPHome Daikin S21 climate

Basic control of a Daikin air conditioner from Home Assistant through the unit's S21 port:
an ESPHome climate component and a hand-solderable carrier board for a Seeed Studio XIAO
ESP32-C6.

This is a derivative of [ESP32-Faikout](https://codeberg.org/RevK/ESP32-Faikout) by Adrian Kennard (RevK) and
Andrews & Arnold Ltd. The S21 driver is a cut-down port of Faikout's, and the board
follows the Faikout interface circuit. See [Credit and licence](#credit-and-licence).

It gives one climate entity and one optional sensor:

- power, mode (auto, cool, heat, dry, fan)
- set point in 0.5C steps
- fan: auto, quiet, low, medium, high (unit speeds 1, 3 and 5)
- swing: off, vertical, horizontal, both
- room temperature and outdoor temperature

Left out on purpose: powerful, econo, comfort, streamer, sensor, LED, demand, humidity,
energy counters, external/BLE temperature sensors, the X50A, CN_WIRED and Altherma
protocols, protocol auto-detection, MQTT and the web UI.

**S21 only.** If your unit uses X50A or CN_WIRED this will report "Unit is not responding".

## Files

| Path | What |
|---|---|
| [esphome.yaml](esphome.yaml) | Device config for the XIAO ESP32-C6 |
| [components/daikin_s21](components/daikin_s21) | The `daikin_s21` climate component |
| [hardware](hardware/README.md) | Carrier board: KiCad schematic and PCB, Mouser parts list |

## Build

```bash
cp secrets.yaml.example secrets.yaml
```

Edit `secrets.yaml`, then with the XIAO on USB:

```bash
esphome run esphome.yaml
```

The component is fetched from this repo on GitHub (`main`). To build against a local
checkout while changing the component:

```bash
esphome -s external_components_source components run esphome.yaml
```

Home Assistant then discovers the device through the ESPHome integration.

## Wiring

| S21 pin | Signal | Goes to |
|---|---|---|
| 1 | 5V reference | Pull-up for the line to the aircon |
| 2 | Data from aircon | FET Q1, then XIAO D10 (GPIO18) |
| 3 | Data to aircon | FET Q2, from XIAO D9 (GPIO20) |
| 4 | Power, about 12V | 5V regulator, then XIAO 5V |
| 5 | GND | GND |

The S21 lines are 5V and the ESP32-C6 is not 5V tolerant, so do not connect them
directly. See [hardware](hardware/README.md). Both FETs invert, so both UART pins are
configured `inverted: true`. Serial format is 2400 Baud, 8 data bits, even parity, 2 stop
bits.

## Behaviour notes

- State is polled every 2 seconds (`update_interval`), so changes made with the remote
  show up in Home Assistant.
- A change from Home Assistant is sent at once and then read back. If the unit refuses a
  value, the entity returns to what the unit reports.
- Requests a model does not answer (for example `RH` or `Ra`) are dropped after 8
  failures. Without `RH`/`Ra`, temperatures come from `F9` in 0.5C steps.
- Unit mode `1` is treated as auto here. Faikout itself only maps `0` and `7` to auto.

## Credit and licence

All of the protocol knowledge here comes from [ESP32-Faikout](https://codeberg.org/RevK/ESP32-Faikout),
copyright Adrian Kennard and Andrews & Arnold Ltd, released under the GPL version 3:

- [components/daikin_s21](components/daikin_s21) is ported from Faikout's
  `ESP/main/Faikout.c` and `daikin_s21.h`.
- The [carrier board](hardware/README.md) reuses the Faikout interface circuit (FET level
  shifters, pull-ups and ESD diodes on the S21 lines) with hand-solderable parts.
- The S21 protocol notes are in Faikout's [Manuals/S21.md](https://codeberg.org/RevK/ESP32-Faikout/src/branch/main/Manuals/S21.md).

This project is not affiliated with or endorsed by RevK or Andrews & Arnold Ltd. Faikout
is their registered trademark and is used here only to say where the work comes from.
If you want a finished, supported product with every feature, buy a Faikout board from
[shop.revk.uk](https://shop.revk.uk).

Released under the same licence, the GNU General Public License version 3: see
[LICENSE](LICENSE).
