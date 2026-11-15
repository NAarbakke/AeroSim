"""Write only the turbojet flow-path page into the results site (a few minutes of pyCycle solves).

    python scripts/build_turbojet_page.py            # solve, cache, write docs/site/turbojet.html
    python scripts/build_turbojet_page.py --reuse    # redraw from outputs/site/turbojet.json

The full ``build_site.py`` writes the same page and links it from the overview.
"""

import sys

from build_site import turbojet

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(turbojet(reuse="--reuse" in sys.argv[1:]))
