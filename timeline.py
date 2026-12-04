"""One clock for the film: which date it is at every frame, and where every
planet is and how big.

Shared by build_scene.py (inside Blender), cards.py and audio.py. Plain
Python, no bpy.
"""
import bisect
import math
from datetime import datetime

import system as S

FPS = 24
SECONDS = 89
FRAMES = SECONDS * FPS


def ts(day):
    return datetime.fromisoformat(day).timestamp()


# The calendar: (second, date). Seven quiet years go by in eight seconds,
# long enough to hear how quiet; the splits get room.
NOW = ts(datetime.fromtimestamp(S.TIMES[-1]).date().isoformat()) + 86400
KEYS = [
    (0, ts("2014-07-30")), (3, ts("2014-07-30")),      # the first commit
    (9, ts("2015-12-31")),                              # MainWindow and its dialogs
    (11, ts("2016-11-15")),
    (14, ts("2016-11-28")),                             # the first split
    (16, ts("2018-03-20")),
    (18, ts("2018-04-01")),                             # datahelpers shatters
    (19.5, ts("2018-09-20")),
    (21.5, ts("2018-10-01")),                           # QtPass pulled off
    (30, ts("2026-03-01")),                             # seven years
    (37, ts("2026-05-31")),                             # spring: growth
    (40, ts("2026-06-20")),
    (43, ts("2026-09-14")),
    (51, ts("2026-09-19")),                             # eight in two days
    (54, ts("2026-09-27")),
    (60, NOW),
    (SECONDS, NOW),
]


def _raw(sec):
    for (s0, d0), (s1, d1) in zip(KEYS, KEYS[1:]):
        if sec <= s1:
            u = min(max((sec - s0) / (s1 - s0), 0.0), 1.0)
            return d0 + (d1 - d0) * u
    return KEYS[-1][1]


def _smooth():
    half = int(0.6 * FPS)
    raw = [_raw((f - 1) / FPS) for f in range(1 - half, FRAMES + 2 + half)]
    out = [raw[half]]
    for f in range(1, FRAMES + 2):
        w = raw[f - 1:f + 2 * half]
        out.append(sum(w) / len(w))
    for f in range(2, len(out)):
        out[f] = max(out[f], out[f - 1])
    return out


DATE = _smooth()  # unix time at every frame (1-based)


def t_of(frame):
    return (frame - 1) / FPS


def date_at(frame):
    return DATE[min(max(int(frame), 1), FRAMES + 1)]


def frame_of_date(t):
    """First frame at which the calendar has reached t (the last one at most)."""
    return max(1, bisect.bisect_left(DATE, min(t, DATE[-1]), 1))


# ---------------------------------------------------------------- bodies

BIRTH = {k: frame_of_date(S.TIMES[i]) for k, i in S.BORN.items()}
DEATH = {k: frame_of_date(S.TIMES[i]) for k, i in S.DIED.items()}
DRIFT = 2.5 * FPS   # frames a split-off moon takes to reach its own orbit
FALL = 2.0 * FPS    # frames a dead class takes to fall into the sun
SPEED = 0.45        # rad/s at the innermost orbit


def _sizes():
    """Planet radius per body per frame, easing towards the lines it has."""
    out = {k: [0.0] * (FRAMES + 2) for k in S.ORDER}
    last = {k: 0.0 for k in S.ORDER}
    for f in range(1, FRAMES + 2):
        b = S.SIZES[S.sample_at(date_at(f))]
        for k in S.ORDER:
            n = b.get(k, 0)
            if not n and k in DEATH and f >= DEATH[k]:
                n = S.SIZES[S.DIED[k] - 1][k]  # keep its size while it falls
            target = S.radius(n) if n else 0.0
            last[k] += (target - last[k]) * 0.12
            out[k][f] = last[k]
    return out


SIZE = _sizes()


def lines_at(k, frame):
    return S.SIZES[S.sample_at(date_at(frame))].get(k, 0)


def _ease(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def _orbit_xyz(k, r, film_s):
    a = S.PHASE[k] + film_s * SPEED * (S.ORBIT[S.ORDER[0]] / S.ORBIT[k]) ** 1.5
    tilt = S.TILT[k]
    return (r * math.cos(a), r * math.sin(a), r * math.sin(a - S.PHASE[k]) * tilt)


def place(k, frame, depth=0):
    """(x, y, z) of body k at a frame: on its orbit, still drifting off its
    donor if it was just split off, or falling into the sun if it died."""
    film_s = t_of(frame)
    r = S.ORBIT[k]
    if k in DEATH and frame >= DEATH[k]:
        r *= 1 - _ease((frame - DEATH[k]) / FALL)
    p = _orbit_xyz(k, r, film_s)
    d = S.DONOR.get(k)
    if d and depth < 3 and frame < BIRTH[k] + DRIFT:
        u = _ease((frame - BIRTH[k]) / DRIFT)
        q = place(d, frame, depth + 1)
        gap = SIZE[d][frame] * 0.8  # it buds out of its donor's surface
        a = S.PHASE[k]
        moon = (q[0] + gap * math.cos(a), q[1] + gap * math.sin(a), q[2] + 0.2)
        p = tuple(moon[i] + (p[i] - moon[i]) * u for i in range(3))
    return p


def alive(k, frame):
    """0..1: how present the body is (fades in at birth, out in the sun)."""
    if frame < BIRTH[k]:
        return 0.0
    if k in DEATH and frame >= DEATH[k] + FALL:
        return 0.0
    return 1.0


def touched(k, frame):
    """0..1: a glow when the body's lines just changed (a commit landed)."""
    i = S.sample_at(date_at(frame))
    j = S.sample_at(date_at(max(frame - 6, 1)))
    if i == j:
        return 0.0
    a, b = S.SIZES[j].get(k, 0), S.SIZES[i].get(k, 0)
    return min(abs(b - a) / 40.0, 1.0) if a and b else 0.0


def releases():
    """(frame, name) for every tag, at the frame the calendar reaches it."""
    return [(frame_of_date(t), name) for name, t in S.TAGS if t <= NOW + 86400]


# ---------------------------------------------------------------- quiet
# The seven quiet years, from the data: how few commits land around each
# frame, between 2019 and the day 2026 wakes up. The sun dims by it and the
# crickets sing by it.

def _quiet():
    idx = [S.sample_at(date_at(f)) for f in range(FRAMES + 2)]
    half = int(0.75 * FPS)
    dens = [idx[min(f + half, FRAMES)] - idx[max(f - half, 1)] for f in range(FRAMES + 2)]
    f0 = frame_of_date(ts("2019-01-01"))
    wake = next(f for f in range(frame_of_date(ts("2025-01-01")), FRAMES) if dens[f] >= 30)
    raw = [1 - min(dens[f] / 120.0, 1.0) if f0 <= f < wake else 0.0 for f in range(FRAMES + 2)]
    w = int(0.5 * FPS)
    q = [sum(raw[max(f - w, 0):f + w + 1]) / (2 * w + 1) if f < wake else 0.0
         for f in range(FRAMES + 2)]
    return q, wake


QUIET, WAKE = _quiet()   # 0..1 per frame, and the frame 2026 hits
YEARS = [(frame_of_date(ts(f"{y}-01-01")), y) for y in range(2019, 2026)]


# ---------------------------------------------------------------- the sun
# A dead class falls into the sun, and the sun eats it: a flare, a gulp,
# and it is that many lines bigger.
MEALS = sorted((int(f + FALL), S.SIZES[S.DIED[k] - 1][k], k) for k, f in DEATH.items())
SUN_GROWTH = 0.0055   # volume per line swallowed


def sun(frame):
    """(radius, flare 0..1, light 0..1) of the sun at a frame."""
    eaten, flare, bulge = 0.0, 0.0, 0.0
    for f, n, _ in MEALS:
        age = (frame - f) / FPS
        if age < 0:
            continue
        eaten += n * _ease(age / 0.6)
        flare = max(flare, math.exp(-age * 2.5))
        bulge += 0.1 * math.exp(-age * 3.5) * math.cos(age * 16)
    wake = (frame - WAKE) / FPS
    if wake >= 0:
        flare = max(flare, math.exp(-wake * 1.5))
    r = (1 + SUN_GROWTH * eaten) ** (1 / 3) * (1 + bulge)
    return r, flare, 1 - 0.65 * QUIET[min(max(int(frame), 0), FRAMES + 1)]


# ---------------------------------------------------------------- the belt
# The tests are not classes of the app, so no planets: a belt of rocks
# round the whole system, one for every ROCK_LINES lines under tests/.
ROCK_LINES = 50
BELT = S.ORBIT[S.ORDER[-1]] + 2.6   # radius, outside the youngest orbit


def _rocks():
    out, last = [0.0], 0.0
    for f in range(1, FRAMES + 2):
        last += (S.TESTS[S.sample_at(date_at(f))] / ROCK_LINES - last) * 0.12
        out.append(last)
    return out


ROCKS = _rocks()   # how many rocks there are at every frame (eased)


def rock_born(i):
    """Sample at which the tests first reach rock i's lines."""
    return next(j for j, n in enumerate(S.TESTS) if n >= (i + 1) * ROCK_LINES)


# ---------------------------------------------------------------- the log
def log():
    """(frame, head, message) for the corner of the screen: what the commit
    behind every split and every death said, and the quiet years going by."""
    rows = []
    for i in sorted(set(S.BORN[k] for k in S.DONOR) | set(S.DIED.values())):
        f, msg = frame_of_date(S.TIMES[i]), "“" + S.subject(i) + "”"
        donors = {}
        for k in S.ORDER:
            if S.BORN[k] == i and k in S.DONOR:
                donors.setdefault(S.DONOR[k], []).append(S.DISPLAY[k])
        for d, moons in donors.items():
            rows.append((f, ", ".join(moons) + " ← " + S.DISPLAY[d], msg))
            msg = ""
        for k, j in S.DIED.items():
            if j == i:
                rows.append((f, "† " + S.DISPLAY[k], msg))
                msg = ""
    rows += [(f, str(y), ". .") for f, y in YEARS]
    return sorted(rows, key=lambda r: r[0])


# ---------------------------------------------------------------- camera
# (second, camera xyz, target xyz, lens, follow): follow 0..1 pulls the
# camera along with MainWindow.
CAMERA = [
    (0.0, (0.0, -7.0, 3.2), (0.0, 0.0, 2.1), 30, 0.0),     # the sun low, under the title
    (3.0, (1.5, -8.0, 3.5), (0.0, 0.0, 2.0), 30, 0.0),
    (9.0, (3.0, -11.0, 5.0), (0.0, 0.0, 0.0), 28, 0.0),
    (12.5, (0.0, -9.0, 3.0), (0.0, 0.0, 0.0), 30, 1.0),     # at MainWindow, the split
    (15.0, (2.0, -16.0, 7.0), (0.0, 0.0, 0.0), 26, 0.0),
    (21.5, (4.0, -18.0, 8.0), (0.0, 0.0, 0.0), 26, 0.0),
    (30.0, (-8.0, -22.0, 9.0), (0.0, 0.0, 0.0), 24, 0.0),   # seven years
    (40.0, (-10.0, -21.0, 8.0), (0.0, 0.0, 0.0), 24, 0.0),  # growth, outward
    (44.0, (0.0, -9.0, 3.0), (0.0, 0.0, 0.0), 26, 1.0),      # down to MainWindow
    (51.0, (0.0, -9.0, 3.0), (0.0, 0.0, 0.0), 24, 1.0),      # moons tearing off
    (53.0, (0.0, -9.0, 3.0), (0.0, 0.0, 0.0), 24, 1.0),
    (56.0, (1.0, -9.0, 15.0), (0.0, 0.0, 0.0), 24, 0.0),     # climbing out, over the plane
    (64.0, (9.0, -24.0, 10.0), (0.0, 0.0, 0.0), 26, 0.0),    # the whole system
    (76.0, (22.0, -18.0, 12.0), (0.0, 0.0, 5.5), 26, 0.0),    # a slow turn round it, the sun low under the end title
    (SECONDS, (26.0, -5.0, 10.0), (0.0, 0.0, 5.5), 26, 0.0),
]


def _hermite(ts_, vs, t):
    n = len(ts_)
    i = min(max(bisect.bisect_right(ts_, t) - 1, 0), n - 2)
    t0, t1 = ts_[i], ts_[i + 1]
    u = min(max((t - t0) / (t1 - t0), 0.0), 1.0)

    def slope(j):
        if j <= 0 or j >= n - 1:
            return 0.0
        return (vs[j + 1] - vs[j - 1]) / (ts_[j + 1] - ts_[j - 1])

    m0, m1 = slope(i) * (t1 - t0), slope(i + 1) * (t1 - t0)
    h00 = 2 * u ** 3 - 3 * u ** 2 + 1
    h10 = u ** 3 - 2 * u ** 2 + u
    h01 = -2 * u ** 3 + 3 * u ** 2
    h11 = u ** 3 - u ** 2
    return h00 * vs[i] + h10 * m0 + h01 * vs[i + 1] + h11 * m1


_CT = [k[0] for k in CAMERA]


FOLLOW = (-0.8, -4.0, 2.2)  # outward, along the orbit, up: from MainWindow


def camera(frame):
    """Camera, target, lens. While following, the camera rides just outside
    MainWindow's orbit and looks in at it, the sun behind it."""
    t = t_of(frame)
    cam = [_hermite(_CT, [k[1][a] for k in CAMERA], t) for a in range(3)]
    tgt = [_hermite(_CT, [k[2][a] for k in CAMERA], t) for a in range(3)]
    lens = _hermite(_CT, [k[3] for k in CAMERA], t)
    w = min(max(_hermite(_CT, [k[4] for k in CAMERA], t), 0.0), 1.0)
    if w:
        x, y, z = place("mainwindow", frame)
        r = math.hypot(x, y)
        out, along = (x / r, y / r), (-y / r, x / r)
        fc = (x + FOLLOW[0] * out[0] + FOLLOW[1] * along[0],
              y + FOLLOW[0] * out[1] + FOLLOW[1] * along[1], z + FOLLOW[2])
        cam = [cam[a] + w * (fc[a] - cam[a]) for a in range(3)]
        tgt = [tgt[a] + w * ((x, y, z)[a] - tgt[a]) for a in range(3)]
    return tuple(cam), tuple(tgt), lens


# ---------------------------------------------------------------- titles

def _system_at(day):
    b = S.SIZES[S.sample_at(ts(day))]
    return len(b), sum(b.values())


NUMBER = {n: w for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}


def cards():
    """(start, end, layout, big line, small line), timed to the clock."""
    q_classes, q_lines = _system_at("2025-12-31")
    _, spring_from = _system_at("2026-03-01")
    _, spring_to = _system_at("2026-05-31")
    classes, lines = len(S.SIZES[-1]), sum(S.SIZES[-1].values())
    split = sorted(S.DISPLAY[k] for k, d in S.DONOR.items()
                   if datetime.fromtimestamp(S.TIMES[S.BORN[k]]).date().isoformat()
                   in ("2026-09-16", "2026-09-17"))
    return [
        (0.3, 3.2, "centre", "QtPass", "a solar system of classes"),
        (4.8, 8.8, "lower", "2014 – 2015", "MainWindow and its dialogs"),
        (10.6, 14.6, "lower", "November 2016",
         "Pass, ImitatePass and RealPass split off MainWindow"),
        (15.6, 18.6, "lower", "March 2018", "datahelpers breaks into three"),
        (19.0, 22.2, "lower", "September 2018",
         "QtPass splits off MainWindow: “It compiles, ship it . .”"),
        (22.6, 29.4, "lower", "2019 – 2025",
         f"seven quiet years: {q_classes} classes, {q_lines:,} lines"),
        (30.6, 36.6, "lower", "spring 2026",
         f"{spring_from:,} lines become {spring_to:,} in three months"),
        (44.0, 50.6, "lower", "16 – 17 September",
         f"{NUMBER.get(len(split), len(split))} classes pulled off in two days"),
        (51.4, 55.0, "lower", "24 September",
         "“Comments that say why, once”: MainWindow sheds 461 lines"),
        (61.0, 67.5, "lower", "today",
         f"{classes} classes, {lines:,} lines, in a belt of {S.TESTS[-1]:,} lines of tests"),
        (74.0, 87.5, "centre", "QtPass",
         f"{classes} classes · {lines:,} lines · twelve years"),
    ]
