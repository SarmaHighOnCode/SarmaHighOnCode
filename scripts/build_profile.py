"""Draws the profile images from live GitHub data and updates the README link.

Usage: GITHUB_TOKEN=... python scripts/build_profile.py
Needs only the Python standard library. Writes assets/*.svg and README.md.
"""
import json
import math
import os
import random
import re
import urllib.request
import xml.dom.minidom
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import quote

USER = "SarmaHighOnCode"
NAME = "Prajnadeep Sarma"
MIN_STARS = 100  # projects smaller than this get no pin
STAR_SIGNS = 4  # the most starred projects come first
COMPANY_SIGNS = 4  # then the best known companies, in this order
COMPANIES = (
    ("google-deepmind", "deepmind"),
    ("nvidia", "nvidia-nemo", "nvlabs", "rapidsai"),
    ("microsoft", "azure"),
    ("aws", "awslabs", "amzn", "amazon-science", "aws-samples"),
    ("google", "google-research"),
    ("intel",),
    ("uber",),
)
ROOT = Path(__file__).resolve().parent.parent

SANS = "-apple-system,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,Consolas,'Liberation Mono',monospace"

THEMES = {
    "light": dict(
        fg="#1f2328", mut="#59636e", acc="#b45309", line="#d97706", sky="#fbf9f5", curves=0.55,
        road="#dfe5ec", lot="#cfe3cb", win="#5b7a99", sign="#ffffff", pin="#dc2626",
        cars=("#2563eb", "#dc2626"),
        blocks=(("#e2d5c3", "#cbbba5", "#f3eadd"), ("#e6c79c", "#cfab7b", "#f4dfc0"),
                ("#e5b06a", "#c98f45", "#f3cf9d"), ("#dd8f35", "#b96f1c", "#f0b769")),
        wall="#f1ece2", tile="#e2dbcd", platform="#cfc7b8", tunnel="#8b8478", poster="#fffdf8",
        train="#ffffff", glass="#7fb2d9"),
    "dark": dict(
        fg="#f0f6fc", mut="#9198a1", acc="#f59e0b", line="#f59e0b", sky="#0a0a0c", curves=0.6,
        road="#111318", lot="#17191f", win="#fbbf24", sign="#16130d", pin="#f59e0b",
        cars=("#fff7d6", "#f87171"),
        blocks=(("#263041", "#1c2432", "#364357"), ("#2f3b50", "#222c3d", "#43526a"),
                ("#3a4860", "#2a354a", "#52647f"), ("#465775", "#333f58", "#657a9a")),
        wall="#131418", tile="#1c1e24", platform="#2a2d35", tunnel="#08080a", poster="#0a0b0e",
        train="#d9dde3", glass="#fbbf24"),
}

QUERY = """query($user: String!, $merged: String!) {
  user(login: $user) { contributionsCollection { contributionCalendar {
    totalContributions weeks { contributionDays { date weekday contributionCount } } } } }
  search(query: $merged, type: ISSUE, first: 100) { nodes { ... on PullRequest {
    mergedAt repository { nameWithOwner stargazerCount isPrivate } } } }
}"""


# ---------------------------------------------------------------- data

def fetch(token):
    body = json.dumps({"query": QUERY, "variables": {
        "user": USER, "merged": f"is:pr is:merged author:{USER} -user:{USER} sort:created-desc"}})
    request = urllib.request.Request(
        "https://api.github.com/graphql", body.encode(),
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "User-Agent": "profile-build"})
    with urllib.request.urlopen(request, timeout=30) as response:
        reply = json.load(response)
    if reply.get("errors"):
        raise SystemExit(f"GitHub API error: {reply['errors']}")
    return reply["data"]


def company_rank(name):
    owner = name.split("/")[0].lower()
    return next((rank for rank, owners in enumerate(COMPANIES) if owner in owners), len(COMPANIES))


def top_projects(nodes):
    """Projects that merged a pull request: the most starred, then the best known companies."""
    projects = {}
    for node in nodes:
        repo = node["repository"]
        if repo["isPrivate"] or repo["stargazerCount"] < MIN_STARS:
            continue
        project = projects.setdefault(repo["nameWithOwner"], dict(
            name=repo["nameWithOwner"], stars=repo["stargazerCount"], days=[]))
        project["days"].append(node["mergedAt"][:10])
    by_stars = sorted(projects.values(), key=lambda p: -p["stars"])
    others = sorted(by_stars[STAR_SIGNS:], key=lambda p: company_rank(p["name"]))  # keeps star order within a company
    return by_stars[:STAR_SIGNS] + others[:COMPANY_SIGNS]


# ---------------------------------------------------------------- drawing helpers

def svg(width, height, label, css, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img">'
            f"<title>{escape(label)}</title><style>{css}"
            "@media(prefers-reduced-motion:reduce){*{animation:none!important}}</style>"
            f"{body}</svg>")


def text(x, y, content, size, fill, font=SANS, extra=""):
    return f'<text x="{x:g}" y="{y:g}" font-family="{font}" font-size="{size}" fill="{fill}"{extra}>{content}</text>'


def points(corners):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in corners)


def short(count):
    return f"{count / 1000:.1f}k" if count >= 1000 else str(count)


def day_month(iso):
    day = date.fromisoformat(iso)
    return f"{day.day} {day:%b}"


# ---------------------------------------------------------------- city

CITY_W, CITY_H = 846, 590
TILE_W, TILE_H = 13.0, 6.2
SIGN_RIGHT = 790
SIGN_ROW = 25  # pixels from one sign to the next

CITY_CSS = (
    "@keyframes g{from{transform:scaleY(.01)}}.g{animation:g 1.1s cubic-bezier(.2,1.2,.4,1) both}"
    "@keyframes w{0%,92%,100%{opacity:1}95%{opacity:.15}}.w{animation:w 9s infinite}"
    "@keyframes p{from{transform:translateY(-60px);opacity:0}}.p{animation:p .6s cubic-bezier(.3,1.5,.5,1) both}"
    "@keyframes l{from{opacity:0}}.l{animation:l .5s both}"
    "@keyframes o{to{stroke-dashoffset:var(--e)}}.o{animation:o linear infinite}"
    "@keyframes c{from{transform:translate(var(--a))}to{transform:translate(var(--b))}}.c{animation:c linear infinite}")


def iso(x, y, z=0.0):
    """City grid (week, weekday, height) to image coordinates."""
    return 124 + (x - y) * TILE_W, 184 + (x + y) * TILE_H - z


def curves(c):
    """The curves from BackgroundPaths.tsx on prajnadeepsarma.me: 36 each way, 35% visible."""
    rng = random.Random(21)
    scale = max(CITY_W / 696, CITY_H / 316) * 1.12
    out = [f'<g transform="translate(423,170) scale({scale:.4f}) translate(-348,-158)" fill="none" '
           f'stroke="{c["line"]}" stroke-linecap="round" opacity="{c["curves"]}">']
    for side in (1, -1):
        for i in range(36):
            q = i * 5 * side
            start = rng.random()
            out.append(
                f'<path class="o" vector-effect="non-scaling-stroke" pathLength="1" d="M{q - 380} {-189 - i * 6}'
                f"C{q - 380} {-189 - i * 6} {q - 312} {216 - i * 6} {152 - q} {343 - i * 6}"
                f'C{616 - q} {470 - i * 6} {684 - q} {875 - i * 6} {684 - q} {875 - i * 6}" '
                f'stroke-width="{0.5 + i * 0.06:.2f}" stroke-opacity="{0.25 + i * 0.025:.3f}" '
                f'stroke-dasharray=".35 .65" stroke-dashoffset="{-start:.3f}" '
                f'style="--e:{-start - 1:.3f};animation-duration:{18 + rng.random() * 8:.1f}s"/>')
    return "".join(out) + "</g>"


def height(x, y, count):
    if not count:
        return 0.0
    ground = iso(x + 0.5, y + 0.5)[1]
    return min(7 + math.sqrt(count) * 15, ground - 112)  # stay clear of the title


def windows(rng, x, y, h):
    d = []
    z = 5
    while z < h - 5:
        for u in (0.16, 0.42, 0.68):
            for left_face in (True, False):
                if rng.random() < 0.62:
                    px, py = iso(x + 0.1 + u * 0.8, y + 0.9, z) if left_face else iso(x + 0.9, y + 0.9 - u * 0.8, z)
                    d.append(f"M{px:.1f},{py:.1f}l1.8,{'.8' if left_face else '-.8'}v-3.2l-1.8,{'-.8' if left_face else '.8'}z")
        z += 7
    return "".join(d)


def building(c, x, y, day, tallest):
    count = day["contributionCount"]
    x0, x1, y0, y1 = x + 0.1, x + 0.9, y + 0.1, y + 0.9
    if not count:
        lot = points([iso(x0, y0), iso(x1, y0), iso(x1, y1), iso(x0, y1)])
        return f'<polygon points="{lot}" fill="{c["lot"]}"/>'
    rng = random.Random(day["date"])  # the same day always lights the same windows
    h = height(x, y, count)
    left, right, roof = c["blocks"][min(3, int(math.sqrt(count) / 2))]
    faces = [
        ([iso(x0, y1), iso(x1, y1), iso(x1, y1, h), iso(x0, y1, h)], left),
        ([iso(x1, y1), iso(x1, y0), iso(x1, y0, h), iso(x1, y1, h)], right),
        ([iso(x0, y0, h), iso(x1, y0, h), iso(x1, y1, h), iso(x0, y1, h)], roof)]
    parts = [f'<polygon points="{points(corners)}" fill="{fill}"/>' for corners, fill in faces]
    lit = windows(rng, x, y, h)
    if lit:
        parts.append(f'<path class="w" style="animation-delay:{rng.uniform(0, 9):.1f}s" d="{lit}" fill="{c["win"]}"/>')
    if day["date"] == tallest:
        tx, ty = iso(x + 0.5, y + 0.5, h)
        parts.append(f'<path d="M{tx:.1f},{ty:.1f}v-16" stroke="{c["mut"]}"/>'
                     f'<circle class="w" cx="{tx:.1f}" cy="{ty - 16:.1f}" r="1.8" fill="#ef4444"/>')
    bx, by = iso(x1, y1)
    return (f'<g class="g" style="transform-origin:{bx:.0f}px {by:.0f}px;animation-delay:{x * 0.035:.2f}s">'
            + "".join(parts) + "</g>")


def traffic(c, weeks):
    out = []
    for i in range(7):
        (ax, ay), (bx, by) = iso(-1, 7.5), iso(weeks + 1, 7.5)
        lane = 2 if i % 2 else -1
        if i % 2:
            ax, ay, bx, by = bx, by, ax, ay
        out.append(f'<circle class="c" r="2" fill="{c["cars"][i % 2]}" style="--a:{ax:.0f}px,{ay + lane:.0f}px;'
                   f'--b:{bx:.0f}px,{by + lane:.0f}px;animation-duration:{17 + i * 3}s;animation-delay:-{i * 5}s"/>')
    return "".join(out)


def signs(c, projects, places):
    """One sign per project, in the order of top_projects, with a pin on each merge day."""
    if not projects:
        return ""
    pins = {}
    for project in projects:
        for day in project["days"]:
            if day in places:
                x, y, count = places[day]
                pins[day] = iso(x + 0.5, y + 0.5, height(x, y, count))
    out = []
    heading = "OSS · merged pull requests"
    width = len(heading) * 6.95 + 20
    board_left = SIGN_RIGHT - width
    board_bottom = 117 + (len(projects) - 1) * SIGN_ROW + 11
    ordered = sorted(pins.items(), key=lambda pin: pin[1][0])
    for i, (day, (px, py)) in enumerate(ordered):
        if board_left + 6 < px < SIGN_RIGHT - 6 and py - 20 > board_bottom:
            out.append(f'<path class="l" style="animation-delay:{3 + i * 0.1:.1f}s" d="M{px:.1f},90V{py - 20:.1f}" '
                       f'stroke="{c["acc"]}" stroke-width="1.4"/>')
        else:  # too far from the signs for a pole, so the date links the two
            out.append(f'<g class="l" style="animation-delay:{3.4 + i * 0.1:.1f}s" stroke="{c["sky"]}" stroke-width="4" '
                       f'paint-order="stroke">' + text(px, py - 30, day_month(day), 10.5, c["fg"], MONO, ' text-anchor="middle"') + "</g>")
    out.append(f'<g class="l" style="animation-delay:2.8s"><rect x="{board_left:.0f}" y="76" width="{width:.0f}" '
               f'height="24" rx="4" fill="{c["acc"]}"/>'
               + text(SIGN_RIGHT - width / 2, 92, heading, 12, c["sky"], MONO, ' font-weight="700" text-anchor="middle"')
               + "</g>")
    for i, project in enumerate(projects):
        y = 117 + i * SIGN_ROW
        latest = max(project["days"])
        when = day_month(latest) if latest in places else latest[:4]  # older than the city: year only
        merges = len(project["days"])
        label = escape(project["name"]) + (f" ×{merges}" if merges > 1 else "")
        width = (len(project["name"]) + (3 if merges > 1 else 0)) * 6.65 + 130
        out.append(
            f'<g class="l" style="animation-delay:{3 + i * 0.16:.2f}s"><rect x="{SIGN_RIGHT - width:.0f}" y="{y - 11}" '
            f'width="{width:.0f}" height="22" rx="4" fill="{c["sign"]}" stroke="{c["acc"]}"/>'
            + text(SIGN_RIGHT - width + 9, y + 4, label, 11.5, c["fg"], MONO)
            + text(SIGN_RIGHT - 58, y + 4, f'★ {short(project["stars"])}', 11.5, c["acc"], MONO,
                   ' font-weight="700" text-anchor="end"')
            + text(SIGN_RIGHT - 9, y + 4, when, 11.5, c["mut"], MONO, ' text-anchor="end"')
            + "</g>")
    for i, (day, (px, py)) in enumerate(ordered):
        out.append(
            f'<g class="p" style="animation-delay:{3.2 + i * 0.15:.2f}s"><path transform="translate({px:.1f},{py:.1f})" '
            f'd="M0,0C-3,-7 -8,-10 -8,-16A8,8 0 1 1 8,-16C8,-10 3,-7 0,0z" fill="{c["pin"]}" stroke="{c["sky"]}" '
            f'stroke-width="1.2"/><circle cx="{px:.1f}" cy="{py - 16:.1f}" r="3" fill="{c["sky"]}"/></g>')
    return "".join(out)


def city_label(projects):
    names = ", ".join(p["name"] for p in projects)
    return (f"{NAME}. A year of contributions drawn as a city, one building per day."
            + (f" Pins mark merged pull requests in {names}." if names else ""))


def city(c, calendar, projects):
    weeks = calendar["weeks"]
    places, cells = {}, []
    for x, week in enumerate(weeks):
        for day in week["contributionDays"]:
            places[day["date"]] = (x, day["weekday"], day["contributionCount"])
            cells.append((x, day["weekday"], day))
    cells.sort(key=lambda cell: (cell[0] + cell[1], cell[0]))  # back to front
    best = max((cell[2] for cell in cells), key=lambda day: day["contributionCount"])
    n = len(weeks)
    ground = points([iso(-1, -1), iso(n + 1, -1), iso(n + 1, 8), iso(-1, 8)])
    out = [f'<rect width="{CITY_W}" height="{CITY_H}" fill="{c["sky"]}"/>', curves(c),
           f'<polygon points="{ground}" fill="{c["road"]}"/>']
    out += [building(c, x, y, day, best["date"]) for x, y, day in cells]
    out += [traffic(c, n), signs(c, projects, places)]
    bx, by, count = places[best["date"]]
    merged = {day for project in projects for day in project["days"]}
    lx, ly = iso(bx + 0.5, by + 0.5, height(bx, by, count))
    behind_signs = lx > 460 and ly - 36 < 128 + (len(projects) - 1) * SIGN_ROW
    out.append(
        f'<g stroke="{c["sky"]}" stroke-width="6" stroke-linejoin="round" paint-order="stroke">'
        + text(28, 58, NAME, 38, c["fg"], SANS, ' font-weight="600" letter-spacing="-1"')
        + text(29, 86, f'Building, <tspan font-family="Georgia,serif" font-style="italic" fill="{c["acc"]}">breaking,'
                       "</tspan> iterating.", 17, c["mut"])
        + text(28, 548, f'{calendar["totalContributions"]:,} contributions in a year. Every building is one day.', 14, c["fg"])
        + (text(28, 568, "Pins mark the days OSS projects merged my code.", 14, c["mut"]) if projects else "")
        + (text(lx, ly - 25, f'{day_month(best["date"])}: {count}', 11, c["mut"], MONO, ' text-anchor="middle"')
           if best["date"] not in merged and not behind_signs and (ly > 140 or lx > 400)
           else "")  # no room beside a pin, a sign or the title
        + "</g>")
    return svg(CITY_W, CITY_H, city_label(projects), CITY_CSS, "".join(out))


# ---------------------------------------------------------------- metro

def underground(c):
    rng = random.Random(3)
    out = [f'<rect width="846" height="92" fill="{c["wall"]}"/><path d="M0,0H846V8H0z" fill="{c["platform"]}"/>']
    for _ in range(70):
        out.append(f'<ellipse cx="{rng.uniform(0, 846):.0f}" cy="{rng.uniform(16, 86):.0f}" rx="{rng.uniform(2, 8):.1f}" '
                   f'ry="{rng.uniform(1, 3):.1f}" fill="{c["tile"]}"/>')
    out.append(f'<circle cx="52" cy="50" r="23" fill="none" stroke="{c["acc"]}" stroke-width="7"/>'
               f'<rect x="20" y="42" width="64" height="16" fill="{c["acc"]}"/>'
               + text(52, 54, "METRO", 11.5, c["wall"], SANS, ' font-weight="700" text-anchor="middle"')
               + text(104, 47, "Under the city: things I built", 24, c["fg"], SANS, ' font-weight="600" letter-spacing="-.4"')
               + text(105, 69, "Pick a station to open the project.", 14, c["mut"]))
    return svg(846, 92, "Under the city: things I built", "", "".join(out))


def poster_database(c):
    out = [text(10, 20, "DIKHAO * SE students;", 10.5, c["acc"], MONO)]
    for row in range(5):
        for col in range(4):
            head = row == 0
            out.append(f'<rect x="{10 + col * 40}" y="{30 + row * 18}" width="37" height="15" rx="2" '
                       f'fill="{c["acc"] if head else c["tile"]}"/><path d="M{15 + col * 40},{37.5 + row * 18}'
                       f'h{(22, 14, 26, 18)[(col + row) % 4]}" stroke="{c["poster"] if head else c["mut"]}" stroke-width="2.5"/>')
    out.append(f'<rect class="s" x="7" y="46" width="163" height="19" rx="4" fill="none" stroke="{c["line"]}" stroke-width="2"/>')
    return "".join(out), (".s{animation:s 5s steps(1) infinite}@keyframes s{0%{transform:none}25%{transform:translateY(18px)}"
                          "50%{transform:translateY(36px)}75%{transform:translateY(54px)}}")


def poster_orbit(c):
    rng = random.Random(5)
    out, css = [], "@keyframes a{to{offset-distance:100%}}.a{animation:a linear infinite;offset-rotate:0deg}"
    for _ in range(46):
        angle, r = rng.uniform(0, math.tau), rng.uniform(34, 86)
        out.append(f'<circle cx="{89 + r * math.cos(angle):.0f}" cy="{65 + r * 0.62 * math.sin(angle):.0f}" r="1" fill="{c["mut"]}"/>')
    out.append(f'<circle cx="89" cy="65" r="21" fill="{c["line"]}"/><path d="M75,55q9,-7 17,0t12,2M72,70q12,8 20,1t14,3" '
               f'stroke="{c["poster"]}" stroke-width="3" fill="none"/>')
    for rx, ry, tilt, seconds in ((40, 15, -20, 5), (58, 22, 18, 8), (76, 28, -8, 12)):
        ring = f"M{-rx},0A{rx},{ry} 0 1 1 {rx},0A{rx},{ry} 0 1 1 {-rx},0"
        out.append(f'<g transform="translate(89,65) rotate({tilt})"><path d="{ring}" fill="none" stroke="{c["line"]}" '
                   f'stroke-opacity=".45"/><rect class="a" x="-4" y="-2.5" width="8" height="5" fill="{c["fg"]}" '
                   f"style=\"offset-path:path('{ring}');offset-anchor:0 0;animation-duration:{seconds}s\"/></g>")
    return "".join(out), css


def poster_campus(c):
    out = [f'<circle cx="89" cy="68" r="48" fill="{c["line"]}" fill-opacity=".1" stroke="{c["line"]}" stroke-dasharray="4 4"/>']
    out += [f'<circle class="r" cx="89" cy="68" r="48" fill="none" stroke="{c["line"]}" stroke-width="1.5" '
            f'style="animation-delay:-{i * 1.3:.1f}s"/>' for i in range(3)]
    out += [f'<circle cx="{x}" cy="{y}" r="5" fill="{c["line"]}"/>' for x, y in ((64, 58), (110, 52), (76, 92), (108, 86), (90, 70))]
    out += [f'<circle cx="{x}" cy="{y}" r="5" fill="{c["mut"]}" opacity=".5"/>' for x, y in ((16, 30), (162, 112), (158, 24), (20, 112))]
    for i, (x, y, w) in enumerate(((66, 36, 34), (110, 30, 28), (108, 64, 36))):
        out.append(f'<g class="b" style="animation-delay:{i * 1.4:.1f}s"><path d="M{x},{y}h{w}v13h-{w - 9}l-5,5v-5h-4z" '
                   f'fill="{c["fg"]}"/><path d="M{x + 5},{y + 6.5}h{w - 12}" stroke="{c["poster"]}" stroke-width="2.5"/></g>')
    return "".join(out), (".r{transform-origin:89px 68px;animation:r 3.9s linear infinite}@keyframes r{from{transform:scale(.1)}"
                          "to{transform:scale(1);opacity:0}}.b{animation:b 4.2s infinite}"
                          "@keyframes b{0%,100%{opacity:0}8%,60%{opacity:1}75%{opacity:0}}")


def poster_intern(c):
    out = [f'<rect x="26" y="10" width="126" height="84" rx="5" fill="{c["train"]}" stroke="{c["mut"]}"/>'
           '<rect x="33" y="17" width="112" height="68" fill="#0f766e"/>']
    for i, (x, y, w, h) in enumerate(((39, 22, 52, 34), (66, 34, 56, 36), (50, 44, 60, 34), (84, 24, 54, 30))):
        out.append(f'<g class="n" style="animation-delay:{i * 0.9:.1f}s"><rect x="{x}" y="{y}" width="{w}" height="{h}" '
                   f'fill="#c6c6c6" stroke="#444"/><rect x="{x + 1.5}" y="{y + 1.5}" width="{w - 3}" height="7" fill="#1e3a8a"/>'
                   f'<path d="M{x + 6},{y + 15}h{w - 20}M{x + 6},{y + 21}h{w - 28}" stroke="#555" stroke-width="2"/></g>')
    out.append(f'<path d="M78,94h22l5,8h-32z" fill="{c["mut"]}"/><path d="M89,130c-26,0 -34,0 -34,-6q2,-16 22,-18a13,13 0 1 1 '
               f'24,0q20,2 22,18c0,6 -8,6 -34,6z" fill="{c["tunnel"]}" stroke="{c["mut"]}"/>')
    return "".join(out), ".n{animation:n 6s infinite}@keyframes n{0%,100%{opacity:0}2%,88%{opacity:1}92%{opacity:0}}"


STATIONS = [
    dict(name="MeraDB", repo="meradb", stack="C++ · Python", poster=poster_database,
         about=("A database engine written", "from scratch, with queries", "in Hinglish.")),
    dict(name="ACM-Orbital", repo="acm-orbital", stack="FastAPI · Three.js", poster=poster_orbit,
         about=("Steers 50 satellites past", "10,000+ pieces of space", "debris.")),
    dict(name="Proximity", repo="Proximity", stack="Python · TypeScript", poster=poster_campus,
         about=("Anonymous campus talk.", "You have to be there", "to post.")),
    dict(name="ShadowIntern", repo="randomize-hackthon", stack="React · Three.js", poster=poster_intern,
         about=("A dark comedy game about", "surviving a corporate", "internship.")),
]


def station(c, index):
    stop = STATIONS[index]
    scene, css = stop["poster"](c)
    out = [f'<defs><pattern id="t" width="26" height="13" patternUnits="userSpaceOnUse"><path d="M0,.5H26M.5,0V6.5M13.5,6.5V13M0,7H26" '
           f'stroke="{c["tile"]}"/></pattern><clipPath id="k"><rect width="178" height="130"/></clipPath></defs>'
           f'<rect width="423" height="244" fill="{c["wall"]}"/><rect width="423" height="166" fill="url(#t)"/>'
           f'<rect x="16" y="18" width="190" height="34" fill="{c["acc"]}"/><rect x="16" y="58" width="190" height="90" fill="{c["wall"]}"/>',
           text(26, 42, stop["name"], 22, c["wall"], SANS, ' font-weight="700" letter-spacing="-.3"')]
    out += [text(17, 76 + i * 19, line, 14.5, c["fg"]) for i, line in enumerate(stop["about"])]
    out.append(text(17, 140, stop["stack"], 11.5, c["mut"], MONO))
    out.append(f'<g transform="translate(226,18)"><rect x="-4" y="-4" width="186" height="138" fill="{c["platform"]}"/>'
               f'<g clip-path="url(#k)"><rect width="178" height="130" fill="{c["poster"]}"/>{scene}</g></g>'
               f'<rect y="166" width="423" height="78" fill="{c["tunnel"]}"/><path d="M0,234H423" stroke="{c["mut"]}" stroke-width="2"/>'
               f'<path d="M0,238H423" stroke="{c["platform"]}" stroke-width="4" stroke-dasharray="6 8"/>')
    cars = ""
    for x in (0, 126, 252):
        cars += (f'<rect x="{x}" width="122" height="46" rx="7" fill="{c["train"]}"/><rect x="{x}" y="31" width="122" height="5" fill="{c["line"]}"/>'
                 + "".join(f'<rect x="{x + 9 + i * 28}" y="8" width="20" height="16" rx="2" fill="{c["glass"]}"/>' for i in range(4))
                 + f'<circle cx="{x + 24}" cy="48" r="5" fill="{c["mut"]}"/><circle cx="{x + 98}" cy="48" r="5" fill="{c["mut"]}"/>')
    far = 440 if index % 2 == 0 else -440
    css += (f".v{{animation:v 13s infinite}}@keyframes v{{0%{{transform:translateX({-far}px);animation-timing-function:cubic-bezier(.1,.7,.3,1)}}"
            f"25%,55%{{transform:none;animation-timing-function:cubic-bezier(.7,0,.9,.4)}}78%,100%{{transform:translateX({far}px)}}}}")
    out.append(f'<g transform="translate(24,181)"><g class="v" style="animation-delay:-{index * 3.1:.1f}s">{cars}</g></g>'
               f'<rect y="160" width="423" height="8" fill="{c["platform"]}"/>'
               f'<path d="M0,161H423" stroke="{c["line"]}" stroke-width="2" stroke-dasharray="10 5"/>')
    return svg(423, 244, station_label(stop), css, "".join(out))


def station_label(stop):
    return f'{stop["name"]}: {" ".join(stop["about"])}'


# ---------------------------------------------------------------- README

def picture(name, label, width):
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg">'
            f'<img src="assets/{name}-light.svg" width="{width}" align="top" alt="{escape(label)}"></picture>')


def readme(projects):
    terms = ["is:pr", "is:merged", f"author:{USER}"] + [f'repo:{p["name"]}' for p in projects]
    merged = "https://github.com/search?type=pullrequests&amp;q=" + "+".join(quote(term, safe="") for term in terms)
    # No spaces between images, or GitHub wraps the second station onto a new line.
    images = [f'<a href="{merged}">{picture("city", city_label(projects), "100%")}</a>',
              picture("underground", "Under the city: things I built", "100%")]
    images += [f'<a href="https://github.com/{USER}/{stop["repo"]}">'
               f'{picture("station-" + stop["name"].lower(), station_label(stop), "50%")}</a>' for stop in STATIONS]
    return "<p>" + "".join(images) + "</p>"


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("Set GITHUB_TOKEN first, for example to the output of: gh auth token")
    data = fetch(token)
    calendar = data["user"]["contributionsCollection"]["contributionCalendar"]
    projects = top_projects(data["search"]["nodes"])
    files = {}
    for theme, c in THEMES.items():
        files[f"city-{theme}"] = city(c, calendar, projects)
        files[f"underground-{theme}"] = underground(c)
        for i, stop in enumerate(STATIONS):
            files[f'station-{stop["name"].lower()}-{theme}'] = station(c, i)
    for name, content in files.items():
        xml.dom.minidom.parseString(content.encode())  # stop before publishing a broken image
        (ROOT / "assets" / f"{name}.svg").write_text(content, encoding="utf-8", newline="\n")
    path = ROOT / "README.md"
    page, found = re.subn(r"(<!-- images:start -->\n).*?(\n<!-- images:end -->)",
                          lambda m: m[1] + readme(projects) + m[2], path.read_text(encoding="utf-8"), flags=re.S)
    if found != 1:
        raise SystemExit("README.md needs exactly one images:start / images:end pair")
    path.write_text(page, encoding="utf-8", newline="\n")
    print(f'{calendar["totalContributions"]} contributions, {len(projects)} projects, {len(files)} images')


if __name__ == "__main__":
    main()
