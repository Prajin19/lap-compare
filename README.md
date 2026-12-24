# Lap compare

See where, and why, one F1 lap was faster than another, and how a race was won. Pick a
race, a session and two drivers from 2023 onwards. No account needed.

## Run it

Needs Python 3.10 or newer. In PowerShell, from this folder:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m lapcompare
```

The page opens at http://localhost:8021. A new comparison takes about 15 seconds to
download; after that it is kept in one database file, `data/lapcompare.db`.

## Run it in Docker

The image holds a demo: one race weekend, which works without the internet.

```powershell
docker build -t lapcompare .
docker run --rm -p 127.0.0.1:8021:8021 lapcompare
```

For every race since 2023, leave out demo mode and give it somewhere to keep its data:

```powershell
docker run --rm -p 127.0.0.1:8021:8021 -v lapcompare-data:/app/data lapcompare --no-browser
```

## Put the demo online

`render.yaml` describes the demo for [Render](https://render.com)'s free plan: no account
keys and no database server are needed. The demo never contacts the data service, because
visitors would share its limit of 30 requests a minute. `python -m lapcompare.demo` makes
the demo's data again.

## Play a race as if it were live

This replays finished races from their recorded timing data. It is not connected to races
happening now: OpenF1 charges for data during a session.

Open the **Live** tab, pick a race and choose **Watch race**. You can pause, change the speed
and jump to a lap. **Signal** damages the feed on purpose, to show how the page recovers. To see the raw feed in the terminal instead:

```powershell
.venv\Scripts\python -m lapcompare.simulator 2026 "abu dhabi" --lap 10 --speed 20
```

This prints the race as it unfolds. Leave out `--lap` to start before the lights go out,
add `--sprint` for a sprint, and press Ctrl+C to stop.

## How far to trust it

- The gap equals official timing at the end of each sector and at the finish.
- In the Race tab, gaps at the end of each lap agree with the official result to about 0.05 s.
- Tyre wear is an estimate: the fuel effect comes from the whole field, and traffic can look
  like wear. Wet races get no estimate.
- On the Laps tab, the gap between timing lines is an estimate, from about four readings
  a second. With the sector times hidden, six test comparisons were typically 0.03 s out
  and 0.11 s at worst.
- Lap start times in the data can be over a second out. The app corrects this by
  lining up the two speed traces and checking the cars' positions.
- "Braked later" is only stated when the difference is bigger than the error, usually
  about 30 m.
- "Fastest" skips laps the stewards deleted, read from race control messages. Tyres and
  weather are shown, with a warning when two laps are not like for like.

## Code

| File | Job |
|---|---|
| `lapcompare/source.py` | Downloads data, within the service's limits |
| `lapcompare/store.py` | Keeps every answer, compressed, in one SQLite file |
| `lapcompare/demo.py` | Collects and serves the data for the public demo |
| `lapcompare/align.py` | Places both laps on the track outline and matches their clocks |
| `lapcompare/explain.py` | Splits the lap into corners and says who gained, and how |
| `lapcompare/conditions.py` | Finds deleted laps, tyres and weather |
| `lapcompare/compare.py` | Joins those into one comparison |
| `lapcompare/field.py` | Everyone's gap to pole by sector, ideal laps and cut-offs |
| `lapcompare/habits.py`, `many.py` | What a driver does differently over several laps |
| `lapcompare/race.py` | Gaps, positions, stops and passes for a whole race |
| `lapcompare/wear.py` | Estimates tyre wear with the fuel effect taken out |
| `lapcompare/web/replay.js`, `replay-math.js` | Replays both laps on the map |
| `lapcompare/season.py` | Teammates in qualifying across a season |
| `lapcompare/web/share.js` | Saves the map and headline as a picture |
| `lapcompare/simulator.py` | Plays a finished race as a live stream of messages |
| `lapcompare/faults.py` | Damages the feed on purpose, for testing |
| `lapcompare/intake.py` | Repairs a damaged feed |
| `lapcompare/pitstop.py` | Where a driver would rejoin after a stop |
| `lapcompare/accuracy.py`, `web/accuracy.js` | Scores the pit stop predictions on past races, and the Accuracy page |
| `lapcompare/live.py`, `web/live.js` | The state of a race as it runs, and the Live page |
| `lapcompare/server.py`, `web/` | The local page |

The plan and the rules behind each part are in `docs/ROADMAP.md`. Every push runs the tests on
Linux and Windows (`.github/workflows/tests.yml`). To run them here, without a network:

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
node --test tests/replay.test.js tests/share.test.js tests/live.test.js tests/accuracy.test.js tests/together.test.js
```

## Credits

Inspired by the F1 project in [data-science-projects](https://github.com/DylanTombs/data-science-projects)
by Dylan Tombs. The code here was written from scratch and is under the MIT licence (see `LICENSE`). Data from [OpenF1](https://openf1.org) and MultiViewer.
OpenF1's data, including the copy in `demo/demo.db`, is for non-commercial use only
([CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)).
Not affiliated with Formula 1.
