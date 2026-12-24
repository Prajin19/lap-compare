# Modules

Built one at a time. Each is its own file in `lapcompare/`, with its own tests, and
is checked on real sessions before the next one starts.

| # | Module | File | What it adds | Status |
|---|---|---|---|---|
| 1 | Trustworthy laps | `conditions.py` | Skips deleted laps; shows tyres and weather | Built |
| 2 | Race view | `race.py` | Pace by lap, stints, stops, positions, overtakes | Built |
| 3 | Tyre wear | `wear.py` | Time lost per lap on each tyre, as an estimate | Built |
| 4 | Lap replay | `web/replay.js` | Two dots racing round the map with the charts | Built |
| 5 | Qualifying field | `field.py` | Everyone's gap to pole by sector, and ideal laps | Built |
| 6 | Driver habits | `habits.py` | Averages several laps; groups flat-out bends | Built |
| 7 | Teammates | `season.py` | Qualifying gaps across a season | Built |
| 8 | Share image | `web/share.js` | Saves the map and headline as a picture | Built |
| 9 | Race simulator | `simulator.py` | Plays a finished race as if it were live | Built |
| 10 | Live race page | `live.py`, `web/live.js` | Moving cars, gaps, tyres and stops as they happen | Built |
| 11 | Coping with bad data | `faults.py`, `intake.py` | Late, repeated or missing messages; reconnecting | Built |
| 12 | Pit stop predictor | `pitstop.py` | Where a driver would rejoin after stopping now | Built |
| 13 | Accuracy report | `accuracy.py`, `web/accuracy.js` | Predictions scored on past races | Built |
| 14 | Shipping | `store.py`, `demo.py`, `Dockerfile` | Database, Docker, automated tests, demo | Built, not online yet |

## Module 1 rules
- A deleted lap is found by its lap time. The lap number in the stewards' message is
  one higher than the data's in qualifying, so it is only used when no time is given,
  after working out that session's offset.
- A reinstated lap counts again.
- "Fastest" skips deleted laps. A deleted lap can still be picked by hand, and is labelled.
- Two laps are "not like for like" when the tyre type differs, tyre age differs by
  3 laps or more, track temperature by 3 °C or more, or only one was in the rain.
- If any of this data is missing, the comparison still works.

## Module 2 rules
- Race time at each line is the sum of official lap times, shifted to agree with the
  official finishing time. A car more than 1 s away from the usual shift had a time
  penalty: it is reported, and left out of the on-track gaps.
- Positions come from the order over the line, so they always agree with the gaps.
- A pass counts from lap 2, and not while the other car is on its in or out lap.
- "Having stopped earlier" needs the lead to change as the other car stops, within
  6 laps of the first car's stop.
- Typical pace is the median difference over laps both drivers ran clear: no lap 1,
  stops, or cautions (plus the lap after one). It needs at least 5 such laps.

## Module 3 rules
- The fuel effect is fitted from the whole field: lap time = driver + tyre + wear x age
  - fuel x lap. In four dry races it came out at about 0.054 s a lap. It includes the
  track improving, which cannot be told apart from fuel.
- No estimate for a race with wet tyres, or when redrawing the field moves the fuel
  effect by more than 0.015 s a lap.
- A stint needs 8 clear laps for a rate, and a field average needs 3 drivers.
- Two drivers are compared only on the same tyre, and only when the difference is
  bigger than the combined error. Traffic can still look like wear.

## Module 4 rules
- Both cars set off at the same moment. For a section, both enter it together, so only
  time gained inside it shows.
- The gap is how long ago the car in front passed the point the other has reached.
- The first car to finish waits at the line. A section loops; a whole lap stops.
- Dots sit either side of the track line so both can be seen. They do not show racing
  lines. The close-up shows the true distance between the cars along the track.
- Between timing lines the positions are estimates, like the gap chart.

## Module 5 rules
- Best times are the official ones for each part. The lap with that time gives the
  sectors, and each part's start time says which laps belong to it.
- Gap to pole uses the last part a driver set a time in, so gaps for drivers knocked
  out early include the track getting faster.
- An ideal lap uses one part only. Left out: deleted laps, laps quicker than the
  official best (they cannot have counted), laps out of the pits, and final sectors
  that ended in the pits. Sectors from abandoned laps do count.
- Ideal laps are ranked only against rivals' real laps from the same part. One that
  beats the cut is shown as going through, with no place guessed.
- 15 cars go through from the first part, or 16 when more than 20 take part; then 10.

## Module 6 rules
- Uses each driver's quickest laps that stand, up to 5, all within 1.5% of their best.
  Fewer than 3 and it says so instead of guessing.
- Every lap is lined up on one shared track. A lap more than 40 m out is left out.
- Corners are slow (under 130 km/h), medium-speed, or fast (210 km/h or more).
- Each lap becomes one number per kind of corner, because one lap's position error
  affects all its corners.
- A habit must pass a 99% t-test, be at least 8 m or 2 km/h, and show on 80% of laps.
  Splitting drivers' own laps in two gave about 1 false habit in 100 checks.
- A corner is flat out when nobody lifts within 60 m of it. It joins the section it is
  in, on the Laps tab too.
- A tap on the brake that takes off less than 5 km/h is not a braking point.

## Module 7 rules
- Main qualifying sessions only, from the official results.
- Drivers are matched by name, since car numbers can change. Each pair of teammates is
  counted separately, so a driver who changes team appears in more than one.
- The gap is from the last part both set a time in. This can disagree with finishing
  places when a driver reaches a later part and sets no time; those weekends are named.
- Left out and listed: no time set, disqualified, or not classified.
- The typical gap is the median. A pair needs half the season to be called the closest or
  the furthest apart.

## Module 8 rules
- The picture is 1600 by 900, in the page's current light or dark colours, and always
  shows the whole lap. It is made in the browser; nothing is uploaded.
- It carries its own warnings: not like for like, deleted laps, and that the colours are
  an estimate. Text gets smaller to fit. Nothing is cut off.
- A corner number with no clear space beside the track is left out.
- Track temperatures more than 10 °C from the readings around them are ignored, because
  the sensor sometimes drops out and reports 0 °C.

## Module 9 rules
- Messages have the shape of OpenF1's live stream, so the real one can replace it later.
- Nothing is sent before it could have been known. A lap starts empty and is filled in
  as each sector ends; a new set of tyres is seen when the car leaves the pits.
- Final results are never sent.
- Starting part way through first sends everything that had already happened, except old
  car positions.
- Car positions load five minutes of the race at a time, about 4 MB each, and are kept.
- The free data service allows 3 requests a second and 30 a minute. Two copies of the
  app share that allowance but do not know about each other.

## Module 10 rules
- The race state (`RaceState`) is worked out only from messages received so far. The page
  shows it and adds nothing, so a real feed can use the same page.
- One open page is one replay. Closing the page or changing tab ends it.
- The page gets an update five times a second. Cars are drawn slightly behind the newest
  data so they move smoothly.
- If data arrives late, the race waits for it and then goes on at the same speed.
- Retirements are not announced in the data. A car has stopped when it sends no gap or
  sector time for 60 s and its lap has taken 1.3 times the fastest lap. The leader is left
  out of this, because the leader's gap never changes.
- The order is the order on track. Penalties decided after the race are not applied.

## Module 11 rules
- `Faulty` stands between the simulator and the player and damages messages. The same seed
  always gives the same damage. "Patchy": 3% repeated, 10% up to 3 s late, 1% lost. "Bad":
  10% repeated, 30% up to 8 s late, 5% lost, and no signal for 10 to 25 s every 1 to 2.5 minutes.
- Repeats are recognised by their content, not by their `_id`.
- `RaceState` goes by when things happened, never by when they arrived.
- Missing messages are found by comparing with the record (the ordinary tables) every 30 s
  and after each outage. In the simulator the record is the data already loaded and has no
  faults. With a real feed it would be OpenF1's ordinary service, which has request limits.
- Lost car positions are not fetched again: newer ones replace them at once.
- No signal means 8 s without a message (120 s if the race has no car positions). Waiting
  for the app to load the next part is shown differently.
- A page that loses its connection has 20 s to come back to the same race. If the app was
  restarted, the page starts again from the lap it had reached.

## Module 12 rules
- The cost of a stop is the time a car lost, from just before the pit lane until 20 s after
  it, to the cars that did not stop. Stops made behind a safety car or red flag are left out.
- A stop is announced when the car leaves the pits, so the cost is worked out 50 s after
  that, when it is known who else was in the pit lane.
- From three stops on, the median of this race is used. Before that, last year's race at the
  same track; if there is none, the quickest stop so far, because stops go wrong upwards.
- Every prediction supposes that only that driver stops.
- Nothing is predicted before lap 2, behind a safety car or during a red flag.
- Checked on six races, using only what was known 5 s before each stop, against the place
  20 s after it. Dry races (Silverstone 2023, Budapest 2025, Abu Dhabi 2025 and 2026): 61 of
  99 exact, 93 within one place. Silverstone 2024 and 2025, with rain and many cars stopping
  together: 26 of 76 exact, 48 within one place. All six, when nobody else stopped at the
  same time: 48 of 57 exact, 56 within one place.

## Module 13 rules
- A prediction uses only what the live page knew 5 s before the car reached the pit lane. It
  is compared with the car's place 20 s after leaving it.
- Every race of a season is scored. Races used while building the predictor (`TUNED`) are
  shown but not counted, and stops that cannot be judged are counted and shown.
- The simple guesses also use only what was known at the time.
- The range comes from drawing whole races again at random, because stops in one race are alike.
- Result for 2025 and 2026 (1,051 stops in 45 races): 84% within one place and 56% exact. The
  best simple guess, 22 s for every stop, gets 81% and 49%. Two more races were used for tuning.
- Stops behind a safety car or red flag are not scored: 597 stops, about a third of all of them.
- It is weakest when 3 or more others stop at the same time (45% within one place) and in races
  with rain (67%).

## Module 14 rules
- The database holds one compressed answer per web address. Older loose files are taken over
  when needed, and left in place.
- The demo reads a read-only database and cannot download. At most 4 people can watch a race
  at once, at up to 20 times real speed, and they share one loaded copy of it. With 12 people at
  100 times, 512 MB of memory was full and other pages took 24 s.
- The app listens only to this computer unless `--host` says otherwise.
- The image runs without administrator rights.
