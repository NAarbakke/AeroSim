# Documentation

Written by hand:

- [architecture.md](architecture.md): how the layers fit together, the design rules, the full
  annotated package layout, and how to add a backend
- [status.md](status.md): what each module does and how far it has been validated
- [development.md](development.md): setting up the environment, running the tests and every
  build script, and what `outputs/` holds
- [licensing.md](licensing.md): licences of the optional dependencies (openMotor, JSBSim, ...)
- `references/<vehicle>/README.md`: where to get each launcher's user's guide (the PDFs are
  kept locally, out of git)

Generated (rebuild with the scripts in `scripts/`, see development.md):

- `site/`: the results website; open `site/index.html`
- `reports/rockot/`: LaTeX flight-data report of both Rockot models
- `briefings/rockot/`: technical note (PDF), slide deck (PPTX) and 3D replay page
