"""Draws a car drifting across your GitHub contribution graph (animated SVG)."""
import json, math, os, random, sys, urllib.request

QUIET = 0.5  # strength of days with no commits (1 = same as busy days, 0 = stay dark)
STEP, SIZE, PAD, TOP = 14, 11, 40, 62
LOOP = 14  # seconds per lap

# the drive: (second, how far along the grid, pixels below the middle line)
PATH = [(0, .06, 0), (1.2, .065, 0), (2.2, .12, 3), (3.0, .21, 17), (3.7, .30, 21), (4.3, .375, 4),
        (4.85, .42, -24), (5.45, .395, -39), (6.0, .345, -24), (6.5, .352, 5), (7.0, .41, 23),
        (7.65, .495, 11), (8.35, .575, -22), (9.0, .655, -13), (9.55, .725, 17), (10.15, .83, 9),
        (10.75, .955, -3), (11.5, 1.17, 0)]
ANGLE = 38  # how far the rear steps out, in degrees
FPS = 20
COLORS = ["#7c4ddb", "#c566f0", "#ff5fa2", "#ffa94d"]


def fetch(user, token):
    query = ("query($u:String!){user(login:$u){contributionsCollection{contributionCalendar"
             "{weeks{contributionDays{weekday contributionCount}}}}}}")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": {"u": user}}).encode(),
        headers={"Authorization": f"bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.load(res)
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return [[(d["weekday"], d["contributionCount"]) for d in w["contributionDays"]] for w in weeks]


def sample():
    return [[(d, (w * 7 + d * 3) % 5) for d in range(7)] for w in range(53)]


def spline(second):
    """A smooth curve through the PATH points: returns (along, down)."""
    second = min(max(second, 0), PATH[-1][0])
    i = max(j for j in range(len(PATH) - 1) if PATH[j][0] <= second)
    p = [PATH[min(max(k, 0), len(PATH) - 1)] for k in (i - 1, i, i + 1, i + 2)]
    t0, t1 = p[1][0], p[2][0]
    u = (second - t0) / (t1 - t0)

    def axis(k):
        a, b = p[1][k], p[2][k]
        m0 = (p[2][k] - p[0][k]) / (p[2][0] - p[0][0]) * (t1 - t0)
        m1 = (p[3][k] - p[1][k]) / (p[3][0] - p[1][0]) * (t1 - t0)
        return ((2 * u**3 - 3 * u**2 + 1) * a + (u**3 - 2 * u**2 + u) * m0
                + (-2 * u**3 + 3 * u**2) * b + (u**3 - u**2) * m1)

    return axis(1), axis(2)


def smooth(values, spread):
    """Gentle moving average so nothing jerks."""
    reach = int(spread * 3)
    weights = [math.exp(-(k / spread) ** 2 / 2) for k in range(-reach, reach + 1)]
    last = len(values) - 1
    return [sum(w * values[min(max(i + k - reach, 0), last)] for k, w in enumerate(weights)) / sum(weights)
            for i in range(len(values))]


def drive_line(grid):
    """Position, heading and slip of the car for every frame of the drive."""
    count = int(PATH[-1][0] * FPS) + 1
    points = [spline(i / FPS) for i in range(count)]
    xs = smooth([PAD + f * grid for f, _ in points], 3)
    ys = smooth([down for _, down in points], 3)

    # direction of travel, kept continuous so loops don't snap from 180 to -180
    travel, angle = [], 0.0
    for i in range(count):
        dx = xs[min(i + 1, count - 1)] - xs[max(i - 1, 0)]
        dy = ys[min(i + 1, count - 1)] - ys[max(i - 1, 0)]
        if math.hypot(dx, dy) > 1.5:
            new = math.degrees(math.atan2(dy, dx))
            angle += (new - angle + 180) % 360 - 180
        travel.append(angle)
    travel = smooth(travel, 3)

    # the nose points further into the turn than the car is actually moving
    turn = [(travel[min(i + 1, count - 1)] - travel[max(i - 1, 0)]) * FPS / 2 for i in range(count)]
    slip = smooth([ANGLE * math.tanh(t / 75) for t in turn], 4)
    heading = smooth([a + b for a, b in zip(travel, slip)], 2)
    return xs, ys, heading, slip


def anim(name, points):
    """An SVG animation from [(second, value), ...] over one lap."""
    values = ";".join(str(v) for _, v in points)
    times = ";".join(f"{t / LOOP:.4f}" for t, _ in points)
    return (f'<animate attributeName="{name}" values="{values}" keyTimes="{times}" '
            f'dur="{LOOP}s" repeatCount="indefinite"/>')


def move(kind, points):
    return anim("transform", points).replace("<animate ", f'<animateTransform type="{kind}" ')


def draw(weeks):
    grid = len(weeks) * STEP
    width, height = grid + PAD * 2, 7 * STEP + TOP * 2
    mid = TOP + 7 * STEP / 2

    xs, ys, headings, slips = drive_line(grid)
    rng = random.Random(7)  # same "randomness" every day

    def pos(second):
        i = min(int(second * FPS), len(xs) - 1)
        return xs[i], mid + ys[i], headings[i]

    frames = [(i / FPS, (x, mid + y, h)) for i, (x, y, h) in enumerate(zip(xs, ys, headings))]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
           '<defs><filter id="soft" filterUnits="userSpaceOnUse" '
           f'x="-80" y="-80" width="{width + 160}" height="{height + 160}"><feGaussianBlur stdDeviation="7"/></filter></defs>',
           f'<rect width="{width}" height="{height}" rx="8" fill="#13111c"/>']

    for x, week in enumerate(weeks):
        cx = PAD + x * STEP
        wiped = 11.6 + (1 - x / len(weeks)) * 1.2  # clears right to left before the next lap
        for day, count in week:
            y = TOP + day * STEP
            square = f'x="{cx}" y="{y}" width="{SIZE}" height="{SIZE}" rx="2"'
            out.append(f'<rect {square} fill="#07060b"/>')
            strength = 1 if count else QUIET
            if not strength:
                continue
            # painted when the tyres swing over it, or once the car has driven past
            hit = next((t for t, (px, py, _) in frames if t > 1 and (
                (px - cx - 5) ** 2 + (py - y - 5) ** 2 < 36 ** 2 or px - 40 > cx)), 11.5)
            cloud = (math.sin(x * .29 + day * .83) + math.sin(x * .13 - day * .57 + 2)
                     + math.sin(x * .071 + day * .31 + 4) + rng.uniform(-.7, .7))
            color = COLORS[int((cloud + 4) * 1.5) % len(COLORS)]
            out.append(f'<rect {square} fill="{color}" opacity="0">' + anim("opacity", [
                (0, 0), (round(hit, 2), 0), (round(hit + .12, 2), strength),
                (round(wiped, 2), strength), (round(wiped + .15, 2), 0), (LOOP, 0)]) + '</rect>')

    # tyre smoke: puffs left where the rear wheels were, growing and fading
    out.append('<g filter="url(#soft)" fill="#fff">')
    born = .7
    while born < 11:
        px, py, heading = pos(born)
        rad = math.radians(heading)
        side = rng.uniform(-14, 14)
        back = rng.uniform(26, 36)
        sx = px - back * math.cos(rad) - side * math.sin(rad)
        sy = py - back * math.sin(rad) + side * math.cos(rad)
        sliding = born < 1.8 or abs(slips[int(born * FPS)]) > 15
        thick = round(rng.uniform(.32, .48) if sliding else .14, 2)
        size, grown = round(rng.uniform(8, 12)), round(rng.uniform(28, 42))
        gone = round(born + rng.uniform(1.4, 2.0), 2)
        t = round(born, 2)
        out.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{size}" opacity="0">'
                   + anim("r", [(0, size), (t, size), (gone, grown), (LOOP, grown)])
                   + anim("opacity", [(0, 0), (t, 0), (round(t + .15, 2), thick), (gone, 0), (LOOP, 0)])
                   + '</circle>')
        born += rng.uniform(.07, .13)
    out.append('</g>')

    # the car drives the path, leaves on the right, then rolls back in from the left
    places = [(t, f"{px:.1f} {py:.1f}") for t, (px, py, _) in frames]
    turns = [(t, f"{h:.1f}") for t, (_, _, h) in frames]
    steer = [(i / FPS, f"{max(-35, min(35, -s)):.1f}") for i, s in enumerate(slips)]
    start_x, start_y, _ = pos(0)
    places += [(12.1, f"{width + 80} {mid}"), (12.11, f"-80 {mid}"), (LOOP, f"{start_x:.1f} {start_y:.1f}")]
    # reset the angle while off screen, so it never unwinds in view
    for angles in (turns, steer):
        angles += [(12.1, angles[-1][1]), (12.11, "0.0"), (LOOP, "0.0")]
    out.append(f'<g>{move("translate", places)}<g>{move("rotate", turns)}')

    # top view of the car, drawn nose up and turned to face right
    out.append(
        '<g transform="rotate(90) scale(1.05)">'
        '<g fill="#050409">'
        + "".join(f'<g transform="translate({side} -18)"><g>{move("rotate", steer)}'
                  '<rect x="-4" y="-8" width="8" height="16" rx="3"/></g></g>' for side in (-16, 16)) +
        '<rect x="-18" y="13" width="7" height="14" rx="3"/><rect x="11" y="13" width="7" height="14" rx="3"/></g>'
        '<path d="M-9 -36 Q0 -40 9 -36 Q15 -30 15 -18 L14 8 Q17 18 15 31 Q14 36 8 36 L-8 36 Q-14 36 -15 31 Q-17 18 -14 8 L-15 -18 Q-15 -30 -9 -36Z" fill="#2f81f7"/>'
        '<path d="M-10 -11 Q0 -16 10 -11 L8 -2 L-8 -2Z" fill="#0d1117"/>'
        '<rect x="-8" y="-1" width="16" height="15" rx="3" fill="#79c0ff"/>'
        '<path d="M-8 15 L8 15 L9 23 L-9 23Z" fill="#0d1117"/>'
        '<rect x="-14" y="30" width="28" height="4" rx="2" fill="#1158c7"/>'
        '<g fill="#fff8c5"><rect x="-11" y="-35" width="6" height="3" rx="1"/><rect x="5" y="-35" width="6" height="3" rx="1"/></g>'
        '<g fill="#ff5f56"><rect x="-12" y="34" width="6" height="2"/><rect x="6" y="34" width="6" height="2"/></g>'
        '</g></g></g></svg>')
    return "".join(out)


if __name__ == "__main__":
    if "--sample" in sys.argv:
        weeks = sample()
    else:
        weeks = fetch(os.environ["GITHUB_USER"], os.environ["GITHUB_TOKEN"])
    os.makedirs("dist", exist_ok=True)
    with open("dist/car.svg", "w") as f:
        f.write(draw(weeks))
