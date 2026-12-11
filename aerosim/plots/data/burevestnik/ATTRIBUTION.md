# burevestnik.glb

A procedural model from the AnimationStudio project (the project next to this one,
`blender/burevestnik/burevestnik.py`, its cruise model `blender/burevestnik/out/burevestnik-cruise.glb`),
made for its Burevestnik concept-of-operations film. Same author as AeroSim; no third-party geometry.

Outer proportions follow the photogrammetric reconstruction in Hecla & Kemp (MIT), "Modeling the
Performance of the Burevestnik", Table 1 and Figures 2-3: 9.51 m long, 0.846 x 0.561 m section,
swept wings of 0.595 m mean chord, a ventral fin and a top-mounted horizontal tail. Panel seams,
the belly intake, the nozzle and the red paint are visual interpretation, not engineering geometry.
(The model's wings span 5.50 m against the paper's 5.60 +- 0.18 m.)

Changes: baked by `scripts/bake_burevestnik_model.py`. The parts are merged into one mesh, the
origin is moved to the centre of gravity of AeroSim's JSBSim model (0.43 m ahead of mid-length),
and the vertex data are quantized (KHR_mesh_quantization). Oriented nose +x, up +y, right wing +z,
true size in metres.
