# Offline development

Windows, Python 3.11 x64. From the checkout run the following in PowerShell.

```powershell
py -3.11 -m venv .venv
.venv/Scripts/python -m pip install -e ".[desktop,dev]"
.venv/Scripts/python -I -m turning.environment --qt
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m ruff check src tests
```

On Debian use python3 -m venv .venv, then .venv/bin/python. For headless use omit desktop and --qt. The proposed workflow in offline-ci.yml.example uses isolated installs. GitHub requires workflow permission to activate it. Do not add a sibling project to PYTHONPATH. The initial desktop choice is PySide6 Essentials to keep a small Qt 6 dependency and allow a clean frontend port. Existing PyQt bindings are outside the boundary. Record native and Qt redistribution terms before packaging installers.

## Gate evidence

P0 Windows x64 Python 3.11.9, cadquery-ocp-novtk 8.0.1.1.0, Qt 6.12.1 offscreen. Semicircle area 1.5707963267948966 mm² and package import in an isolated subprocess. The proposed independent container jobs target Debian Bookworm/Python 3.11 and Trixie/Python 3.13. They do not establish which OS, LinuxCNC version, INI or remaps are installed on the lathe PC. Machine qualification remains unverified. Do not execute research output on machinery.

No application modules have been imported from predecessor repositories. See REUSE.csv before considering any source transfers.

P1 · 15 local tests including Windows/Qt smoke and strict schema round trips for the journal and bushing profile subset. Fixtures are operator inputs only. Headless and desktop clients share physical mm records. Existing stock and bushing studies have no runtime role.

P2 · 21 tests pass locally. Run python -m turning.inspect --file examples/journal.json --svg section.svg with a new output name. Geometry only. Equal-setback breaks are explicit edits on straight neighbors. Curved-neighbor edits, revision-aware remapping beyond equivalent coverage and guide overlays remain to be qualified.
