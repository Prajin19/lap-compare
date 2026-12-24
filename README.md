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

No machine learning is used. Every result comes from a rule or a sum you can read below, so the app can always say why
it gave an answer. The code is copied from the project; `# ...` marks lines left out.

| Feature | The problem | The strategy |
|---|---|---|
| [Downloads](#1-downloading-within-the-limits) | Only 30 requests a minute are allowed | Remember the last 30, wait for a free place, keep every answer |
| [Two laps](#2-comparing-two-laps) | The two cars' clocks and distances disagree | Pin both to the official sector times, then slide the clocks until the speeds match |
| [Reasons](#3-saying-why-a-driver-gained) | A difference may only be measurement error | Compare four measurements, and drop any that are within the error |
| [Lap replay](#4-replaying-two-laps) | A gap in seconds and a gap in metres are different things | Look up both cars at the same moment |
| [Deleted laps](#5-finding-deleted-laps) | They are only announced in text messages | Match the lap time in the message, not its lap number |
| [Habits](#6-finding-real-habits) | One lap can be a fluke | Several laps each, and a 99% t-test |
| [Ideal laps](#7-qualifying-and-ideal-laps) | Some sectors should not count | Add up the best sectors that do |
| [Race story](#8-working-out-how-a-race-was-won) | Lap times do not add up to the official result | Shift them to fit, and read penalties from what is left over |
| [Tyre wear](#9-separating-tyre-wear-from-fuel) | Fuel hides the wear | Solve for every driver at once |
| [Live race](#10-replaying-a-race-as-if-it-were-live) | A finished race already knows its ending | Release each fact only when it was known |
| [Bad signal](#11-repairing-a-bad-signal) | Messages are lost, late or repeated | Ignore repeats, sort by time, compare with the full record |
| [Smooth cars](#12-moving-the-cars-smoothly) | Positions arrive about four times a second | Draw slightly in the past, between two known points |
| [Pit stops](#13-predicting-a-pit-stop) | What a stop costs depends on the track and the day | Measure it from the stops already made in this race |
| [Accuracy](#14-marking-the-predictions) | It is easy to cheat by accident | Ask before each stop, using only what was known then |
| [Teammates](#15-comparing-teammates) | Lap times fall as qualifying goes on | Compare the last part both drivers took part in |
| [Pictures](#16-saving-a-picture) | Long text must still fit | Lay it out again, smaller, until it does |

### 1. Downloading within the limits

**The problem.** OpenF1 allows 3 requests a second and 30 a minute. One comparison needs about a dozen requests.

**The strategy.** This is a *sliding window* limit. `source.py` keeps the times of its last 30 requests. If the oldest was
less than a minute ago, it waits until that one is 61 seconds old. Several downloads can be running at once, but a lock
makes them start one at a time.

```python
# source.py
with self._pace:  # requests may overlap, but start no faster than the rate limit
    if len(self._sent) == PER_MINUTE:
        time.sleep(max(0, self._sent[0] + 61 - time.monotonic()))
    time.sleep(self.pause)
    self._sent.append(time.monotonic())
```

Finished sessions never change, so each answer is downloaded once. It is compressed and saved under a hash of its web
address:

```python
# store.py
body = zlib.compress(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode(), 6)
with contextlib.suppress(sqlite3.Error), self._lock:
    self._db.execute("insert or replace into answers values (?, ?, ?, ?)", (self.key(url), url, saved or time.time(), body))
```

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

SQLite's write-ahead log lets several threads, or two copies of the app, use the file at the same time.

### 2. Comparing two laps

**The problem.** To say who was ahead at a corner, both cars must be measured at the same place. The raw data does not
allow that. Speed and position arrive only about four times a second, and each lap's published start time can be more
than a second out.

**The strategy** has three steps:

```mermaid
flowchart TD
    A["Speed readings"] --> B["Distance along the lap"]
    P["Car positions"] --> C["Place on the track"]
    B --> D["Corrected at each<br>official sector time"]
    C --> D
    D --> E["Clocks matched"]
    E --> F["Gap = B's time - A's time<br>at each point"]
    F --> H["Who gained in each corner, and why"]
```

**Step 1: turn speed into distance.** Speed multiplied by time gives distance, so adding up the speed readings says how far
the car has gone. Small errors build up, so the distance is stretched to be exactly right at each timing line, where
the official time is known:

```python
# align.py
def drive(t, speed_kmh, times):
    """Distance from adding up speed, including a row at each official time."""
    t = np.asarray(t, float)
    inside = t[(t > times[0]) & (t < times[-1])]
    tt = np.unique(np.concatenate([inside, times]))
    v = np.interp(tt, t, np.asarray(speed_kmh, float)) / 3.6
    return tt, np.concatenate([[0], np.cumsum((v[1:] + v[:-1]) / 2 * np.diff(tt))])


def progress(t, speed_kmh, times, marks):
    """Distance at each moment, corrected to be at `marks` at the official `times`."""
    tt, d = drive(t, speed_kmh, times)
    return tt, np.interp(d, np.interp(times, tt, d), marks)
```

**Step 2: match the clocks.** If one car's clock is wrong, that driver seems to brake late at *every* corner. So the two
speed traces are slid past each other until they overlap best, which means the smallest average squared difference. The
search goes up to 3 s either way in steps of 0.1 s, then in steps of 0.02 s around the best one.

<img src="docs/images/clocks.svg" width="100%" alt="An orange speed trace slides sideways until it lies on top of a blue one.">

```python
# align.py
rough = min(np.arange(-30, 31) * 0.1, key=lambda x: (mismatch(x), abs(x)))
return float(min(rough + np.arange(-5, 6) * 0.02, key=lambda x: (mismatch(x), abs(x))))
```

**Step 3: subtract.** Both laps are read at the same 1,001 or so points round the track. The gap at each point is the
difference between the two times there:

```python
# compare.py
gap = clocks[1] - clocks[0]
```

### 3. Saying why a driver gained

**The strategy.** The lap is cut into sections at the fastest point between corners, so each section holds the braking, the
corner and the way out. In each one, four things are measured for both cars: where braking began, the slowest speed,
where full throttle began, and the top speed.

A reason is only given when the difference is bigger than the possible error. That error is how far the two cars'
positions disagree, plus the distance a car covers between two readings:

```python
# explain.py
def _later(x, y, error_m):
    """Metres by which event x came after y, or 0 when that is within the error."""
    if x is None or y is None or x[0] - y[0] <= error_m + max(x[1], y[1]):
        return 0
    return x[0] - y[0]
```

```python
# explain.py
why = []
if later := _later(won["brake"], lost["brake"], error_m):
    why.append(f"braked {later:.0f} m later")
if won["slow_known"] and lost["slow_known"] and won["slow"] - lost["slow"] >= SLOW_KMH:
    why.append(f"was {won['slow'] - lost['slow']:.0f} km/h faster at the slowest point")
if later := _later(lost["power"], won["power"], error_m):
    why.append(f"was back to full throttle {later:.0f} m earlier")
if won["top"] - lost["top"] >= TOP_KMH:
    why.append(f"reached {won['top'] - lost['top']:.0f} km/h more at top speed")
```

If nothing passes, the app says "small differences, no single cause" instead of guessing. Gains under 0.02 s are "Nothing
in it."

### 4. Replaying two laps

**The strategy.** Step 2 gave each car a list of times and distances. The replay asks both lists where the car was at the same
moment, which gives the *metres* between them. The gap in *seconds* is a different question: how long ago did the car in
front pass the point where the other car is now?

```javascript
// replay-math.js
const at = (t) => {
  const a = Math.min(end, valueAt(clockA, distance, t + inA)), b = Math.min(end, valueAt(clockB, distance, t + inB));
  const back = Math.min(a, b);
  return { a, b, apart: a - b, gap: valueAt(distance, clockB, back) - inB - (valueAt(distance, clockA, back) - inA) };
};
```

`valueAt` finds the right place in the list with a binary search, so it is quick enough to run for every frame.

### 5. Finding deleted laps

**The problem.** A lap can be deleted for leaving the track. The only sign is a message from the stewards, and the lap
number in it is often one higher than in the lap data.

**The strategy.** The message also gives the lap time, to a thousandth of a second. That identifies the lap. Those matches
show how far out the lap numbers are in this session, and that offset is used for messages with no time.

```python
# conditions.py
same = [n for n, t in times.get(driver, []) if abs(t - seconds) < 0.0015]
# ...
offset = offsets.most_common(1)[0][0]
for driver, stated in untimed:
    found[driver, stated] = stated - offset
    gone.add((driver, stated - offset))
```

Laps that were given back are found the same way. The app also warns when two laps are not like for like, because of a
different tyre, tyres at least 3 laps older, rain, or a track at least 3 °C hotter.

### 6. Finding real habits

**The problem.** One lap can be a fluke. A habit is something a driver does lap after lap.

**The strategy.** Up to five quick laps are used for each driver, all within 1.5% of their best. Corners are grouped into slow,
medium and fast. Each lap becomes *one* number per group: how far it was from typical. Counting every corner separately
would be cheating, because one lap's position error affects all of its corners.

The two drivers are then compared with a **Student's t-test**. It asks whether the difference is large next to how much
each driver varies from lap to lap:

```python
# habits.py
free = len(a) + len(b) - 2
spread = np.sqrt((((a - a.mean())**2).sum() + ((b - b.mean())**2).sum()) / free * (1 / len(a) + 1 / len(b)))
diff, middle = a.mean() - b.mean(), (a.mean() + b.mean()) / 2
```

A habit is only reported if it passes three checks. It must be big enough to matter (8 m or 2 km/h), pass the test at
99%, and show on at least 80% of the laps:

```python
# habits.py
clear = abs(r["diff"]) >= max(SMALLEST[what], r["error"]) and r["laps"][0] >= SHOWN_ON * r["laps"][1]
```

### 7. Qualifying and ideal laps

**The strategy.** Each driver's best lap is compared with pole, sector by sector. The ideal lap adds up the driver's three best
sectors from the same part of qualifying. The hard part is choosing which sectors count:

- Deleted laps are left out.
- So are laps out of the pits.
- So is the last sector of a lap that ended in the pits.
- So is any lap quicker than the official best, because it cannot have counted.

```python
# field.py
for l, after in zip(laps, laps[1:] + [None]):
    quicker = l.get("lap_duration") and l["lap_duration"] < time - SAME_S
    if (l["driver_number"], l["lap_number"]) in deleted and l is not best or quicker or l.get("is_pit_out_lap"):
        continue
    to_pits = l is not best and (after is None or after.get("is_pit_out_lap"))
    for i, name in enumerate(SECTORS[:2] if to_pits else SECTORS):
        if l.get(name):
            found[i].append(l[name])
return min(time, round(sum(map(min, found)), 3)) if all(found) else None
```

The place an ideal lap would have earned is one more than the number of rivals whose real time was quicker. Rivals keep
their real laps, so it answers "what if only this driver had been perfect?"

### 8. Working out how a race was won

**Gaps.** Lap times are added up for each driver, then compared with the official finishing time. Everyone is out by about the
same amount, so everyone is shifted by it. A driver who is out by much more than the others had a **time
penalty** added after the flag. That is how penalties are found:

```python
# race.py
usual = median(over.values()) if over else 0.0
penalties = {}
for d in ends:
    own = over.get(d, usual)
    if abs(own - usual) > 1:
        if usual - own > 1:
            penalties[d] = round(usual - own)
        own = usual
    ends[d] = [t - own for t in ends[d]]
```

**Passes.** The data lists every change of place, including ones that happen because a car is in the pits. A pass only counts
from lap 2, and only if the other car did not stop on that lap or the one before:

```python
# race.py
mine, theirs = lap(by), lap(on)
if mine < 2 or {theirs, theirs - 1} & stops.get(on, {}).keys():
    continue
out.append({"lap": mine, "by": by, "on": on})
```

**The story.** To say how a driver won, the app finds the last lap on which the order changed, then looks for the cause: a pass
on track, an earlier stop, or the rival stopping. Pace is the middle difference over laps that both drove clear of stops
and safety cars.

### 9. Separating tyre wear from fuel

**The problem.** Tyres get slower with age, while a car gets faster as it burns fuel. Within one stint both change by one lap
at a time, so they cannot be told apart.

**The strategy.** Drivers stop on different laps. At any moment, cars with the same fuel are on tyres of different ages. So
the whole field is solved together, as one set of equations:

```
lap time = driver + tyre + wear x tyre age - fuel x lap number
```

Each lap is one row, and **least squares** finds the values that fit best. Laps that fit badly, often because of traffic,
are given less weight, and the sum is done again. This happens ten times, and is known as *Huber weighting*:

```python
# wear.py
weight = np.ones(len(y))
for _ in range(10):
    wx = x * weight[:, None]
    answer = np.linalg.solve(wx.T @ x, wx.T @ y)
    off = np.abs(y - x @ answer)
    limit = 2.2 * np.median(off) + 1e-9
    weight = np.minimum(1, limit / np.maximum(off, 1e-9))
```

With the fuel effect known, it is taken out of each stint. The wear is then the **middle slope between every pair of
laps**, so one or two odd laps cannot tilt the line:

```python
# wear.py
i, j = np.triu_indices(len(age), 1)
apart = age[j] - age[i]
slope = np.median((time[j] - time[i])[apart > 0] / apart[apart > 0])
level = np.median(time - slope * age)
```

**How sure is it?** The fuel sum is repeated 30 times with drivers redrawn at random (a *bootstrap*). If the answers disagree
by more than 0.015 s a lap, the app gives no estimate. Races with wet tyres get none either.

### 10. Replaying a race as if it were live

**The problem.** The data for a finished race already contains the ending. A fair replay must not let any of it slip out early.

**The strategy.** `simulator.py` turns each table back into messages, and works out when each fact could first have been known. A
lap begins with every time hidden. Each sector time appears when the car crosses that line, and the lap time only at the
end:

```python
# simulator.py
hidden = {k: None for k in row if k.startswith(("duration_", "segments_")) or k in ("lap_duration", "i1_speed", "i2_speed", "st_speed")}
known = row | hidden
yield start, known
passed = start
for n in (1, 2):
    if not row[f"duration_sector_{n}"]:
        break       # when this line was crossed is unknown, so later ones wait for the end
    passed += row[f"duration_sector_{n}"]
    known = known | {k: row[k] for k in (f"duration_sector_{n}", f"segments_sector_{n}", f"i{n}_speed") if k in row}
    yield passed if end is None else min(passed, end), known
if end is not None:
    yield end, row
```

The final result is never sent. `RaceState` in `live.py` builds the running order from these messages alone, so it is
written to work with a real live stream too. That has not been tried.

**Cars that stop.** Retirements are not announced; the car just goes silent. A car counts as out after 60 s with no timing, if
it has also been on its lap for more than 1.3 times the fastest lap:

```python
# live.py
if c["position"] == 1 or (c["_heard"] and self.now - c["_heard"] <= SILENT_S):
    c["_out"] = False
elif self.started and not self.red and not self.finished and self.fastest and c["_began"]:
    c["_out"] = c.get("_out") or self.now - c["_began"] > 1.3 * self.fastest["time"]
```

### 11. Repairing a bad signal

<img src="docs/images/feed.svg" width="100%" alt="Messages travel from the simulator to the live page. Lost ones are found again in the full record, and repeated ones are ignored.">

`faults.py` damages the stream on purpose. On a bad signal, 5% of messages are lost, 10% are repeated and 30% arrive up to 8
seconds late. The line also goes dead for 10 to 25 seconds at a time.

**The strategy** in `intake.py` has a different answer to each fault:

| Fault | How it is noticed | What is done |
|---|---|---|
| Repeated | Its content has been seen before | Ignored |
| Late | It is older than the newest message | Applied by when it happened, not when it arrived |
| Lost | It is in the full record but was never received | Fetched, by comparing every 30 s |
| Dead line | Nothing for 8 s, though cars report four times a second | Everything missed is fetched when it comes back |

```python
# intake.py
content = _content(m.topic, m.data)
if content in self._seen:
    self.counts["repeated"] += 1
    return False
self._seen.add(content)
if m.at < self._newest:
    self.counts["late"] += 1
self._newest = max(self._newest, m.at)
self.state.apply(m)
return True
# ...
for m in self.record(self._checked, until):
    content = _content(m.topic, m.data)
    if content not in self._seen:
        self._seen.add(content)
        self.counts["recovered"] += m.topic != "v1/intervals"      # gaps refresh by themselves
        self.state.apply(m)
```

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

### 12. Moving the cars smoothly

**The problem.** Where the cars are comes from position data, not video. Each car reports about four times a second. Drawn as
they arrive, the cars would jump.

**The strategy.** The page draws the race slightly in the past. There is then nearly always a known position on each side of
the moment being drawn, and the car is placed in proportion between the two (*linear interpolation*):

```javascript
// live.js
const delayFor = (speed) => .6 + .35 * speed;
// ...
function carAt(path, t) {
  if (!path.length) return null;
  let i = 0;
  while (i + 3 < path.length && path[i + 3] <= t) i += 3;
  if (i + 3 >= path.length || t <= path[i] || path[i + 3] - path[i] > 5) return [path[i + 1], path[i + 2]];
  const f = (t - path[i]) / (path[i + 3] - path[i]);
  return [path[i + 1] + (path[i + 4] - path[i + 1]) * f, path[i + 2] + (path[i + 5] - path[i + 2]) * f];
}
```

If two readings are more than 5 s apart, the car waits instead of gliding across the map. The server sends updates as
*server-sent events*. If the page loses its connection, it has 20 seconds to rejoin the same race.

### 13. Predicting a pit stop

<img src="docs/images/pitstop.svg" width="100%" alt="Piastri leaves the lead, drives down the pit lane, loses 21.6 seconds and rejoins seventh between Hamilton and Leclerc.">

**The question.** If this driver stopped for tyres now, and nobody else did, where would they rejoin?

**The problem.** A stop costs a different amount at every track, because pit lanes differ in length and speed limit. The time
stationary is only a small part of it. A fixed guess, such as 22 s, ignores all that.

**The strategy: learn the cost from this race.** Other drivers' stops show what a stop costs today.

**Step 1: measure each stop that has been made.** Take the car's gap to the leader just before the pit lane, and again 20 s
after it comes out, when the gap has settled. The change is what the car lost. The leader may have sped up or slowed
down meanwhile, so the middle change of the cars that did *not* stop is taken away:

```python
# pitstop.py
begin, end = left - lane - ENTRY_S, left + SETTLE_S
change = lambda n: None if None in (a := self.gap_at(n, begin), b := self.gap_at(n, end)) else b - a
own = change(car)
others = [c for n in self._gaps if n != car and not any(begin - SETTLE_S < t < end + OTHERS_S for t in self._stops.get(n, ())) and (c := change(n)) is not None]
return own - median(others) if own is not None and len(others) >= 3 else None
```

A stop is not used if fewer than three other cars can be compared. Stops under a safety car or red flag are not used
either: everyone is slow then, so a stop costs far less than usual.

**Step 2: choose the cost to use.**

```python
# pitstop.py
known = [c for c in self._costs.values() if c is not None]
if self.before and len(known) < self.enough:
    return self.before
return {"seconds": median(known) if len(known) >= self.enough else min(known), "stops": len(known), "source": "race"} if known else None
```

| Stops measured so far | Cost used | Why |
|---|---|---|
| Three or more | The middle one (*median*) | One slow wheel change cannot spoil it |
| Fewer than three | Last year's race at the same track | One or two stops are not enough to trust |
| Fewer than three, and no race last year | The quickest so far | Stops often go wrong, but hardly ever too well |

**Step 3: find the place.** Add the cost to the driver's gap to the leader, and count the cars that would be in front:

```python
# pitstop.py
back = total[c["number"]] + cost
rest = [(total[o["number"]], o["name"]) for o in order if o is not c and o["number"] in total]
ahead = max((r for r in rest if r[0] <= back), default=None)
behind = min((r for r in rest if r[0] > back), default=None)
place = 1 + sum(r[0] <= back for r in rest)
```

**A worked example.** This is the picture above: Abu Dhabi 2026, lap 24. Piastri leads, and a stop costs 21.6 s.

| | Gap to the leader | After Piastri stops |
|---|---|---|
| Norris, Verstappen, Antonelli, Hadjar, Russell | 6.2 to 15.1 s | Ahead of him |
| Hamilton | 19.9 s | Ahead, by 21.6 - 19.9 = **1.7 s** |
| **Piastri** | 0 + 21.6 = **21.6 s** | **7th** |
| Leclerc | 34.7 s | Behind, by 34.7 - 21.6 = **13.1 s** |

```mermaid
flowchart LR
    A["Stops already made<br>in this race"] --> B{"Three or more?"}
    B -- Yes --> C["Middle value of what<br>those stops cost"]
    B -- No --> D["Last year's cost here,<br>or the quickest stop so far"]
    C --> E["Add it to the driver's<br>gap to the leader"]
    D --> E
    E --> F["Place and cars<br>on either side"]
```

**What it leaves out.** It does not say *when* to stop or which tyre to choose. It does not predict other teams' stops, or how
much quicker new tyres would be. It gives no answer during a safety car.

### 14. Marking the predictions

**The problem.** A prediction is easy to make look good, by using something that was only known afterwards.

**The strategy.** `accuracy.py` replays every race of 2025 and 2026 through the same code as the Live page. Five seconds before
each stop it asks for a prediction. Twenty seconds after the car comes out, it looks at the real place:

```python
# accuracy.py
for m in rows:
    reach(m.at)
    state.apply(m)
```

`reach` asks any question that is due *before* the next message is applied, so nothing from the future can help.

The score only means something next to simpler guesses, so those are marked on the same stops:

| Prediction | Within one place | Exact |
|---|---|---|
| **This predictor** | **84%** | **56%** |
| Every stop costs 22 s | 81% | 49% |
| Loses the usual number of places | 51% | 22% |
| Stays in the same place | 24% | 11% |

- That is **1,051 stops in 45 races**. The races looked at while building the predictor are not counted.
- Other races would probably score between 79% and 89%. That range comes from drawing whole races again at random,
  2,000 times.
- It does best when nobody else is stopping: 94% within one place.
- It does worst when three or more others stop together (45%) and in races with rain (67%).
- **597 stops** behind a safety car or red flag are not scored. That is about a third of them all.

### 15. Comparing teammates

**The problem.** The track gets quicker during qualifying. A time from Q3 cannot fairly be compared with one from Q1.

**The strategy.** For each weekend, use the last part in which *both* teammates set a time:

```python
# season.py
shared = [j for j, (x, y) in enumerate(zip(a["times"], b["times"])) if x and y]
# ...
x, y = a["times"][shared[-1]], b["times"][shared[-1]]
ahead = x < y if x != y else a["position"] < b["position"]
```

The season's gap is the middle one of all the weekends, so one crash or wet session does not decide it. Weekends where a
driver set no time or was disqualified are left out and listed.

### 16. Saving a picture

**The strategy.** The picture is drawn on a canvas in the browser, so nothing is uploaded. Driver names and warnings vary in
length. The text is laid out at full size, and if it does not fit, again 5% smaller, until it does. A warning is never
cut off.

Corner numbers must not cover the track. Each one tries up to 16 spots round its corner, starting on the outside, and
takes the first one clear of the track and of the other numbers:

```javascript
// share.js
for (const far of [30, 38]) for (const turn of [0, 1, -1, 2, -2, 3, -3, 4]) {
  const angle = outward + turn * Math.PI / 4, spot = [x + Math.cos(angle) * far, y + Math.sin(angle) * far];
  const near = (others, room) => others.some(([p, q]) => Math.hypot(p - spot[0], q - spot[1]) < room);
  if (!near(line, 21) && !near(taken, 26)) return spot;
}
return null;
```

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
