"""Draws the animated pictures in the README, from the race weekend in demo/demo.db.

    .venv\\Scripts\\python docs/make_graphics.py

They are plain SVG files moved by CSS, so GitHub can show them. Each one stands still, in a
state that makes sense, for people who ask their computer for less motion.
"""
import sys
from math import cos, radians, sin
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lapcompare.demo import Demo                # noqa: E402
from lapcompare.server import answer            # noqa: E402

OUT = ROOT / "docs" / "images"
PAGE, BAND, INK, SOFT, LINE = "#191919", "#232a30", "#eef2f5", "#a6b3be", "#3b454e"
BLUE, ORANGE, GREY, RED, YELLOW, GREEN = "#338ced", "#e76624", "#75828d", "#e0383e", "#f2c230", "#2fb572"
FONT = "Bahnschrift,'DIN Alternate','Roboto Condensed','Segoe UI',sans-serif"
QUALIFYING, POLE, LAST = "11432", "6", "11"      # Abu Dhabi 2026: the fastest and the slowest qualifier

# a car seen from above, pointing right, about 100 long and 40 wide; `c` is its colour
CAR = """<g><path d="M-50-14h9v28h-9zM40-19h9v38h-9z" fill="{c}"/><path d="M-44-5h20l8-7h22l10 7 26 2v6l-26 2-10 7H-16l-8-7h-20z" fill="{c}"/>
<path d="M-34-20h20v9h-20zM-34 11h20v9h-20zM16-19h16v8H16zM16 11h16v8H16z" fill="#08090a"/><path d="M-32-11v22M24-11v22" stroke="{c}" stroke-width="2"/><ellipse cx="0" cy="0" rx="8" ry="5" fill="#08090a"/><circle cx="-1" cy="0" r="3.4" fill="#eef2f5"/></g>"""


def text(x, y, words, size=22, fill=INK, weight=400, anchor="start", more=""):
    return f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}" {more}>{words}</text>'


def save(name, width, height, label, css, body):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{label}" font-family="{FONT}">
<style>{css}
@media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; }} }}</style>
<rect width="{width}" height="{height}" fill="{PAGE}"/>
{body}
</svg>
""", "utf-8", newline="\n")
    print(name, f"{(OUT / name).stat().st_size / 1000:.0f} kB")


def path(points):
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points)


def frames(name, stops):
    """CSS keyframes from (share of the time, declarations)."""
    return f"@keyframes {name}{{" + "".join(f"{100 * t:.2f}%{{{d}}}" for t, d in stops) + "}"


def kerb(y, width, height=14):
    return "".join(f'<rect x="{x}" y="{y}" width="40" height="{height}" fill="{RED if (x // 40) % 2 == 0 else INK}"/>' for x in range(0, width, 40))


def track(lap, box):
    """The circuit as the app draws it, fitted into (x, y, width, height)."""
    turn = radians(lap["track"]["rotation"])
    p = np.array([[x * cos(turn) - y * sin(turn), -(x * sin(turn) + y * cos(turn))] for x, y, *_ in lap["track"]["points"]], float)
    low, size = p.min(0), np.ptp(p, axis=0)
    scale = min(box[2] / size[0], box[3] / size[1])
    p = (p - low) * scale + [box[0] + (box[2] - size[0] * scale) / 2, box[1] + (box[3] - size[1] * scale) / 2]
    along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    return p, along / along[-1]


def hero(lap):
    fast, total, go = 6, 21, 4.6            # times real speed; seconds for the whole loop; when the lights go out
    points, along = track(lap, (770, 60, 440, 330))
    share = np.array(lap["distance"]) / lap["distance"][-1]
    css, dots = "", ""
    for side, colour, number in (("b", ORANGE, 2), ("a", BLUE, 1)):
        clock, stops = np.array(lap[side]["clock"]), []
        for t in np.linspace(0, clock[-1], 120):
            where = np.interp(t, clock, share)
            x, y = (np.interp(where, along, points[:, k]) for k in (0, 1))
            stops.append(((go + t / fast) / total, f"transform:translate({x:.1f}px,{y:.1f}px)"))
        home = stops[0][1]
        css += frames(f"lap{number}", [(0, home), *stops, (1, stops[-1][1])]) + f".d{number}{{{home};animation:lap{number} {total}s linear infinite}}"
        dots += f'<g class="d{number}"><circle r="11" fill="{colour}" stroke="{PAGE}" stroke-width="3"/></g>'
    # speed against time, so that a cover moving steadily uncovers it in step with the car
    clock, speed = np.array(lap["a"]["clock"]), np.array(lap["a"]["speed"])
    left, width, base, tall = 70, 1140, 540, 90
    x, y = left + clock / clock[-1] * width, base - (speed - 60) / (speed.max() - 60) * tall
    trace = path(list(zip(x, y))[::3])
    done = (go + clock[-1] / fast) / total
    css += frames("uncover", [(0, "transform:translateX(0)"), (go / total, "transform:translateX(0)"), (done, f"transform:translateX({width}px)"), (1, f"transform:translateX({width}px)")])
    css += f".cover{{transform:translateX({width}px);animation:uncover {total}s linear infinite}}"
    lights = f'<rect x="64" y="52" width="350" height="78" rx="8" fill="#08090a"/>'
    for i in range(5):
        on = .8 + .6 * i
        css += frames(f"l{i}", [(0, "opacity:.12"), (on / total, "opacity:.12"), ((on + .05) / total, "opacity:1"), (go / total, "opacity:1"), ((go + .05) / total, "opacity:.12"), (1, "opacity:.12")])
        css += f".l{i}{{animation:l{i} {total}s linear infinite}}"
        lights += f'<circle class="l{i}" cx="{105 + i * 67}" cy="91" r="24" fill="{RED}"/>'
    css += frames("dash", [(0, "transform:translateX(-160px)"), (go / total, "transform:translateX(-160px)"), ((go + 2.4) / total, "transform:translateX(1440px)"), (1, "transform:translateX(1440px)")])
    css += f".dash{{transform:translateX(200px);animation:dash {total}s cubic-bezier(.5,0,.8,.6) infinite}}"
    start = points[0]
    body = f"""{lights}
{text(62, 226, "Lap Compare", 92, INK, 700)}
{text(66, 280, "Find out where an F1 lap was won.", 30)}
{text(66, 320, "Replay whole races. Predict pit stops.", 30)}
{text(66, 374, "Python, SQLite, JavaScript and SVG. No frameworks.", 22, SOFT)}
<path d="{path(points)}Z" fill="none" stroke="{GREY}" stroke-width="9" stroke-linejoin="round"/>
<circle cx="{start[0]:.1f}" cy="{start[1]:.1f}" r="5" fill="{INK}"/>
{dots}
<circle cx="76" cy="420" r="8" fill="{BLUE}"/>{text(94, 428, f"{lap['a']['name']}, pole: 1:{lap['a']['time'] - 60:.3f}", 22)}
<circle cx="336" cy="420" r="8" fill="{ORANGE}"/>{text(354, 428, f"{lap['b']['name']}, last: 1:{lap['b']['time'] - 60:.3f}", 22)}
{text(1210, 428, f"Real laps from Abu Dhabi 2026, {fast} times faster. Below: the pole lap&#8217;s speed", 20, SOFT, anchor="end")}
<path d="{trace}" fill="none" stroke="{BLUE}" stroke-width="3" stroke-linejoin="round"/>
<g class="cover"><rect x="{left - 2}" y="{base - tall - 6}" width="{width + 74}" height="{tall + 12}" fill="{PAGE}"/><path d="M{left} {base - tall - 4}v{tall + 8}" stroke="{INK}" stroke-width="2"/></g>
<rect y="560" width="1280" height="76" fill="{BAND}"/>{kerb(560, 1280, 10)}{kerb(626, 1280, 10)}
<path d="M0 598h1280" stroke="{LINE}" stroke-width="3" stroke-dasharray="30 24"/>
<g class="dash"><g transform="translate(0 598)"><path d="M-160-8h100M-190 4h130M-140 14h80" stroke="{SOFT}" stroke-width="3" opacity=".6"/>{CAR.format(c=RED)}</g></g>"""
    save("hero.svg", 1280, 636, "Lap Compare. Five red lights go out, and the real pole lap races the slowest qualifying lap round the Abu Dhabi track.", css, body)


def divider():
    css = frames("run", [(0, "transform:translateX(-140px)"), (.55, "transform:translateX(1420px)"), (1, "transform:translateX(1420px)")]) + ".r{transform:translateX(640px);animation:run 7s linear infinite}"
    save("kerb.svg", 1280, 56, "A racing car drives past red and white kerbs", css,
         f'<rect width="1280" height="56" fill="{BAND}"/>{kerb(0, 1280, 8)}{kerb(48, 1280, 8)}<g class="r"><g transform="translate(0 28) scale(.8)"><path d="M-150-6h90M-120 8h60" stroke="{SOFT}" stroke-width="3" opacity=".6"/>{CAR.format(c=BLUE)}</g></g>')


def pitstop():
    """The app's own prediction from lap 24 of the 2026 Abu Dhabi race."""
    cost, cars = 21.6, [("NOR", 6.2, "#f47600"), ("VER", 10.4, "#4781d7"), ("ANT", 12.3, "#00d7b6"), ("HAD", 14.7, "#4781d7"), ("RUS", 15.1, "#00d7b6"), ("HAM", 19.9, "#ed1131"), ("LEC", 34.7, "#ed1131")]
    at, total = (lambda s: 110 + s * 29), 10
    move = lambda s, y: f"transform:translate({at(s):.1f}px,{y}px)"
    road, lane = 170, 268
    css = frames("stop", [(0, move(0, road)), (.12, move(0, road)), (.2, move(1.6, lane)), (.32, move(8, lane)), (.46, move(12, lane)), (.58, move(19.5, lane)), (.66, move(cost, road)), (1, move(cost, road))])
    css += f".p{{{move(cost, road)};animation:stop {total}s ease-in-out infinite}}" + frames("say", [(0, "opacity:0"), (.66, "opacity:0"), (.7, "opacity:1"), (1, "opacity:1")]) + f".s{{animation:say {total}s linear infinite}}"
    body = text(40, 50, "What if the leader stopped for tyres now?", 30, INK, 700) + text(40, 84, "Abu Dhabi 2026, lap 24. Leader on the left; every other car sits at its gap in seconds.", 22, SOFT)
    body += f'<rect y="140" width="1280" height="60" fill="{BAND}"/><path d="M{at(0) + 30} 200C{at(1)} 240 {at(.6)} 268 {at(3)} 268H{at(19)}C{at(20.6)} 268 {at(20.4)} 240 {at(21.4)} 200" fill="none" stroke="{LINE}" stroke-width="34" stroke-linecap="round"/>'
    body += text(at(22.6), 275, "Pit lane", 20, SOFT) + "".join(f'<path d="M{at(s)} 326v8" stroke="{SOFT}"/>' + text(at(s), 356, f"{s} s", 20, SOFT, anchor="middle") for s in range(0, 40, 5))
    for i, (name, gap, colour) in enumerate(cars):
        high = name in ("HAD",)          # HAD and RUS are only 0.4 s apart
        body += f'<g transform="translate({at(gap):.1f} 170) scale(-.5 .5)">{CAR.format(c=colour)}</g>' + text(at(gap), 130 if not high else 222, name, 20, INK, 600, "middle")
    body += f'<g class="p"><g transform="scale(-.62 .62)">{CAR.format(c="#f47600")}</g>{text(0, 48, "PIA", 22, INK, 700, "middle")}</g>'
    body += f'<g class="s">{text(at(cost), 412, "A stop costs 21.6 s here, so PIA rejoins 7th", 26, INK, 700, "middle")}{text(at(cost), 446, "1.7 s behind HAM and 13.1 s ahead of LEC", 22, SOFT, anchor="middle")}</g>'
    save("pitstop.svg", 1280, 476, "PIA leaves the lead, drives down the pit lane, loses 21.6 seconds and rejoins seventh between HAM and LEC.", css, body)


def feed():
    """How a race message travels, and what happens to lost and repeated ones."""
    names = [("Simulator", "plays the race"), ("Faulty", "breaks the signal"), ("Intake", "repairs it"), ("RaceState", "works out the race"), ("Live page", "draws it")]
    wide, y, total = 210, 150, 8
    at = [40 + i * 247.5 for i in range(5)]
    middle = [x + wide / 2 for x in at]
    css, dots = "", ""
    def packet(n, colour, stops, begin):
        nonlocal css, dots
        css += frames(f"m{n}", stops) + f".m{n}{{opacity:0;animation:m{n} {total}s linear {begin}s infinite}}"
        dots += f'<circle class="m{n}" r="9" fill="{colour}"/>'
    spot = lambda x, yy, o=1: f"transform:translate({x:.0f}px,{yy}px);opacity:{o}"
    line = 252
    whole = [(0, spot(middle[0], line)), (.6, spot(middle[4], line)), (.62, spot(middle[4], line, 0)), (1, spot(middle[4], line, 0))]
    for n, begin in enumerate((-.4, -2, -3.6, -5.2, -6.8)):
        packet(n, BLUE, whole, begin)
    packet(8, YELLOW, [(0, spot(middle[1], line, 0)), (.15, spot(middle[1], line)), (.3, spot(middle[2], line)), (.36, spot(middle[2], 330, 0)), (1, spot(middle[2], 330, 0))], -1.2)
    packet(9, RED, [(0, spot(middle[0], line)), (.15, spot(middle[1], line)), (.24, spot(middle[1] + 20, 330, 0)), (1, spot(middle[1] + 20, 330, 0))], 0)
    packet(10, GREEN, [(0, spot(middle[2] + 60, 392, 0)), (.38, spot(middle[2] + 60, 392, 0)), (.4, spot(middle[2] + 60, 392)), (.52, spot(middle[2] + 60, line)), (.82, spot(middle[4], line)), (.84, spot(middle[4], line, 0)), (1, spot(middle[4], line, 0))], 0)
    body = text(40, 50, "One race, message by message", 30, INK, 700) + text(40, 84, "The page only ever sees what had really happened by that moment.", 22, SOFT)
    body += f'<path d="M{middle[0]} {line}H{middle[4]}" stroke="{LINE}" stroke-width="4"/><path d="M{middle[2] + 60} 392V{line}" stroke="{LINE}" stroke-width="4" stroke-dasharray="6 6"/>'
    for (name, job), x in zip(names, at):
        body += f'<rect x="{x}" y="{y - 26}" width="{wide}" height="92" rx="6" fill="{BAND}"/>' + text(x + wide / 2, y + 12, name, 25, INK, 700, "middle") + text(x + wide / 2, y + 44, job, 20, SOFT, anchor="middle")
        body += f'<path d="M{x + wide / 2} {y + 66}V{line}" stroke="{LINE}" stroke-width="2"/>'
    body += f'<rect x="{middle[2] - 45}" y="380" width="210" height="50" rx="6" fill="{BAND}"/>' + text(middle[2] + 60, 412, "Full record", 22, INK, 600, "middle") + dots
    for x, colour, words in ((40, BLUE, "Normal"), (170, RED, "Lost"), (270, YELLOW, "Repeated, ignored"), (490, GREEN, "Found again")):
        body += f'<circle cx="{x + 9}" cy="406" r="8" fill="{colour}"/>' + text(x + 26, 413, words, 20, SOFT) if x < 480 else f'<circle cx="{middle[2] + 190}" cy="406" r="8" fill="{colour}"/>' + text(middle[2] + 207, 413, words, 20, SOFT)
    save("feed.svg", 1280, 450, "Messages travel from the simulator to the live page. Lost ones are found again in the full record, and repeated ones are ignored.", css, body)


def clocks(lap):
    """Matching two telemetry clocks by sliding one speed trace over the other."""
    total, slip, height, base = 9, 1.1, 170, 320
    begin, end = 0, 32
    line = lambda side, by=0: path([(70 + (t + by - begin) / (end - begin) * 1140, base - (v - 60) / 270 * height) for t, v in zip(lap[side]["clock"], lap[side]["speed"]) if begin <= t <= end][::2])
    px = slip / (end - begin) * 1140
    css = frames("slide", [(0, f"transform:translateX({px:.1f}px)"), (.25, f"transform:translateX({px:.1f}px)"), (.4, f"transform:translateX({-px / 2:.1f}px)"), (.52, f"transform:translateX({px / 4:.1f}px)"), (.62, "transform:translateX(0)"), (1, "transform:translateX(0)")])
    css += f".o{{animation:slide {total}s ease-in-out infinite}}" + frames("before", [(0, "opacity:1"), (.55, "opacity:1"), (.62, "opacity:0"), (1, "opacity:0")]) + f".x{{opacity:0;animation:before {total}s linear infinite}}" + frames("after", [(0, "opacity:0"), (.62, "opacity:0"), (.68, "opacity:1"), (1, "opacity:1")]) + f".k{{animation:after {total}s linear infinite}}"
    body = text(40, 50, "Two cars, two clocks that disagree", 30, INK, 700) + f'<g class="x">{text(40, 86, "Before: one car seems to brake late at every single corner.", 22, SOFT)}</g><g class="k">{text(40, 86, "After: slide one trace until both overlap best. What is left is the real difference.", 22, SOFT)}</g>'
    body += f'<rect x="40" y="116" width="1200" height="226" fill="{BAND}"/><path d="{line("a")}" fill="none" stroke="{BLUE}" stroke-width="4" stroke-linejoin="round"/><g class="o"><path d="{line("b")}" fill="none" stroke="{ORANGE}" stroke-width="4" stroke-linejoin="round"/></g>'
    body += text(40, 376, f"Speed over the first {end} s of two real laps: {lap['a']['name']} in blue, {lap['b']['name']} in orange. The {slip} s error is added here to show the idea.", 20, SOFT)
    save("clocks.svg", 1280, 400, "An orange speed trace slides sideways until it lies on top of a blue one.", css, body)


def grid():
    """The tools, lined up like a starting grid."""
    tools = [("Python", "analysis and server"), ("NumPy", "track geometry, model fits"), ("SQLite", "keeps every answer"), ("Server-sent events", "the live race feed"),
             ("JavaScript", "six views, no framework"), ("SVG", "maps and charts"), ("Canvas", "the picture to share"), ("Docker", "runs anywhere"), ("pytest and node:test", "264 tests"), ("GitHub Actions", "Linux and Windows checks")]
    css = frames("on", [(0, "opacity:.25"), (.04, "opacity:1"), (.8, "opacity:1"), (.9, "opacity:.25"), (1, "opacity:.25")])
    body = f'<rect x="0" y="0" width="1280" height="390" fill="{BAND}"/>{kerb(0, 1280, 10)}{kerb(380, 1280, 10)}'
    for i, (name, job) in enumerate(tools):
        x, y = 26 + (i // 2) * 246 + (i % 2) * 30, 40 + (i % 2) * 168
        css += f".g{i}{{animation:on 12s linear {i * .35:.2f}s infinite}}"
        body += f'<path d="M{x} {y + 132}V{y}H{x + 206}V{y + 132}" fill="none" stroke="{INK}" stroke-width="3"/><g class="g{i}"><g transform="translate({x + 103} {y + 38}) scale(.8)">{CAR.format(c=(BLUE, ORANGE, RED, YELLOW, GREEN)[i // 2])}</g>'
        body += text(x + 103, y + 92, name, 22 if len(name) < 17 else 20, INK, 700, "middle") + text(x + 103, y + 119, job, 17, SOFT, anchor="middle") + "</g>"
    save("grid.svg", 1280, 390, "The tools used, lined up like cars on a starting grid: " + ", ".join(n for n, _ in tools), css, body)


if __name__ == "__main__":
    lap = answer(Demo(), "/api/compare", {"session": QUALIFYING, "a": POLE, "b": LAST})
    hero(lap)
    divider()
    pitstop()
    feed()
    clocks(lap)
    grid()
