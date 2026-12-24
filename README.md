<p align="center"><img src="docs/images/hero.svg" width="100%" alt="Lap Compare. Five red lights go out, then the real pole lap from Abu Dhabi 2026 races the slowest qualifying lap round the track."></p>

<p align="center">
  <a href="https://github.com/Prajin19/lap-compare/actions/workflows/tests.yml"><img src="https://github.com/Prajin19/lap-compare/actions/workflows/tests.yml/badge.svg" alt="Test status"></a>
</p>

<p align="center">
  <a href="#what-it-does">What it does</a> &nbsp;|&nbsp;
  <a href="#run-it">Run it</a> &nbsp;|&nbsp;
  <a href="#the-tools-and-what-each-one-does">Tools</a> &nbsp;|&nbsp;
  <a href="#how-each-result-is-made">How each result is made</a> &nbsp;|&nbsp;
  <a href="#how-far-to-trust-it">Accuracy</a> &nbsp;|&nbsp;
  <a href="#the-code">Code</a>
</p>

Lap Compare is a web app that runs on your own computer. It downloads public Formula 1 timing data and answers
three questions:

- **Where was this lap won?** Any two laps, corner by corner, with the reason in plain words.
- **How was this race won?** Gaps, stops, tyres and passes, or the whole race replayed as if it were live.
- **What happens if they stop now?** Where a driver would rejoin after a pit stop, scored on 1,051 real stops.

It covers every race since 2023 and needs no account.

<p align="center"><img src="docs/images/live.gif" width="100%" alt="A recording of the Live page. Cars move round the Abu Dhabi track while the running order, gaps and tyres update."></p>
<p align="center"><i>The Live page replaying lap 24 of the 2026 Abu Dhabi Grand Prix at five times real speed.</i></p>

<img src="docs/images/kerb.svg" width="100%" alt="">

## What it does

### Laps: where the time went

Pick two drivers. The track is coloured by who gained in each part, with a sentence saying why.

<img src="docs/images/laps.png" width="100%" alt="Hadjar's pole lap against Verstappen's. The track map is coloured by who gained in each section, beside a list of reasons.">

<table>
<tr>
<td width="38%"><img src="docs/images/lap-replay.gif" width="100%" alt="Two dots race round the track map while a close-up shows the metres between the cars."></td>
<td><img src="docs/images/charts.png" width="100%" alt="Charts of the gap, speed, throttle, brake and gear along the lap for both drivers."></td>
</tr>
<tr>
<td>Replay both laps from the same moment. The close-up shows the true distance between the cars.</td>
<td>Gap, speed, throttle, brake and gear, lined up by position on the track.</td>
</tr>
</table>

**Habits** checks several laps by each driver, and reports only the differences that keep happening.

<img src="docs/images/habits.png" width="100%" alt="Three habits found between Hadjar and Verstappen, each with the number of laps it was seen on.">

### Qualifying: everyone against pole

<img src="docs/images/qualifying.png" width="100%" alt="Every driver's gap to pole, split into three sectors.">

**Ideal laps** adds up each driver's three best sectors, and shows where that lap would have put them.

<img src="docs/images/ideal.png" width="100%" alt="A table of best laps, ideal laps, time left behind and the place each ideal lap would have earned.">

### Race: how it was won

<img src="docs/images/race.png" width="100%" alt="Verstappen beat Piastri by 1.672 seconds. Charts show the gap and the position of every car on each lap.">

<img src="docs/images/race-tyres.png" width="100%" alt="Each driver's tyres and stops as coloured bars, in finishing order.">

**Tyre wear** is estimated after taking out the effect of the car getting lighter as it burns fuel.

<img src="docs/images/wear.png" width="100%" alt="Fuel-corrected lap times against tyre age, with a fitted line for each stint.">

### Live: a race as it happens

Pause, change speed or jump to a lap. The page is told only what was known at that moment in the race.

<img src="docs/images/live.png" width="100%" alt="The Live page with the track map and the full running order.">

**If a driver stopped for tyres now** gives the place, the cars on either side, and whether there is traffic.

<img src="docs/images/live-pit-stops.png" width="100%" alt="For each driver: place now, place after a stop, and the cars that would be ahead and behind.">

Choose a **Bad** signal and messages are lost, repeated and delayed on purpose. The page repairs the race as it goes
and counts what it fixed.

<img src="docs/images/live-bad-signal.png" width="100%" alt="The Live page on a bad signal, with a line counting repeated, late and recovered messages.">

> The Live page replays finished races. It is not connected to races happening now, because OpenF1 charges for data
> during a session. The messages have the same shape as OpenF1's live stream, so it could be connected later.

### Teammates: a whole season in one view

<img src="docs/images/teammates.png" width="100%" alt="Qualifying gaps between each pair of teammates over the 2026 season.">

### Accuracy: the app marks its own work

<img src="docs/images/accuracy.png" width="100%" alt="84% of pit stops predicted within one place, compared with three simple guesses.">

### On a phone, in the light, and as a picture

<img src="docs/images/phones.png" width="100%" alt="The Laps, Race and Live pages on a phone.">

<table>
<tr>
<td width="50%"><img src="docs/images/light.png" width="100%" alt="The Laps page in light colours."></td>
<td width="50%"><img src="docs/images/share.png" width="100%" alt="The picture made by the Save as picture button."></td>
</tr>
<tr>
<td>Colours follow your computer's light or dark setting.</td>
<td><b>Save as picture</b> makes this in the browser. Nothing is uploaded.</td>
</tr>
</table>

<img src="docs/images/kerb.svg" width="100%" alt="">

## Run it

You need Python 3.10 or newer. In PowerShell:

```powershell
git clone https://github.com/Prajin19/lap-compare.git
cd lap-compare
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m lapcompare
```

The page opens at http://localhost:8021. A new comparison takes about 15 seconds to download. After that it is kept
in `data/lapcompare.db` and opens at once.

**Try it without the internet.** The repository includes one race weekend, Abu Dhabi 2026:

```powershell
.venv\Scripts\python -m lapcompare --demo
```

**Or use Docker.** The first command builds the image. The second runs that one weekend, and the third runs the full app:

```powershell
docker build -t lapcompare .
docker run --rm -p 127.0.0.1:8021:8021 lapcompare
docker run --rm -p 127.0.0.1:8021:8021 -v lapcompare-data:/app/data lapcompare --no-browser
```

**Watch the raw messages in a terminal:**

```powershell
.venv\Scripts\python -m lapcompare.simulator 2026 "abu dhabi" --lap 10 --speed 20
```

<img src="docs/images/kerb.svg" width="100%" alt="">

## The tools, and what each one does

<img src="docs/images/grid.svg" width="100%" alt="Python, NumPy, SQLite, server-sent events, JavaScript, SVG, Canvas, Docker, pytest and GitHub Actions, lined up like a starting grid.">

NumPy is the only package the app needs. Everything else comes with Python or the browser, so there is nothing to
build and very little to keep up to date.

| Tool | What it does here | Why this one |
|---|---|---|
| **Python** | All the analysis, the race replay and the web server | One language from download to answer |
| **NumPy** | Places cars on the track, matches clocks, fits tyre wear | Thousands of readings per lap, handled in one step |
| **`http.server`** | Serves the page and a small JSON API, one thread per visitor | Already in Python, and enough for one computer |
| **Server-sent events** | Sends the live race to the page five times a second | Data only flows one way, and browsers can reconnect |
| **SQLite** and **zlib** | Keep every answer, compressed, in one file | No database server to install |
| **`ThreadPoolExecutor`** | Asks for several tables at once | Most of the waiting is for the network |
| **JavaScript** | Six views, in plain files that share one page | No framework and no build step |
| **SVG** | Track maps and every chart | Sharp at any size, and each part can be labelled and clicked |
| **`requestAnimationFrame`** | Moves the cars smoothly between position readings | Runs in step with the screen |
| **Canvas** | Draws the picture you can save | Makes an image file inside the browser |
| **CSS variables** | Light and dark colours, and the phone layout | One set of styles for everything |
| **pytest** and **`node --test`** | 235 Python tests and 29 page tests | None of them need the internet |
| **Docker** | Runs the app the same way anywhere, without administrator rights | One command to start |
| **GitHub Actions** | Runs every test on Linux and Windows after each push | Finds problems that only appear on one system |

### How the pieces fit together

```mermaid
flowchart LR
    subgraph web["Public data"]
        O["OpenF1<br>timing, telemetry, positions"]
        M["MultiViewer<br>track outlines"]
    end
    subgraph py["Python"]
        S["source.py<br>downloads within the limits"]
        D[("SQLite<br>store.py")]
        A["Analysis<br>compare, race, field,<br>habits, wear, season"]
        L["Live race<br>simulator, intake,<br>live, pitstop"]
        H["server.py"]
    end
    subgraph page["Browser"]
        V["Six views in JavaScript"]
        G["SVG maps and charts"]
    end
    O --> S
    M --> S
    S <--> D
    S --> A --> H
    S --> L --> H
    H -- "JSON" --> V
    H -- "server-sent events" --> V
    V --> G
```

<img src="docs/images/kerb.svg" width="100%" alt="">

## How each result is made

### 1. Downloading within the limits

OpenF1 allows 3 requests a second and 30 a minute. `source.py` remembers when its last 30 requests went out and waits
its turn. Finished sessions never change, so each answer is downloaded once and kept.

```mermaid
sequenceDiagram
    participant P as Page
    participant S as source.py
    participant D as SQLite
    participant O as OpenF1
    P->>S: Laps for this session?
    S->>D: Is it saved?
    alt Saved
        D-->>S: Compressed answer
    else Not saved
        S->>S: Wait for a free place in the limit
        S->>O: Ask
        O-->>S: JSON
        S->>D: Compress and save
    end
    S-->>P: Rows
```

Each answer is stored under a hash of its web address. A write-ahead log lets several threads, or two copies of the
app, use the file at the same time.

### 2. Comparing two laps

The hard part is that the raw data does not line up. Speed and position arrive only about four times a second, and
each lap's published start time can be more than a second out.

<img src="docs/images/clocks.svg" width="100%" alt="An orange speed trace slides sideways until it lies on top of a blue one.">

```mermaid
flowchart TD
    A["Speed readings, about 4 a second"] --> B["Add up speed over time<br>to get distance"]
    P["Car positions, x and y"] --> C["Find the nearest point<br>on the track outline"]
    B --> D["Stretch the distance so it is right<br>at every official sector time"]
    C --> D
    D --> E["Slide the two clocks up to 3 s<br>until the speed traces overlap best"]
    E --> F["At every point on the track:<br>gap = B's time there - A's time there"]
    F --> G["Cut the lap at the fastest point<br>between corners"]
    G --> H["Name who gained in each section, and why"]
```

- **The clock search** takes 0.1 s steps, then 0.02 s steps around the best one. It picks the shift with the smallest
  squared difference in speed.
- **The reasons** come from four measurements: where braking began, the slowest speed, where full throttle began, and
  top speed. A difference smaller than the error in the data is not mentioned.
- **Deleted laps** are found in the stewards' messages and skipped when looking for the fastest.

### 3. Finding real habits

One lap can be a fluke, so `habits.py` uses up to five quick laps from each driver. A difference must pass a 99% t-test,
be big enough to matter, and show on at least 80% of the laps. Each lap counts once per kind of corner, because an
error in one lap's position affects all of its corners.

### 4. Separating tyre wear from fuel

Tyres get slower with age, while a car gets faster as it burns fuel. Within one stint both change by one lap at a
time, so they cannot be told apart. Drivers stop on different laps, though, so the whole field together can show it:

```
lap time = driver + tyre + wear x tyre age - fuel x lap number
```

`wear.py` solves this for every driver at once with weighted least squares, giving odd laps less weight. It then
repeats the sum 30 times with drivers redrawn at random. If the answers disagree too much, it says so and gives no
estimate.

### 5. Replaying a race as if it were live

<img src="docs/images/feed.svg" width="100%" alt="Messages travel from the simulator to the live page. Lost ones are found again in the full record, and repeated ones are ignored.">

`simulator.py` turns a finished race back into messages, each sent no earlier than it could have been known. A lap
starts empty and fills in as each sector ends. The final result is never sent.

```mermaid
sequenceDiagram
    participant S as Simulator
    participant F as Faulty
    participant I as Intake
    participant R as RaceState
    participant W as Live page
    S->>F: Every message, in order
    F->>I: Some late, repeated or lost
    I->>I: Ignore repeats
    I->>S: Every 30 s: what did I miss?
    S-->>I: Missing messages
    I->>R: Apply by when it happened
    loop 5 times a second
        R->>W: Order, gaps, tyres, positions
        W->>W: Draw the cars at 60 frames a second
    end
```

If the page loses its connection, it has 20 seconds to rejoin the same race.

**Where the cars are** comes from position data, not video. Every car reports x and y about four times a second. The
page draws them slightly behind the newest reading, so they can glide from one to the next.

### 6. Predicting a pit stop

<img src="docs/images/pitstop.svg" width="100%" alt="Piastri leaves the lead, drives down the pit lane, loses 21.6 seconds and rejoins seventh between Hamilton and Leclerc.">

```mermaid
flowchart LR
    A["Stops already made<br>in this race"] --> B{"Three or more?"}
    B -- Yes --> C["Middle value of what<br>those stops cost"]
    B -- No --> D["Last year's cost here,<br>or the quickest stop so far"]
    C --> E["Add it to the driver's<br>gap to the leader"]
    D --> E
    E --> F["Find the gap it falls into"]
    F --> G["Place, cars either side, traffic"]
```

The cost of a stop is the time lost to the cars that stayed out, from just before the pit lane until 20 seconds after
it. Stops behind a safety car or red flag are left out, because they cost much less.

### 7. Marking the predictions

`accuracy.py` replays every race of 2025 and 2026. Five seconds before each stop it asks for a prediction, using only
what was known then, and compares it with what happened.

| Prediction | Within one place | Exact |
|---|---|---|
| **This predictor** | **84%** | **56%** |
| Every stop costs 22 s | 81% | 49% |
| Loses the usual number of places | 51% | 22% |
| Stays in the same place | 24% | 11% |

- That is **1,051 stops in 45 races**. The two races used for tuning are not counted.
- Drawing whole races again at random puts the likely result for other races between 79% and 89%.
- It does best when nobody else is stopping: 94% within one place.
- It does worst when three or more others stop together (45%) and in races with rain (67%).
- **597 stops** behind a safety car or red flag are not scored. That is about a third of them all.

<img src="docs/images/kerb.svg" width="100%" alt="">

## How far to trust it

- **Lap gaps** equal official timing at the end of each sector. In between they are estimates: with the sector times
  hidden, six test comparisons were typically 0.03 s out, and 0.11 s at worst.
- **Race gaps** at the end of each lap agree with the official result to about 0.05 s.
- **"Braked later"** is only said when the difference is bigger than the error, usually about 30 m.
- **Tyre wear** is an estimate. Traffic can look like wear, and races with wet tyres get none.

## Testing

Every push runs all the tests on Linux and Windows. It also builds the Docker image and checks that it works with the
internet switched off.

```mermaid
flowchart LR
    P["git push"] --> A["Linux, Python 3.10"]
    P --> B["Linux, Python 3.13"]
    P --> C["Windows, Python 3.13"]
    P --> D["Docker image,<br>no internet"]
    A & B & C --> T["235 Python tests<br>29 page tests"]
    D --> U["Ask the app for<br>a real answer"]
```

To run them yourself, without a network:

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
node --test tests/replay.test.js tests/share.test.js tests/live.test.js tests/accuracy.test.js tests/together.test.js
```

## The code

<details>
<summary><b>What each file does</b></summary>

| File in `lapcompare/` | Job |
|---|---|
| `source.py` | Downloads data, within the service's limits |
| `store.py` | Keeps every answer, compressed, in one SQLite file |
| `demo.py` | Collects and serves the bundled race weekend |
| `align.py` | Places laps on the track outline and matches their clocks |
| `explain.py` | Splits the lap into corners and says who gained, and how |
| `conditions.py` | Finds deleted laps, tyres and weather |
| `compare.py` | Joins those into one comparison |
| `field.py` | Everyone's gap to pole by sector, ideal laps and cut-offs |
| `habits.py`, `many.py` | What a driver does differently over several laps |
| `race.py` | Gaps, positions, stops and passes for a whole race |
| `wear.py` | Estimates tyre wear with the fuel effect taken out |
| `season.py` | Teammates in qualifying across a season |
| `simulator.py` | Plays a finished race as a stream of messages |
| `faults.py` | Damages the stream on purpose |
| `intake.py` | Repairs a damaged stream |
| `live.py` | The state of a race as it runs |
| `pitstop.py` | Where a driver would rejoin after a stop |
| `accuracy.py` | Scores the pit stop predictions on past races |
| `server.py` | The web server and its API |
| `web/` | The page: one HTML file, one stylesheet, and a script for each view |

</details>

The app was built as 14 modules, one at a time. [`docs/ROADMAP.md`](docs/ROADMAP.md) lists them, with the rules and
limits behind each. The moving pictures on this page are drawn from real laps by
[`docs/make_graphics.py`](docs/make_graphics.py).

## Credits

Inspired by the F1 project in [data-science-projects](https://github.com/DylanTombs/data-science-projects) by Dylan
Tombs. The code here was written from scratch and is under the MIT licence (see [`LICENSE`](LICENSE)).

Data from [OpenF1](https://openf1.org) and MultiViewer. OpenF1's data, including the copy in `demo/demo.db`, is for
non-commercial use only ([CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)). Not affiliated with
Formula 1.
