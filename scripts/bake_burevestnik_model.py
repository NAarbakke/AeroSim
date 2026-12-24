"""Copy CadStudio's Burevestnik into ``aerosim/plots/data/burevestnik/burevestnik.glb``, the model the
terrain-flight pages draw.

    python scripts/bake_burevestnik_model.py [path/to/burevestnik_video.step or .glb]

Only needed after the CAD model has changed; see ``bake_f16_model.py``, which does the work. Source:
``../CadStudio/models/burevestnik/src/burevestnik_video.py``, the airframe drawn after video (8 m long,
4.8 m span), in its flight state with the wings open.

The model is drawn at its own size. AeroSim's JSBSim model of the missile keeps Hecla & Kemp's figures
(9.51 m long, 5.6 m span). The origin sits where that model has its centre of gravity relative to the
wing: 10 % of the mean chord behind the quarter-chord point, 4.74 m aft of the nose.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bake_f16_model import CADSTUDIO, DATA, bake

SRC = CADSTUDIO / "burevestnik" / "STEP" / "burevestnik_video.step"
LENGTH = 8000.0
CG = (4740.0, 0.0)                  # mm aft of the nose, above the body's mid-height
HIDDEN = r"fold_motor|fold_pinion|root_bushing|thrust_washers|stop_blocks|lock_collar|fold_pad"   # under the wing fairing
SCREWS = r"_screws|_bolts"

if __name__ == "__main__":
    bake(Path(sys.argv[1]) if len(sys.argv) > 1 else SRC, DATA / "burevestnik" / "burevestnik.glb", name="Burevestnik",
         length=LENGTH, cg=CG, skip=HIDDEN, discs=SCREWS, source="CadStudio models/burevestnik/src/burevestnik_video.py")
