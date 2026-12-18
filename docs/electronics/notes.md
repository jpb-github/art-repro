# Electronics notes

Circuit: [circuit-diagram.svg](circuit-diagram.svg).

## Decisions

- Controller: ESP32-S3 Super Mini with WLED, 74AHCT125 level shifter, Mean Well 5 V / 5 A supply.
- S3 pins (user): LED data on GPIO1, 2, 4, 5 (outputs 1 to 4); INMP441 microphone on GPIO7 (SD), 8 (WS), 9 (SCK). `circuit-diagram.svg` still shows GPIO4.
- Button (WLED type "Pushbutton", GPIO6, pressed = ground): 6 mm switch SW1 on the control board, in parallel with the screw terminal J6 for a button on the frame; 10 k (R9) to 3.3 V and 100 nF (C3) to ground.
- LEDs tested working in WLED as **WS281x, color order GRB, 5 V** (user, 2026-12-18).
- All components are through-hole.

## Parts

| Part | Footprint | Source |
|---|---|---|
| LED 5 mm WS2812D-F5 | 4 leads in a row, 1.27 mm pitch (3.80 mm end to end), 0.5 mm square; body 5.0 mm, flange 5.8 mm, 8.7 mm tall | datasheet |
| LED pins, from the flat side | 1 DOUT, 2 VDD, 3 GND, 4 DIN | datasheet, matches the user's parts |
| 100 nF ceramic | 5.08 mm lead pitch | user ("5 mm"), standard value |
| 1000 µF 16 V electrolytic | 10 mm diameter, 5 mm lead pitch, 15 to 22 mm tall | distributor listings |
| 74AHCT125 | DIP-14: 2.54 mm pitch, 7.62 mm between rows | standard package |
| INMP441 module | round, 14 mm; two rows of 3 pins, 2.54 mm pitch, 7.62 mm between rows (scaled from photos: measure). Seen from the labelled side (with the sound hole): SCK, WS, L/R and SD, VDD, GND | `examples/INMP441.png`, [seller's photos](https://manuals.plus/asin/B081JN1CW5) |

Datasheet: <https://learn.watterott.com/kb/ws281x/WS2812D-F5_LED.pdf> (it says no filter capacitor is needed; the 100 nF stays, by choice).

## Boards

1. LED breakout (designed 2026-12-18): `led-board/`, 15 x 15 mm, two layers, JLCPCB, no mounting holes. LED on the front (the backing side), capacitor body on the back, wires on six back solder pads (2.8 mm long, 2.0 to 2.4 wide), each with a 0.65 mm via. Power rails on the back, 5V 2.4 mm and GND 2.0 mm (1 oz), no via in the path to the next board; about 20 to 40 degC rise at 6 to 7 A (IPC-2221 estimate). Add a power feed every 25 LEDs (set the wiring diagram to 25, not 50): each board adds voltage drop. EasyEDA Standard source files, written by `tools/make_led_board.py`.
2. Control board (designed 2026-12-18): `control-board/`, 96 x 80 mm, two layers, four M3 holes. 5 V in on a 2-way screw terminal, four 3-way outputs (5V, data, GND), each fused (5 x 20 mm holder, 22.5 mm pin pitch, T3.15A). S3 Super Mini and 74AHCT125 in sockets; data on GPIO1, 2, 4, 5 (outputs 1 to 4), 330 ohm in series, 10 k pull-down. INMP441 microphone at the right edge on two 3-pin headers, labelled side and sound hole up, 3.3 V from the S3, L/R to GND (left channel). GND pour on both layers. Written by `tools/make_control_board.py` (run it after `tools/make_led_board.py`, which it imports; the wired schematic is laid out in `tools/control_board_schematic.py`, which checks its nets against the board's). This replaces the single output of `circuit-diagram.svg`. S3 row spacing assumed 15.24 mm: measure before ordering.
