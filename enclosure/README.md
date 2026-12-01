# Enclosure

Parametric OpenSCAD design: a rear tray and a front bezel, printable without supports.

| File | |
|---|---|
| `dhwanicam_enclosure.scad` | Source. Change board size, wall, depth and camera mount at the top |
| `positions.scad` | Microphone and mounting-hole positions, generated from the hardware files |
| `dhwanicam_rear.stl` | Rear tray: PCB posts, camera posts, USB-C opening, vents, 1/4"-20 tripod nut trap. Print floor-down |
| `dhwanicam_bezel.stl` | Front bezel: flared sound ports and camera opening. Print face-down |

```bash
openscad -D 'part="rear"'  -o dhwanicam_rear.stl  dhwanicam_enclosure.scad
openscad -D 'part="bezel"' -o dhwanicam_bezel.stl dhwanicam_enclosure.scad
```

Not yet printed. The bezel's sound ports change the high-frequency response; the first measurements should be taken without it.

![Render](../docs/img/08_enclosure.png)
