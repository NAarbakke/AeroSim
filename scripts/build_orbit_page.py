"""Write only the live satellite orbit page into the results site (seconds, no other simulations).

    python scripts/build_orbit_page.py                 # 550 km, 53 deg -> docs/site/orbit.html
    python scripts/build_orbit_page.py 700 97.9        # other starting altitude (km) / inclination (deg)

The full ``build_site.py`` writes the same page and links it from the overview.
"""

import sys

from build_site import orbit

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = [float(a) for a in sys.argv[1:3]]
    print(orbit(*args))
