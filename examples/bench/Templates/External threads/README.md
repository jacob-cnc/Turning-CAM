# External thread templates

In Turning-CAM, open Templates and search for “External thread”, a size, or a fit class. Each JSON file can also be opened as a project. Use Save As to keep the template unchanged. Dimensions.csv lists the nominal project geometry. Reviews contains the individual CAM simulation reports.

## Geometry

The finished face is Z0. T09 faces 0.25 mm of allowance, cuts the front 45° chamfer, turns the journal, cuts the rear 45° chamfer and relief, then turns a nominal-diameter shoulder land 2 mm long before returning to stock. The blank extends to Z−35 mm. Adjust the blank, land and workholding to suit the actual setup. No parting operation is included.

- Inch threads use 3A, with UNF for #10-32 and UNC for the other sizes. The shoulder is Z−0.500 in. Stock sizes advance in 1/16 in steps, using the first size strictly above nominal.
- Metric threads use coarse pitch and 6g. The shoulder is Z−12 mm. Stock diameters are 5, 6, 8, 10, 12 and 14 mm in ascending thread order.
- Major and pitch diameters are the midpoints of their respective limits. The modeled root diameter is the pitch diameter minus 0.866025404 times pitch plus twice the threading tip radius. The diameter at the face and relief is 0.005 in or 0.10 mm below that modeled root.
- Relief width is 2 mm through 1/4 in and M6, then 3 mm. Width is measured between theoretical intersections. The T09 R0.4 mm nose leaves blends at the relief corners, reducing the full-depth flat. The review files quantify the residuals. Both chamfers have an axial length of half the difference between the major and relief diameters.
- Each single-start right-hand thread spans the straight journal. With the original Q reference, the synchronized pullout starts at the rear chamfer and ends 0.6 mm into the relief.

## Roughing and thread touch-off

Front-to-back OD roughing uses the compensated journal diameter as a depth target before the deeper relief cuts. For M8 the first two axial roughing passes reach X9.000 mm and X8.026 mm across the journal with 0.08 mm radial stock left. In Pick division mode a blank table row remains available for the next valid pair of endpoints.

Use Pick division in the profile editor. The blue squares project vertices onto straight stock boundaries and walls. For M8, split from the relief at Z−9 mm to the stock line, then from the top of the shoulder at Z−12 mm to the stock line. In the OD toolpath, open Zones and enable Custom roughing order. Move zones up or down to prioritize the journal, relief or shoulder. The last stage clears shared boundaries before cleanup and finish.

OD roughing uses **Front to back**. Continuous cuts stay intact. The journal reaches rough size before separate relief strokes. Choose **By depth across profile** in the Rough tab to interleave those strokes.

The supplied tools retain their original Q references until you enter the measured **Z shoulder to tip** distance for a Q6 OD tool. Enter a positive value in project units. The tool touches X at its tip and Z at its left shoulder. Under Thread, the default shoulder clearance is 0.010 in (0.254 mm). The profile supplies the shoulder Z. You can enter an optional Z value to check the detected wall. CAM calculates the pullout length and shows both endpoints.

For M8 with a 2 mm offset the tool shoulder stops at Z−11.746 mm and the tip at Z−9.746 mm. With the default clearance a 2 mm wide relief accommodates the 1 mm offset only among the 1, 2 and 2.5 mm examples. A 3 mm relief accommodates all three by nominal width. Verify actual blends, holder clearance and available axial travel for the mounted tool.

Shoulder-checks.csv compares nominal fit and requested pullout velocity against the saved machine limits. The 1/2-13 template with the 2.5 mm offset at 210 RPM exceeds the combined path speed limit. Generate stops and offers a velocity-limited maximum of 202 RPM for that combination. Cancel keeps the original settings and produces no program. Confirm spindle tracking and acceleration separately. These calculations do not verify spindle tracking or physical clearance.

## Tooling and limits

T09 is the controller VNMG 160404. The #4-40 template uses the controller's approximate T13 model. Other pitches use project-only 60° models T21–T31 with tip radius 0.137 times pitch, based on the T13 mounting geometry. The three 32 TPI templates share T21. These numbers do not assign machine tools. Verify the actual insert, holder clearance, nose geometry and offsets before adapting a template.

CAM replay checks the planar insert model. It does not certify thread fit, spindle synchronization, chuck clearance or machine motion. Single-start straight right-hand external threads can be exported with **Save NGC** as LinuxCNC G33. Saving a project leaves existing thread programs unchanged. All templates include rough cleanup and use 1300 RPM, 0.006 in/rev roughing, 0.004 in/rev finishing and 1 mm diametric DOC (2.5 × T09 nose radius), giving a 0.5 mm radial step. The threading schedule uses 16 cutting passes and one spring pass at 210 RPM.

Verification.csv records separate offline LinuxCNC 2.9.10 rs274 checks with temporary tool tables after the CAM reviews. Each template produced 17 synchronized drives and 17 synchronized pullouts. These checks cover interpretation, programmed endpoints and travel per revolution. They do not test real-time synchronization. Verify the actual tools and machine positions for every ASSUME comment, spindle feedback and index, hand, tracking and withdrawal clearance before machining. The phase references in the listing are comments. The hardware index establishes registration. See [LinuxCNC G33](https://linuxcnc.org/docs/2.9/html/gcode/g-code.html#gcode:g33).

 All speeds, feeds, pass counts and clearances are starting assumptions for offline review. Confirm the required root contour, material, engagement and gauges for the part.

## Dimensional references

- [Unified external diameter limits, Class 3A](https://www.engineeredpartsinc.com/wp-content/uploads/unified-external-screw-threads.pdf)
- [Metric thread limits, coarse series 6g](https://www.elesa-ganter.nl/static/uploads-cms2/DIN13_ISO_Metric_Threads_EN.pdf)
- [Metric 6g cross-check, including the M8 major diameter lower limit of 7.760 mm](https://www.colombofasteners.com/wp-content/uploads/2023/10/CSF-TP4-ENG.pdf)
