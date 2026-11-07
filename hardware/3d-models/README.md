# 3D Models

STL/OBJ files for the Lisa Mini Pi case, sized around the repurposed iPad
1/2 LCD panel + controller board (see `../bill-of-materials.md`).

| File | Qty | Notes |
|---|---|---|
| `Lisa-Mini-Pi_Front-iPad-LCD.stl` | 1 | Front panel/bezel, cut for the iPad 1/2 LCD. |
| `Lisa-Mini-Pi_Back-With_Power_Button.obj` | 1 | Back piece **with** a cutout for the keyboard-switch power button + LED. Use this one, not the no-button variant, if you're wiring up the GPIO power button (see `../../docs/software-setup.md` §2). Designed to minimize supports. |
| `Lisa-Mini-Pi_Skirt-With_Power_Button.obj` | 1 | Separate skirt piece that goes with the power-button back. |
| `Lisa-Mini-Pi_Back-NO_Power_Button.obj` | 1 | Back piece with **no** power-button cutout - print this instead if you don't want the extra wiring/parts of a physical power switch. Print exactly one back piece, not both. Designed to minimize supports. |
| `Lisa-Mini-Pi_Skirt-NO_Power_Button.obj` | 1 | Separate skirt piece that goes with the no-button back. |
| `Lisa-Mini-Pi_Power-Button.stl` | 1 | The power button cap/bezel itself - only needed with the "With Power Button" back piece. |
| `Lisa-Mini-Pi_LCD-Bottom-Clips_qty2.stl` | **2** | Bottom clips holding the LCD panel in place - print **two** of this part (the `qty2` in the filename is the actual required count, not a typo/leftover). |
| `Lisa-Mini-Pi_LCD-Side-Clips_qty2.stl` | **2** | Side clips holding the LCD panel in place - print **two** of this part as well. |
| `Lisa-Mini-Pi_Lisa-Badge.stl` | 1 | Decorative Lisa logo badge. |
| `Lisa-Mini-Pi_Blank-Small-Badge.stl` | 1 | Blank badge variant, if you'd rather not print the Lisa logo. |
| `Lisa-Mini-Pi_All-Plates.3mf` | - | Slicer project (Creality Print) with the front, clips, back/skirt and power-button cap laid out on four build plates (see below). Open this instead of the individual files if you want everything queued up at once. It does **not** include the badges - print those from their STLs. |

Raspberry Pi mounting fits a Pi 3B, 4B, or 5 - **Pi 4B is the
recommended target**: better performance than a Pi 3B (see
`../bill-of-materials.md`), and unlike a Pi 5, its power needs are
already covered by this case's buck-converter wiring. A Pi 5 boots and
runs the full software stack fine, but this case has no mounting yet for
the dedicated power board a Pi 5 needs for reliable GPIO power delivery -
see the main README's "Project status" for detail.

Assembly instructions (fitting the LCD, wiring the power button, closing
the case) live in `../assembly/README.md`.

## Printing notes

General starting-point settings, carried over from the same builder's
[LisaFPGA case](https://github.com/wottle/lisa-mini/blob/main/docs/PRINTING.md)
(a different, larger case design, but the material and general settings
transfer):

| Setting | Value |
|---|---|
| Wall thickness | ~2.4mm (2 perimeters at 0.4mm nozzle, or adjust to match) |
| Infill | 15% grid (the `.3mf` uses 15%) |
| Layer height | 0.2mm for most parts; 0.12mm with ironing enabled for `Lisa-Mini-Pi_Lisa-Badge.stl`/`Lisa-Mini-Pi_Blank-Small-Badge.stl` (surface quality on a flat visible logo plate) |
| Material | [Polar Filament Retro Platinum PLA](https://polarfilament.com/products/retro-platinum-pla-1kg-1-75mm) — metallic silver/platinum finish for a classic-computing look; no warping issues on the LisaFPGA case's large front/back shells with this filament |

### Orientation and supports

| Part | Orientation | Supports |
|---|---|---|
| Front (`Front-iPad-LCD.stl`) | Front face down on the bed | Needed under the recessed button cut-outs on the front. A rough finish there is fine - the buttons cover that surface. |
| Back (`Back-*.obj`) | Back face down on the bed | Only a small section of the back needs support, and only **build plate** supports (nothing mid-air). |
| Skirt (`Skirt-*.obj`) | Separate piece | Not recorded yet. |

The `.obj` files import directly into common slicers; no STL conversion is needed.

**Not yet verified:** orientation/supports for the clips, badges, and power-button cap.

### Settings stored in `Lisa-Mini-Pi_All-Plates.3mf`

Checked against the project file (Creality Print, Creality K2 Plus, 0.4 mm nozzle, `0.20mm Standard` profile). These match the table above: 0.2 mm layers, 2 wall loops, 15% grid infill.

| Setting | Value in the `.3mf` |
|---|---|
| Top / bottom shell layers | 5 / 3 |
| Filament | Generic PLA, 220 °C nozzle, 50 °C bed (everything, including the white power-button cap) |
| Supports | Auto, **build plate only**, 30° threshold, applied project-wide. The front panel is overridden to **manual** supports (painted under the button cut-outs). |
| Brim | Auto |
| Ironing | Off |
| Bed size assumed | 350 × 350 mm (K2 Plus). The back piece is ~330 × 220 mm, so a bed of at least ~335 × 225 mm is needed. |

### Plates in `Lisa-Mini-Pi_All-Plates.3mf`

| Plate | Name | Contents |
|---|---|---|
| 1 | BackCase_NoPowerBtn | No-button back + skirt |
| 2 | FrontCase-iPadLCD | Front panel + side and bottom clips |
| 3 | BackCase_W_Power_Btn | Power-button back + skirt |
| 4 | Power Button - white | Power-button cap |

Print plate 1 **or** plate 3 (not both), depending on which back you want; plate 4 is only needed with the power-button back.

Not yet verified: orientation/supports for the badges. If you learn anything worth recording here, please contribute it back.
