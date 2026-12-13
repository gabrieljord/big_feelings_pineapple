# Big Feelings Pineapple

This project started because my child broke his **Learning Resources Big Feelings Pineapple**, so I modeled a replacement to 3D print.

## Onshape Project

- [Big Feelings Pineapple on Onshape](https://cad.onshape.com/documents/a9f067ff3e77f7704f36719d/w/368c761d2891756270818158/e/e564f3ff3e9f79ff3f6cb66a?renderMode=1&uiState=6b1e24c7e63fb3e229ea29c1)

## Files

- **`big_feelings_pineapple.stl`** — Exported 3D-printable STL mesh (78,353 triangles, ~90.9 × 116.2 × 97.8 mm) ready for slicing.
- **`pineapple_holes.blend`** — Blender project file containing the `pineapple_design_holes` mesh, hidden clockwise and counter-clockwise spiral cutter objects (`Cylinder` and `Cylinder_CCW`), sequential Boolean difference modifiers (`Boolean_CW` and `Boolean_CCW`) that cut the criss-cross diamond surface grooves, and an embedded version of the groove-generation script.
- **`pineapple_groves.py`** — Blender Python (`bpy`/`bmesh`) script that ray-casts inward onto the pineapple mesh surface to procedurally generate spiral V-groove cutter geometry and link a Boolean difference modifier to carve the diamond pattern.
- **`README.md`** — Project overview, Onshape link, and file descriptions.
