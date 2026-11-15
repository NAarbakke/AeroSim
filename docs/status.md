# Status

What each module does and how far it has been checked. "Working" means implemented and
covered by tests; the right-hand column gives the validation behind it.

## Atmosphere

| Backend | State |
|---|---|
| US76 ISA + power-law wind, tabulated profiles | working |
| GFS / HRRR / IFS via Herbie | implemented, untested here |

## Thermochemistry

| Backend | State |
|---|---|
| NASA CEA rocket problem (equilibrium / frozen, blends) | working, validated vs RP-1311 Ex. 8 |
| CoolProp fluids (saturation, density, transport) | working, validated vs NIST |
| Cantera gas model + ignition delay | working, equilibrium within 0.15 % of CEA |

## Solid motors

| Backend | State |
|---|---|
| BATES 0-D ballistics, manual propellant | working |
| Propellant library + NASA CEA c*/γ(Pc), burn-rate range warnings | working, KNSB within 0.5 % of Nakka |
| GrainMotor: 10 grain types, tabbed propellants, erosion/slag, .ric files | working; 13 openMotor regression motors: mass within 1.5 %, Isp 0-8 % high |
| openMotor (`propulsion/adapters`, cross-check) | working, N2950 sample within 3 % of its designation |

## Liquid engines

| Backend | State |
|---|---|
| CEA-based chamber + throttle | working |
| Tanks (sizing, loaded mass) + N2O self-pressurising blowdown | working |
| Engine cycles: pressure-fed, electric pump, gas generator, staged combustion (fuel/ox-rich), expander | working; F-1 turbopump power 13 % low, RD-180 Isp within 0.5 %, RS-25 fuel-pump discharge 11 % low |
| Regenerative cooling via pyskyfire (`propulsion/adapters/regen.py`), coupled to the expander cycle | working; RL10-class expander closes, Isp 1.4 % below the RL10A-3-3A |
| FullFlow feed networks (`propulsion/adapters`) | interface only |

## Hybrid motors

| Backend | State |
|---|---|
| N2O self-pressurising / regulated feed, regression law, O/F shift, CEA | working; mass balance exact; regression a, n must come from firings |

## Airbreathing engines

| Backend | State |
|---|---|
| built-in turbojet cycle (constant-cp or Cantera real-gas) | working |
| Ramjet / scramjet, Cantera equilibrium burner and nozzle | working; kerosene ramjet Isp 1,400-1,700 s at Mach 2-4 |
| pyCycle turbojet / two-spool turbofan, design + map-based off-design, MIL-E-5008B inlet recovery (`propulsion/adapters`) | working (needs om-pycycle from its master on numpy 2.5); J79 air flow within 1 %, TSFC 11 % low; CFM56-7B27 OPR, air flow and takeoff TSFC inside published ranges |
| TurboFlow maps (`propulsion/adapters`) | interface only |

## Flight

| Backend | State |
|---|---|
| 3-DOF point-mass rocket with wind (open or closed loop) | working |
| Planar rigid-body rocket: attitude, weathercocking, TVC | working |
| RocketPy 6-DOF (`flight/adapters`) | working; no wind: apogee within 0.3 % of point-mass |
| Multi-stage orbital ascent (rotating oblate Earth, staging, fairing, restarts) | working; Rockot reference mission reproduced, see briefing |
| Trajectory optimisation (`optimize_program`), drag from geometry | working; first-principles Rockot reaches orbit, burnout speeds within 2.5 % of the guide |
| JSBSim airframe on an AeroSim engine deck, altitude / Mach / heading autopilot | working; F-16 holds 4,000 m, Mach 0.80, 90 deg |
| Pitch stability along the ascent (`aerosim.flight.stability`): CG from a mass layout with draining tanks, Barrowman CP, static margin, time to double, gimbal per degree of AoA | working; layout mass matches the simulator to 1e-14; Rockot −6.1 to −2.6 calibers, doubling every 0.43 s at max-Q |
| 6-DOF orbital ascent (`aerosim.flight.rocket.ascent6dof`): the 3-DOF flight programme flown by a gain-scheduled TVC autopilot (attitude and capped-rate loops, actuator lag and limits) with Barrowman normal force, aerodynamic and jet damping, draining-tank CG and inertia, wind (parametric or any RocketPy `Environment`); autopilot gain and phase margins with python-control | working; with the normal force removed it reproduces the 3-DOF trajectory to 0.2°; Rockot in a 35 m/s jet stream: 4.5° AoA and 1.9° gimbal at max-Q, phase margin 38°, final orbit within 8 km of the 3-DOF; ~20 s per flight |

## Guidance and control

| Backend | State |
|---|---|
| PID / actuators / sensors, air-brake apogee control, TVC attitude hold | working |
| python-control design: pole placement, LQR, margins | working |
| Booster landing: convex powered-descent guidance, replanned with drag and wind | working; Falcon 9-class touchdown under 2 m/s, on target |

## Terrain

| Backend | State |
|---|---|
| Kartverket DTM (Norway) and Copernicus GLO-30 (global) on a local grid | working; the two agree over Lysefjorden to a median 0.1 m, rms 3.9 m above the tree line |
| Valley routes, terrain-following profile (LP), JSBSim F-16 terrain following | working; four routes at 100 m set clearance, lowest 95.9 m above ground |
| Ground images: Sentinel-2 true colour (two seasons), Kartverket N50 map, ESA WorldCover land cover, switchable in the viewer | working |

## Optimisation

| Backend | State |
|---|---|
| Dymos optimal throttle (Goddard), max-q constraint | working, verified by independent replay |
| OpenMDAO solid-apogee component | working skeleton |

## Plots and pages

| Backend | State |
|---|---|
| `aerosim.plots` (validated colour-blind-safe palette, light/dark) | working |
| 3D ascent replay (`aerosim.plots.replay`, three.js page, works offline) | working |
| Site themes: Dark, Carbon (pure black) and Paper (LaTeX-figure look); typeface switch (theme default, LaTeX serif, B612); `style.rc("carbon", pgf=True)` gives the same look in matplotlib | working; fonts embedded, so it works offline |
| Ascent close-up (`aerosim.plots.ascent_closeup`): three.js Rockot model, sky / Earth scattering shader, atmospheric layers, drag, max-Q, heating, thrust gain and Δv losses | working; US76 thermosphere temperatures match the 1976 tables within 0.6 K |
| Results site (`aerosim.plots.site`, `scripts/build_site.py`): landing, F-16 and hybrid 3D replays, engines page | working |
| Ascent flight data (`aerosim.plots.ascent_data`): a paper-style dashboard page (`ascent_dashboard`, the site's "Rockot data") and a two-column LaTeX report (`ascent_report`, `scripts/build_rockot_report.py`; matplotlib PGF figures set in the document's Latin Modern, booktabs tables, text written from the data; needs lualatex + latexmk) | working |
| Turbojet flow path (`aerosim.plots.turbojet`): pyCycle stations 0-9 on a coloured engine section, component data and energy balance, compressor map with the operating line, throttle / Mach / altitude sweeps | working |
| 3D engine models (`aerosim.plots.engine_models`): liquid chambers (pyskyfire contour, isentropic gas fields, wall temperature), regressing solid grains, hybrid port and tank, ramjet / scramjet and gas-turbine cutaways | working |
