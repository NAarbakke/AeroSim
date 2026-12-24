# Architecture

## Data flow

```
       thermo (CEA, Cantera, CoolProp, solid propellant library)
                    │ chamber performance / gas & fluid props
                    ▼
 ┌──────────── propulsion ─────────────┐
 │ solid   ─┐                          │
 │ liquid  ─┼─► ThrustCurve            │      atmosphere (ISA, GFS, HRRR, IFS, ERA5)
 │ airbreathing ─► EngineDeck          │                │ AtmosphereModel.at(z)
 │   └ turbomachinery ─► ComponentMap  │                │
 └──────────────┬──────────────────────┘                │
                ▼                                       ▼
          flight (point_mass, planar, orbital_ascent, RocketPy, JSBSim)  ◄──────┘
                │   ▲
         state  ▼   │ commands (gimbal, air brake, throttle)
          gnc (controllers, actuators, sensors; design via python-control)
                │
                ▼
           FlightResult ──► core.eng / aerosim.plots / Monte Carlo
                ▲
  optimization (OpenMDAO, Dymos, pyCycle) wraps any of the above
```

## Rules

1. **Layers talk only through `core.types`.** A flight sim never sees a RocketPy
   motor or an openMotor grain; it sees a `ThrustCurve`. This is what lets you
   swap any backend with a one-line config change.
2. **Dependencies point inward.** `core` imports nothing from aerosim. `thermo`,
   `atmosphere` import only `core`. `propulsion` may use `thermo`. `flight` may use
   `atmosphere`. Only `optimization` and `missions` may import everything.
3. **Heavy libraries are optional and lazy.** Import them inside functions via
   `core.require(module, extra)`; never at module top level.
4. **SI everywhere inside.** Convert at the adapter boundary (JSBSim is feet/lbs).
5. **Every external backend has a built-in counterpart** (BATES vs openMotor,
   turbojet vs pyCycle, point-mass vs RocketPy). They cross-check each other and keep
   tests runnable without the heavy stack.
6. **Unfinished wrappers live in `adapters/`.** `propulsion/adapters/` and
   `flight/adapters/` hold wrappers around external libraries that are interface-only
   or partly built. Once one is finished and tested, move it next to its built-in
   counterpart (e.g. `flight/rocket/`). Registry names do not change, so configs keep working.

## Package layout

```
aerosim/
├── core/             contracts every layer speaks (no deps on other layers)
│   ├── types.py          ThrustCurve, EngineDeck, AtmosphereState, FlightResult
│   ├── interfaces.py     Protocols: CombustionModel, RocketEngineModel,
│   │                     AirbreathingEngineModel, AtmosphereModel, FlightSimulator
│   ├── registry.py       plugin registry (lazy: heavy libs import only when used)
│   ├── errors.py         require(): optional-dependency guard with install hint
│   ├── units.py          SI internally; convert only at the edges
│   ├── paths.py          repo configs/, outputs/ and cache folders (AEROSIM_CACHE)
│   └── eng.py            RASP .eng thrust-curve read/write
├── thermo/           chemistry & fluids
│   ├── combustion/       NASA CEA
│   │   ├── nasa_cea.py       rocket problem -> Isp, c*, Tc, gamma, station data
│   │   ├── propellants.py    aliases (LOX, RP1, Ethanol...) and blends -> CEA species
│   │   └── solid_propellants.py  KNSB/KNSU/KNDX/KNER/APCP recipes, burn rates, CEA performance
│   ├── gas/              Cantera
│   │   ├── mixture.py        air + Jet-A products, cp(T, far), isentropes, burner balance
│   │   └── kinetics.py       finite-rate (ignition delay) + equilibrium cross-check vs CEA
│   └── fluids.py         CoolProp: real-fluid props, saturation, pump power
├── propulsion/       engines -> ThrustCurve | EngineDeck
│   ├── nozzle.py         isentropic relations (shared)
│   ├── solid/            bates.py (fast BATES) · grain_motor.py (any grain stack, time-stepped)
│   │                     grains.py (BATES, finocyl, star, C, D, X, moon, rod-and-tube,
│   │                     end burner, custom outline) · propellant.py · ric.py (openMotor files)
│   ├── hybrid/           motor.py (N2O self-pressurising or regulated feed, a*G^n regression,
│   │                     O/F shift, CEA performance over O/F and Pc)
│   ├── liquid/           engine.py (CEA-based) · design.py (engine design point: CEA + losses ->
│   │                     Isp, mdot, nozzle) · cycle.py (pressure-fed, electric pump, gas
│   │                     generator, staged combustion, expander power balance) · tanks.py
│   ├── airbreathing/     ideal_turbojet.py (constant-cp or Cantera) · ramjet.py (ramjet and
│   │                     scramjet, Cantera equilibrium)
│   └── adapters/         external wrappers: openmotor (cross-check) · pycycle_engine (turbojet,
│                         turbofan) · regen (pyskyfire cooling) · turbomachinery (TurboFlow) ·
│                         feed_system (FullFlow)
├── atmosphere/       standard.py (US76, exponential above 86 km) · profile.py · weather.py
├── flight/           vehicles.py (RocketVehicle, AircraftVehicle, Stage, LaunchVehicle)
│   ├── aero.py           launcher drag build-up from geometry (friction, wave, base)
│   ├── stability.py      CG as tanks drain and stages drop, Barrowman CP, static margin,
│   │                     pitch divergence and steering needed along an ascent
│   ├── orbits.py         Earth model (WGS-84, J2, rotation), orbit elements
│   ├── rocket/           point_mass.py (3-DOF) · planar.py (attitude, TVC) ·
│   │                     orbital_ascent.py (multi-stage launcher to orbit; programme fitting
│   │                     and trajectory optimisation) · ascent6dof.py (the same ascent in
│   │                     6-DOF: attitude, TVC autopilot, wind, RocketPy wind profiles,
│   │                     python-control margins)
│   └── adapters/         rocketpy_sim (6-DOF) · jsbsim_sim (JSBSim airframe on an AeroSim
│                         engine deck, autopilot)
├── gnc/              guidance & control
│   ├── blocks.py         PID (anti-windup), Actuator (lag/rate/limits), Sensor (noise/bias)
│   ├── controllers.py    AirbrakeApogeeController, AttitudeHoldTVC (gain-scheduled)
│   ├── design.py         python-control: TVC plant, pole placement, LQR, margins, discretize
│   └── landing.py        convex powered-descent guidance (cvxpy) + closed-loop landing sim
├── terrain/          real terrain for low-level flight: dem.py (Kartverket 1 m DTM via WCS,
│                     Copernicus GLO-30 tiles, local metric grid) · route.py (least-cost valley
│                     routes, turn-radius smoothing, terrain-following altitude profile) ·
│                     flight.py (JSBSim aircraft flying a route at low level over the DEM) ·
│                     imagery.py (Sentinel-2, Kartverket N50, ESA WorldCover ground images)
├── optimization/     mdao.py (OpenMDAO components) · trajectory.py (Dymos optimal ascent)
├── missions/         runner.py (YAML mission -> backends -> FlightResult) ·
│                     slv/ (Rockot calibrated and from first principles; Strela, Start-1,
│                     LM-2C, Dnepr calibrated to their manuals)
├── plots/            matplotlib charts: thrust curves, motor history, grain burnback,
│                     flight profiles, ascent small multiples, ground tracks;
│                     replay.py: animated 3D ascent replay as a standalone HTML page;
│                     site.py + web.py: results site (local-frame 3D replays, engines page);
│                     engine_models.py + engines3d.py: 3D engine cutaways coloured by flow fields;
│                     ascent_closeup.py: Rockot up close through the atmosphere's layers;
│                     ascent_data.py + ascent_dashboard.py + ascent_report.py: one ascent's flight
│                     data as a paper-style dashboard page and a LaTeX report (PGF figures);
│                     orbit.py: satellite orbit propagated live in the page (J2, real Earth / Sun);
│                     turbojet.py: pyCycle turbojet station by station (section, compressor map);
│                     terrain_site.py: low-level flights over a terrain mesh;
│                     mission.py + data/mission/: what the ascent and orbit pages share (timeline,
│                     globe, launcher models, overlays);
│                     data/: bundled three.js, fonts, coastlines and the F-16 and
│                     Burevestnik models, copied from CadStudio (see their ATTRIBUTION.md)
└── cli.py            aerosim run | backends | atm
configs/              YAML missions, one folder per vehicle kind (see configs/README.md)
tests/                pytest, one folder per package folder (core, thermo, propulsion, ...)
```

`adapters/` folders hold wrappers around external libraries. Everything outside them is a
built-in model.

## Adding a backend

```python
from aerosim.core import ThrustCurve, registry, require

@registry.register("rocket_engine", "hybrid")
class HybridMotor:
    def __init__(self, **params): ...
    def thrust_curve(self) -> ThrustCurve: ...
```

Import it in the layer's `__init__.py` (or `adapters/__init__.py` if it wraps an
unfinished external library), add an example config under `configs/` and a
test in the matching `tests/<layer>/` folder. Done.

## Who does which chemistry

| Question | Tool | Where |
|---|---|---|
| Liquid propellant density, vapour pressure, tank blowdown, coolant props, pump work | **CoolProp** (real-fluid equations of state) | `thermo/fluids.py`, `propulsion/liquid/tanks.py` |
| Rocket chamber: flame temperature, products, c*, Isp through the nozzle | **NASA CEA** (equilibrium; shifting or frozen expansion) | `thermo/combustion/nasa_cea.py` |
| Gas-turbine flow path: cp(T), γ, enthalpy/entropy of air and burned gas along compressor → burner → turbine → nozzle | **Cantera** (mixture thermo) | `thermo/gas/mixture.py` |
| How *fast* chemistry happens: ignition delay, gas generators, residence time, non-equilibrium | **Cantera** (finite-rate kinetics) | `thermo/gas/kinetics.py` |

CEA and Cantera overlap on equilibrium; `test_cantera_and_cea_agree_on_chamber`
holds them within 0.3 %. Data flow for a liquid engine:
tank (CoolProp: how much propellant, at what state) → chamber (CEA: what it
burns to) → `ThrustCurve`. For a jet engine: ISA air → Cantera gas through the
cycle → `EngineDeck`.

Solid propellants are CEA problems too: the whole grain is one premixed reactant
(e.g. KNO3 + sorbitol, AP + Al + HTPB). Ingredients missing from CEA's database
(sugars, HTPB) are custom reactants in `thermo/combustion/solid_propellants.py`. The BATES
model tabulates c*(Pc) and an effective γ (chosen so the ideal nozzle reproduces
CEA's Cf, including condensed K2CO3 / Al2O3) and solves the chamber mass balance
at every web step.

## Control: three different jobs

| Job | Where | Tool |
|---|---|---|
| **Design** a controller on a linear model: gains, margins, LQR, step response | `gnc/design.py` | python-control |
| **Fly** it: discrete controller + actuator + sensor inside the nonlinear sim | `gnc/blocks.py`, `gnc/controllers.py`, flight sims (`controller=`) | built-in |
| **Plan** the best command history offline (throttle schedule, max-q) | `optimization/trajectory.py` | Dymos (OpenMDAO) |

Typical loop: Dymos finds the optimal throttle/pitch schedule → python-control
designs the tracking/attitude loop around it → the flight sim verifies the
closed loop with actuator limits, sensor noise, wind and gusts.

Flight sims call `controller.update(t, state)` every `controller.dt` and hold the
command (zero-order hold) through an `Actuator`. Point-mass supports `airbrake`;
planar supports `gimbal` (TVC). Gains for TVC scale with thrust (control
authority is T·l/I).

## Turbomachinery → cycle → flight

`propulsion/adapters/turbomachinery.py` turns blade geometry into a `ComponentMap` (TurboFlow
meanline). `propulsion/adapters/pycycle_engine.py` consumes maps in its Compressor/Turbine elements
and sweeps altitude × Mach × power into an `EngineDeck`. The flight layer
(JSBSim, `flight/adapters/jsbsim_sim.py`) only ever sees the deck.

## Solid motors: two models, one propellant interface

`BatesMotor` (web-stepped, cylindrical grains only) is the fast model for
optimisation loops. `GrainMotor` time-steps any stack of grains: closed-form
geometry for BATES, rod-and-tube and end burners; every other core shape is drawn
on a grid and regressed with a fast-marching distance transform (scikit-fmm),
perimeter from marching squares (scikit-image). Both use `solid/propellant.py`
(manual, NASA CEA library, or openMotor-style tabbed burn-rate laws) and the
shared `solve_pressure` mass balance. `ric.py` reads openMotor files (format only);
the openMotor adapter stays as an independent cross-check. GrainMotor is a clean
implementation, so AeroSim's licence is unaffected by openMotor's GPL.

## Orbital ascent

`flight/rocket/orbital_ascent.py` flies a `LaunchVehicle` (stages bottom to top)
over a rotating WGS-84 Earth with J2 (`flight/orbits.py`): vertical rise, pitch
kick along the rotation-corrected launch azimuth, gravity turn, programmed pitch
with yaw nulling of out-of-plane velocity, closed-loop climb-rate insertion burn,
coast to apogee and a circularisation burn. `solve_program` fits programme and
vehicle parameters to orbit or waypoint targets by least squares; the Rockot
example (`scripts/calibrate_rockot.py`) uses it to calibrate unpublished stage
masses to the User's Guide reference trajectory.

That calibration is grey-box parameter estimation: it reproduces the reference,
but the fitted masses absorb whatever the model gets wrong. The first-principles
route predicts instead and keeps the reference for checking only:

- engines: `propulsion/liquid/design.py` runs NASA CEA at the published chamber
  pressure and mixture ratio, averages shifting-equilibrium and frozen expansion,
  and applies textbook c* and Cf efficiencies (0.98 each, not tuned). The nozzle
  comes from the expansion ratio, the exit diameter, or a published vacuum /
  sea-level Isp pair (their difference fixes A_e/mdot). `Stage.from_engines`
  mixes engines into a stage; propellant = mass flow x burn time.
- drag: `flight/aero.py` builds Cd(M) from length, diameter and nose length.
- steering: `optimize_program` chooses the programme that maximises delivered
  mass (last-stage propellant left in the final orbit) under constraints
  (bounded Nelder-Mead with penalties), as a guidance designer would.

`scripts/predict_rockot.py` applies this to Rockot and then compares
with the guide's waypoints.

## Plotting

`aerosim.plots` returns matplotlib figures in one validated, colour-vision-safe
palette (light and dark), one y-axis per panel, small multiples instead of twin
axes, text in ink colours, legends whenever there are two or more series.
`plots/replay.py` writes an animated 3D replay of one or more ascents as a
standalone HTML page that works offline (three.js and flight data embedded): globe with
coastlines (Natural Earth, public domain), live telemetry, charts and time
controls.

## Engines and vehicles beyond solid rockets

- **Liquid cycles** (`propulsion/liquid/cycle.py`): one steady power balance per cycle. Pump
  work is the real-fluid isentropic enthalpy rise (CoolProp); turbine drive gas is CEA
  equilibrium at the generator / preburner mixture ratio that gives the turbine-inlet
  temperature. Open cycles solve the turbine flow; closed cycles solve the turbine pressure
  ratio (staged combustion) or pump discharge pressure (expander). The expander's turbine
  inlet temperature comes from pyskyfire's coupled hot-gas / wall / coolant solution
  (`adapters/regen.py`), which also replaces the assumed jacket pressure drop.
- **Hybrids** (`propulsion/hybrid/motor.py`): oxidizer from the two-phase N2O tank (or a
  regulated flow), fuel from a*G^n regression, chamber pressure from the mass balance with
  c*(O/F, Pc) tabulated from CEA. Registered as a `rocket_engine`, so it flies on every
  rocket simulator (`configs/hybrid/`).
- **Ramjet / scramjet** (`propulsion/airbreathing/ramjet.py`): stream-tube cycles on Cantera,
  burner at equilibrium (dissociation included), shifting-equilibrium nozzle.
- **Gas turbines in pyCycle** (`adapters/pycycle_engine.py`): turbojet and two-spool
  turbofan, design point plus map-based off-design, `deck()` for flight.
- **Aircraft** (`flight/adapters/jsbsim_sim.py`): a JSBSim airframe with its own engines shut
  down and an external thrust force driven by any `EngineDeck`; fuel flow drains its tanks.
- **Booster landing** (`gnc/landing.py`): lossless-convexification powered descent (SOCP,
  cvxpy, built once with parameters and re-solved), flown with drag and wind and replanned.

## Roadmap

1. RocketPy: fins / drag from geometry, parachute descent validation.
2. pyCycle: turbine cooling and bleed flows (closes the J79 TSFC gap); rating limits
   (spool speed, T4 at altitude) instead of a fixed T4 schedule for decks.
3. NASA CEA done: add transport properties (cea transport=True) for regen-cooling heat flux.
4. Monte Carlo module (dispersions on wind, thrust, Cd) in `missions/`.
5. ERA5 reanalysis adapter (`cdsapi`) for post-flight reconstruction.
6. FullFlow feed-system coupling for liquid blowdown; hybrid regression laws fitted to
   firing data; landing guidance with aerodynamics in the convex problem.
7. Two-phase injector model (Dyer / HEM) for N2O, replacing SPI.
8. Kerosene/ethanol kinetics mechanisms; 1-D finite-rate nozzle with Cantera.
9. Controllers in mission YAML; throttle command for liquid engines (Dymos schedule
   tracking in closed loop); full 6-DOF TVC/fin control via RocketPy controllers.
10. Erosive burning and ignition transient in GrainMotor; nozzle throat-length and
    convergence losses (GrainMotor Isp runs 0-8 % above openMotor without them).
11. Dymos: gravity-turn ascent with pitch control; IPOPT via pyoptsparse when available.
12. Orbital ascent: drop-zone impact points, payload-vs-orbit sweeps, SSO plane change.
