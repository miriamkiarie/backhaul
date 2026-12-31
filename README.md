# Backhaul: how far do our trucks drive with nothing in them?

[![ci](https://github.com/miriamkiarie/backhaul/actions/workflows/ci.yml/badge.svg)](https://github.com/miriamkiarie/backhaul/actions/workflows/ci.yml)

A truck that drives empty burns fuel and earns nothing. This project measures empty driving on a
REAL fleet (Kampala pit-emptying trucks, GPS records from 2015) and, separately, uses a SIMULATED
Kenyan freight corridor to teach when return-load matching helps.

**The result in one line:** a third of loads went to the farther treatment plant. Using the nearer one would have cut
about 12% of the distance driven.

**What it shows I can do:** turn raw GPS records into a business answer, and notice when the popular idea (return cargo)
does not fit the real fleet. The reasons behind each choice are in [docs/decisions.md](docs/decisions.md).

![Dashboard summary: km driven each week, and the same jobs sent to the nearer plant](docs/screenshots/summary.png)

```mermaid
flowchart LR
  A[Truck GPS files] --> B[Inbox checks]
  B -- broken --> Q[Quarantine + reason]
  B -- good --> D[(DuckDB<br/>jobs, trucks)]
  D --> E[Loaded and empty legs]
  E --> W[What if: nearer plant]
  W --> F[Dashboard]
  S[SIMULATED corridor] -.separate tab.-> F
```

## Real result (run on the full Kampala files, 21 Dec 2026, repeated 31 Dec 2026 with the same numbers)

- 5,653 jobs by 33 trucks, 30 Mar to 25 Jun 2015. 212 jobs more than 30 km from both plants were set aside as out-of-town trips or GPS errors, leaving 5,441.
- About 75,600 km driven, 13.9 km per job. Half the km between jobs are empty, and that is structural: a sludge truck goes customer, plant, customer, and cannot carry anything back.
- 1,764 loads (32%) went to the farther of the two treatment plants. Sending each to the nearer plant would have saved about 9,300 km (12%).
- So for this fleet the lever is shorter empty legs (which plant, which job next), not return cargo.
- Caveats: straight-line distance times 1.35, not road distance. Lubigi plant coordinates are approximate [VERIFY]. There may be good reasons for the farther plant (hours, queues, fees).

Data: openwashdata `fslogisticskampala`, CC BY 4.0 (https://github.com/openwashdata/fslogisticskampala). Credit it whenever you show these numbers.

## Where things are

| Folder | What it holds |
|---|---|
| `src/backhaul/ingest_core.py` | The ingestor: stable-file check, fingerprint, all-or-nothing load, quarantine with a reason, ledger |
| `src/backhaul/formats.py` | Kampala trips, trucks, and a generic format for your own fleet's export |
| `src/backhaul/fleet.py` | Turns jobs into loaded and empty legs, the nearer-plant what-if and GPS speed flags |
| `src/backhaul/geo.py, scenario.py, matching.py, simulate.py` | The SIMULATED corridor and matching rules (greedy, nearest-first, Hungarian) |
| `app/dashboard.py` | Summary for fleet managers, Map, Per truck, Corridor simulation (SIMULATED), Data health |
| `notebooks/00 to 05` | Step-by-step notebooks on distances, matching, simulation and sensitivity (SIMULATED data) |
| `configs/project.yaml` | All assumptions, each marked |

## Set up (PowerShell, inside this folder)

    uv venv --python 3.12 .venv
    uv pip install --python .venv\Scripts\python.exe --require-hashes -r requirements-dev.lock
    .venv\Scripts\python.exe -m pytest -q          # 28 tests

On Mac or Linux, use `.venv/bin/python` wherever you see `.venv\Scripts\python.exe`.

## Run it on real data

1. Download `trips.csv` and `trucks.csv` from https://github.com/openwashdata/fslogisticskampala/tree/main/inst/extdata and copy them into `data\inbox\`.
2. `.venv\Scripts\python.exe scripts\ingest.py`
3. `.venv\Scripts\python.exe scripts\build.py`
4. `.venv\Scripts\python.exe -m streamlit run app\dashboard.py`

### Files the ingestor accepts

- **Kampala trips**: `fid, numberplate, date, time, lat, lon, plant`
- **Trucks**: `numberplate, volume`
- **Your own fleet**: `truck_id, timestamp, lat, lon, plant`

Refused (quarantined with a reason): missing time, position or truck; impossible coordinates; the
same job twice; a job already stored with a different time or place.

## How changes get shipped (CI/CD)

```mermaid
flowchart LR
  P[Push] --> C[Style, security scan,<br/>tests, known-vulnerability check]
  C -- all pass --> B[Build the image]
  B --> T[Start it and try it]
  T -- main branch only --> R[(Image store,<br/>tagged with the commit)]
  C -- any fail --> X[Stop]
  T -- fail --> X
```

The steps are in [.github/workflows/ci.yml](.github/workflows/ci.yml). The trial run loads an empty inbox, draws the dashboard page and checks that the server answers. It holds no real data, so it proves the app starts, not that the numbers are right. The tests do that part.
The image that was tried is the one that gets published, as `ghcr.io/miriamkiarie/backhaul`, tagged `latest` and `sha-` plus the first
12 characters of the commit. To go back to an older version, run the older tag. Nothing is deployed to a public website: the pipeline stops at a ready-to-run image.

To run it with Docker, using your own `data` folder:

    docker build -t backhaul .
    docker run --rm -p 127.0.0.1:8501:8501 -v "${PWD}/data:/app/data" backhaul

Then open http://127.0.0.1:8501. To load files first, add `python scripts/ingest.py` to the end of the second command.

## What was and was not run

- Tests, ruff (all code except the notebooks) and bandit pass from a clean install of the lock file (Linux, Python 3.12). The real-result numbers above come from the full Kampala files.
- The automatic checks skip one known issue in Pillow (CVE-2026-137940), which has no fixed release yet. Streamlit brings Pillow in, and this project never opens images.
- Not run on Windows yet. Road distances are not used (no routing service). The corridor tab is simulated and is not evidence about any real fleet.
