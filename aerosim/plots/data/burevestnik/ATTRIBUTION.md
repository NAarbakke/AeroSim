# burevestnik.glb

AeroSim's own copy of the Burevestnik from the CadStudio project (the project next to this one,
`models/burevestnik/src/burevestnik_video.py`, a build123d model), in its flight state with the wings
open. Same author as AeroSim; no third-party geometry.

8 m long (a given length, not a measured one) and 4.8 m across. The nose, its first joint, the
equipment bay, the body's height and width and, roughly, the wing span are measured from video. The rest
is covered there and is assumed: wing sweep and roots, belly intake, tail and nozzle. It is a display
model. AeroSim's JSBSim model of the missile keeps the figures of Hecla & Kemp (MIT), "Modeling
the Performance of the Burevestnik": 9.51 m long, 5.60 m span.

Changes: baked by `scripts/bake_burevestnik_model.py`. The wing-fold mechanism under the fairing is left
out, screw heads are plain discs, the parts are merged by paint, the vertex data are quantized
(KHR_mesh_quantization), and the origin is moved to the centre of gravity (10 % of the mean chord
behind the wing's quarter-chord point, as in the JSBSim model). Oriented nose +x, up +y, right wing +z,
true size in metres. The file's `asset.extras` name its source file and SHA-256.
