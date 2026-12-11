"""JSBSim aircraft models written for AeroSim, as a JSBSim root (aircraft/, engine/).

    from aerosim.flight.jsbsim_aircraft import ROOT
    fly_route(..., model="burevestnik", root_dir=ROOT)

burevestnik: a notional nuclear-powered cruise missile after Hecla and Kemp (see the XML header).
"""

from pathlib import Path

ROOT = str(Path(__file__).resolve().parent)
