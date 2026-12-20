# Turning-CAM bench pack

Use these editable projects for offline review. Start with **Open → Templates → shoulder-pin.json**, press **F5**, then scrub playback through the shoulder. From the project view use **Ctrl+Shift+S** to save a working copy in a separate folder before editing. In the G-code editor the same shortcut saves listing text. Opening a template here binds it to its file, unlike the built-in Templates dialog.

Try changing the shoulder length, regenerating and checking where the finish pass ends. For an inside and outside example, open **flanged-hub.json** and step across the operation change. The stock is already piloted. No example establishes real workholding, offsets, tool reach, feeds or speeds. Generated output is for offline inspection only.

## Drawing inputs

X values are diameters. The table uses millimetres except for the inch shoulder. Z stations refer to the programmed origin. These are partial profiles with stock left behind the work. The OD-only projects start with 0.6 mm of front stock and omit facing. Tool radii can leave material at sharp corners.

| Project | Blank | Profile to inspect |
|---|---|---|
| shoulder-pin | Ø20 | Ø12 to Z−20, Ø16 to Z−32 |
| three-step-shaft | Ø32 | Ø20, 24, 28 ending at Z−10, −22, −36 |
| chamfer-stud | Ø16 | Ø10 at Z0 to Ø12 at Z−1, then to Z−26 |
| taper-arbor | Ø26 | Ø16 land to Z−6, taper to Ø22 at Z−26, land to Z−34 |
| inch-shoulder | Ø0.500 in | Face and turn Ø0.3125 in to Z−0.750 in |
| flanged-hub | Ø40, Ø10 pilot | Ø28 to Z−22, Ø38 to Z−28, enlarge pilot to Ø12 through Z−37 |
| socket-seat | Ø40, Ø10 pilot | Ø12 to Z−37, Ø16 recess to Z−8 |
| stepped-sleeve | Ø40, Ø10 pilot | Ø12 to Z−37, Ø20 recess to Z−16 |
| od-ring-groove | Ø20 | Z−4 to Z−8, floor Ø17 |
| id-ring-groove | Ø24, Ø10 pilot | Z−4 to Z−8, floor Ø13 |
| reamed-6mm | Ø24 | Spot, Ø5.8 drill tip to Z−20, flat Ø6 ream to Z−14 |
| reamed-8mm | Ø24 | Spot, Ø7.8 drill tip to Z−20, flat Ø8 ream to Z−14 |

## Add tool geometry

Right-click **Tools → Load and compare snapshot…** and select **Bench-tools.json**. Select only the entries you want and choose free destination numbers. To reopen the comparison, right-click **Tools → Compare or add to project…**. Disconnect the snapshot when finished. The numbers are examples. The snapshot contains geometry in mm and no offsets. It is independent of the project tools and any real controller inventory.

| Numbers | Geometry |
|---|---|
| T101–104 | 80° OD inserts and round tools, R0.4 and R0.8 |
| T105–106 | 55° and round boring tools, Ø8 bar, R0.4 |
| T107–109 | 2, 3 and 4 mm blades with R0.2 corners |
| T110 | Ø6 spot drill, 90° |
| T111–119 | 118° drills, Ø3, 4.2, 5, 6, 6.8, 8, 9.5, 10 and 12 |
| T120–122 | Flat reamers, Ø6, 8 and 10 |
