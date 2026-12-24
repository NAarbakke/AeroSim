# f16.glb

AeroSim's own copy of the F-16C from the CadStudio project (the project next to this one,
`models/f16/src/f16.py`, a build123d model). Same author as AeroSim; no third-party geometry. It
replaces "F-16 Fighter Jet" by iedalton (Sketchfab, CC BY 4.0), which AeroSim used until December 2026.

Wing, stabilators, fin, ventral fins, length (15.06 m) and span (9.96 m over the wing-tip missiles)
follow published dimensions. The body follows a US Air Force three-view drawing in the public domain
(https://commons.wikimedia.org/wiki/File:General_Dynamics_F-16_Fighting_Falcon_3-view_line_drawing.svg).
Cross-sections between its outlines, cockpit, panel lines, missiles and paint are interpretation, not
engineering geometry.

Changes: baked by `scripts/bake_f16_model.py`. The parts are merged by paint, the vertex data are
quantized (KHR_mesh_quantization), and the origin is moved to the centre of gravity. Oriented nose +x,
up +y, right wing +z, true size in metres. The file's `asset.extras` name its source file and SHA-256.
