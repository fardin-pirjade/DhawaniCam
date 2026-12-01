// DhwaniCam enclosure: rear tray + front bezel. Parametric, FDM-printable without supports
// (print the tray floor-down and the bezel face-down). Units: mm. Front of the PCB is z = 0, +z faces the sound.
//   openscad -D 'part="rear"'  -o dhwanicam_rear.stl  dhwanicam_enclosure.scad
//   openscad -D 'part="bezel"' -o dhwanicam_bezel.stl dhwanicam_enclosure.scad
include <positions.scad>

part = "assembly";          // "rear" | "bezel" | "assembly"
r_board = 82;  tab_w = 32;  tab_y = 124;      // PCB outline (matches hardware/build_pcb.py)
pcb_t = 1.0;   gap = 0.6;                     // PCB thickness, clearance around the PCB
wall = 2.4;    floor_t = 2.0;
depth = 17;                                   // room behind the PCB: ESP32 module, USB-C, camera module
bezel_t = 1.6; lip = 3.0;
cam_pitch = 28; cam_post_h = 6;               // 32 x 32 mm USB camera module, M2 holes on a 28 mm square
$fn = 96;

module outline(grow = 0) {
    offset(r = grow) union() {
        circle(r = r_board);
        translate([-tab_w, -tab_y]) square([2 * tab_w, tab_y]);
    }
}

module rear() {
    z0 = -pcb_t - depth - floor_t;            // outside face of the floor
    difference() {
        translate([0, 0, z0]) linear_extrude(depth + floor_t + pcb_t) outline(gap + wall);
        translate([0, 0, z0 + floor_t]) linear_extrude(depth + pcb_t + 1) outline(gap);
        // USB-C opening in the left wall of the handle (connector centre is 90 mm below the array centre)
        translate([-tab_w - gap - wall - 1, -90 - 5.5, -pcb_t - 4.4]) cube([wall + 2, 11, 4.6]);
        // two slots near the antenna end: let heat out, keep the antenna in free plastic
        for (x = [-22, -14, 14, 22]) translate([x, -tab_y + 14, z0 - 1]) cylinder(d = 3, h = floor_t + 2);
        // tripod: 1/4"-20 nut trap in the floor of the handle
        translate([0, -100, z0 - 1]) cylinder(d = 6.8, h = floor_t + 12);
    }
    // PCB posts under the four M3 holes (self-tapping into 2.6 mm pilot holes)
    for (h = holes) translate([h[0], h[1], z0 + floor_t]) difference() {
        cylinder(d = 7.5, h = depth);
        translate([0, 0, depth - 9]) cylinder(d = 2.6, h = 10);
    }
    // camera posts: lens looks through the 16 mm hole in the middle of the PCB
    for (sx = [-1, 1], sy = [-1, 1]) translate([sx * cam_pitch / 2, sy * cam_pitch / 2, z0 + floor_t]) difference() {
        cylinder(d = 5.5, h = cam_post_h);
        translate([0, 0, 1]) cylinder(d = 1.7, h = cam_post_h);
    }
    // nut trap boss
    translate([0, -100, z0 + floor_t]) difference() {
        cylinder(d = 19, h = 7);
        translate([0, 0, 1.2]) cylinder(d = 12.9, h = 6, $fn = 6);
        translate([0, 0, -1]) cylinder(d = 6.8, h = 9);
    }
}

module bezel() {
    difference() {
        union() {
            linear_extrude(bezel_t) outline(gap + wall);
            translate([0, 0, -lip]) linear_extrude(lip) difference() { outline(gap - 0.15); outline(gap - 0.15 - 1.4); }
        }
        // the lip must not sit on the PCB: it only centres the bezel in the tray, so relieve it over the board
        translate([0, 0, -lip - 1]) linear_extrude(lip + 1) outline(-0.2);
        for (m = mics) translate([m[0], m[1], -1]) cylinder(d1 = 2.2, d2 = 5.5, h = bezel_t + 2);   // flared sound ports
        translate([0, 0, -1]) cylinder(d = 18, h = bezel_t + 2);                                   // camera
        for (h = holes) translate([h[0], h[1], -1]) { cylinder(d = 3.4, h = bezel_t + 2); translate([0, 0, 1 + bezel_t - 1]) cylinder(d1 = 3.4, d2 = 6.4, h = 1.01); }
    }
}

module pcb() { color("#1f6b3a") translate([0, 0, -pcb_t]) linear_extrude(pcb_t) difference() { outline(0); circle(d = 16); for (h = holes) translate(h) circle(d = 3.2); } }

if (part == "rear") rear();
if (part == "bezel") rotate([180, 0, 0]) bezel();
if (part == "assembly") {
    color("#2b3440") rear();
    translate([0, 0, 22]) pcb();
    color("#f5a524") translate([0, 0, 48]) bezel();
}
