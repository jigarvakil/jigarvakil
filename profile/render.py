#!/usr/bin/env python3
"""
Animated SVG profile cards for github.com/jigarvakil.

    python profile/render.py            # animated cards
    STATIC=1 python profile/render.py   # final frame only, no animation

Writes every card into profile/cards/. Everything is GitHub-image-sandbox safe:
no JavaScript, one inline <style> (CSS keyframes) plus SMIL, fonts subset per card
and embedded as base64 WOFF, layout measured from the font's hmtx table.
Needs: fonttools, pillow. Uses GITHUB_TOKEN for the GraphQL API; without it (or on
any network error) the cards fall back to clearly labelled sample data.
"""
from __future__ import annotations

import base64
import datetime as dt
import io
import json
import math
import os
import random
import re
import sys
import urllib.request
from pathlib import Path

from fontTools import subset as ftsubset
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE / "cards"
STATIC = os.environ.get("STATIC") == "1"
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()

# ─────────────────────────────────────────────────────────────── your details ──
CONFIG = {
    "login": "jigarvakil",
    "name": "Jigar Vakil",
    "roles": [
        "Senior Full Stack Engineer",
        "React · Next.js · Node.js",
        "Frontend Team Lead & mentor",
        "Shipping RAG + AI features",
    ],
    "location": "Surat, India · remote worldwide",
    "college": "MCA, Parul University · 2020–2022",
    "learning": "AWS Solutions Architect · Kubernetes on EKS",
    "status": "open to work",
    "site": "jigarvakil.com",
    "orbit": ["react", "nextdotjs", "typescript", "nodedotjs", "graphql", "redux", "tailwindcss", "claude"],
    "about": [
        ("q", "hey! who are you?"),
        ("a", "I'm Jigar, a senior full stack engineer from Surat, India, with 7+ years of shipping for the web."),
        ("q", "what do you build?"),
        ("a", "React and Next.js frontends on Node + GraphQL backends. Fast, tested, localized into 40+ languages."),
        ("q", "where have you shipped?"),
        ("a", "Keller Williams' KW Command, Hootsuite, Renaissance Freckle, and now Syspos in Dubai."),
        ("q", "and right now?"),
        ("a", "Freelancing, building RAG reporting with Claude, and open to new remote work. Say hi!"),
    ],
    "rings": [
        ("FRONTEND", "#FF8A3D", ["react", "nextdotjs", "typescript", "javascript", "redux", "tailwindcss",
                                  "mui", "sass", "styledcomponents", "html5", "reacthookform", "vite"]),
        ("BACKEND & CLOUD", "#8FD694", ["nodedotjs", "express", "graphql", "apollographql", "postgresql", "mysql",
                                         "firebase", "php", "nginx", "pm2", "docker", "kubernetes"]),
        ("TESTING & TOOLING", "#FFD45C", ["jest", "testinglibrary", "cypress", "mockserviceworker", "webpack",
                                           "githubactions", "git", "github", "figma", "postman", "jira", "claude"]),
    ],
    # Competitive programming: replace with your real numbers, then set "sample": False.
    "cp": {
        "sample": True,
        "items": [
            {"name": "LeetCode", "icon": "leetcode", "color": "#FF8A3D", "value": 350, "label": "problems solved",
             "meta": "contest rating 1650", "goal": 500},
            {"name": "CodeChef", "icon": "codechef", "color": "#FF9EB1", "value": 1520, "label": "max rating",
             "meta": "2 star · 120 solved", "goal": 1800},
            {"name": "GeeksforGeeks", "icon": "geeksforgeeks", "color": "#8FD694", "value": 220,
             "label": "problems solved", "meta": "coding score 640", "goal": 300},
            {"name": "HackerRank", "icon": "hackerrank", "color": "#FFD45C", "value": 5,
             "label": "star problem solving", "meta": "6 badges · 3 certificates", "goal": 6},
        ],
    },
    "projects": [
        {"name": "syspos-loyalty-crm", "color": "#FF8A3D", "chip": "Client",
         "desc": "Loyalty and wallet passes, RAG-powered AI reporting, CRM dashboards and inventory for a Dubai POS company.",
         "lang": "JavaScript", "tech": ["nodedotjs", "claude", "nginx", "githubactions"]},
        {"name": "kw-command", "color": "#FF9EB1", "chip": "Client",
         "desc": "A suite of 10+ React and Next.js apps for Keller Williams' agent platform, localized into 40+ languages.",
         "lang": "JavaScript", "tech": ["react", "nextdotjs", "redux", "jest"]},
        {"name": "hootsuite-web", "color": "#8FD694", "chip": "Client",
         "desc": "Website, admin panel and social migration. Bundles cut from 2.8 MB to 2.1 MB, performance 62 to 89.",
         "lang": "JavaScript", "tech": ["graphql", "react", "nextdotjs", "sass"]},
        {"name": "freckle-panels", "color": "#FFD45C", "chip": "Client",
         "desc": "Student and educator panels for Renaissance Freckle. Assessment load time cut from 3.2s to 1.1s.",
         "lang": "JavaScript", "tech": ["react", "nextdotjs", "reacthookform", "jest"]},
    ],
    "links": [("Email", "gmail"), ("LinkedIn", "briefcase"), ("LeetCode", "leetcode"), ("CodeChef", "codechef"),
              ("GfG", "geeksforgeeks"), ("HackerRank", "hackerrank"), ("Portfolio", "globe")],
    "footer": "Thanks for stopping by — let's build something that scales.",
}

# ───────────────────────────────────────────────────────────────────── style ──
BG, BORDER, TEXT, MUTED = "#0F1012", "#26292E", "#F3EEE6", "#A29C94"
TANGERINE, BUTTER, SAGE, BLUSH = "#FF8A3D", "#FFD45C", "#8FD694", "#FF9EB1"
INK = "#1A1206"
HEAT = ["#1C1E22", "#2E4429", "#4C7A38", "#8FD694", "#FFD45C", "#FF8A3D"]
ACCENTS = [TANGERINE, BUTTER, SAGE, BLUSH]
LANG_COLORS = [TANGERINE, BUTTER, SAGE, BLUSH, "#F3EEE6", "#C9A27A", "#A29C94", "#5E8F4F"]
FULL_W, HALF_W = 1280, 630


def esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))


def r1(v: float) -> str:
    s = f"{v:.1f}"
    return s[:-2] if s.endswith(".0") else s


def fmt(n: int) -> str:
    return f"{n:,}"


def compact(n: int) -> str:
    if n >= 10000:
        return f"{n / 1000:.0f}k"
    if n >= 1000:
        return f"{n / 1000:.1f}k".replace(".0k", "k")
    return str(n)


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def hexc(c):
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(v))) for v in c)


def mix(a, b, t):
    ca, cb = rgb(a), rgb(b)
    return hexc([ca[i] + (cb[i] - ca[i]) * t for i in range(3)])


def lum(h):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb(h)
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def on_cream(h):
    """Brand colour readable on a cream ball: darken very light colours."""
    h = "#" + h.lstrip("#")
    while lum(h) > 0.32:
        h = mix(h, "#000000", 0.18)
    return h


def ddate(d: dt.date, year=True) -> str:
    return f"{d:%b} {d.day}, {d.year}" if year else f"{d:%b} {d.day}"


# ───────────────────────────────────────────────────────────────────── fonts ──
class Font:
    def __init__(self, key, file):
        self.key, self.file = key, HERE / "fonts" / file
        self.tt = TTFont(self.file)
        self.cmap = self.tt.getBestCmap()
        self.hmtx = self.tt["hmtx"].metrics
        self.upm = self.tt["head"].unitsPerEm

    def width(self, s: str, size: float, ls: float = 0) -> float:
        total = 0
        for ch in s:
            g = self.cmap.get(ord(ch))
            if g is None:
                raise ValueError(f"glyph {ch!r} (U+{ord(ch):04X}) missing from {self.key}")
            total += self.hmtx[g][0]
        return total * size / self.upm + ls * len(s)

    def subset_b64(self, chars) -> str:
        opts = ftsubset.Options()
        opts.flavor = "woff"
        opts.layout_features = []      # no kerning: rendering then matches hmtx exactly
        opts.name_IDs = []
        opts.hinting = False
        opts.notdef_outline = True
        f = TTFont(self.file)
        sub = ftsubset.Subsetter(opts)
        sub.populate(unicodes=sorted({ord(c) for c in chars} | {32}))
        sub.subset(f)
        f.flavor = "woff"
        buf = io.BytesIO()
        f.save(buf)
        return base64.b64encode(buf.getvalue()).decode()

    def ttf_bytes(self) -> bytes:
        f = TTFont(self.file)
        f.flavor = None
        buf = io.BytesIO()
        f.save(buf)
        return buf.getvalue()


FONTS = {
    "B5": Font("B5", "bricolage-grotesque-latin-500-normal.woff"),
    "B7": Font("B7", "bricolage-grotesque-latin-700-normal.woff"),
    "B8": Font("B8", "bricolage-grotesque-latin-800-normal.woff"),
    "FM": Font("FM", "fragment-mono-latin-400-normal.woff"),
}
ICONS = {k: v for k, v in json.loads((HERE / "icons.json").read_text()).items() if not k.startswith("_")}


def wrap(s, font, size, maxw, max_lines=99):
    words, lines, cur = s.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if FONTS[font].width(t, size) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while FONTS[font].width(lines[-1] + "…", size) > maxw:
            lines[-1] = lines[-1].rsplit(" ", 1)[0]
        lines[-1] += "…"
    return lines


# ────────────────────────────────────────────────────────────────────── card ──
REDUCED = ("@media (prefers-reduced-motion: reduce){*{animation:none!important;transition:none!important}"
           ".smil{display:none}.still{display:inline}%s}")


class Card:
    def __init__(self, name, w, h, title, frame=True):
        self.name, self.w, self.h, self.title, self.frame = name, w, h, title, frame
        self.chars = {k: set() for k in FONTS}
        self.css, self.anim, self.reduced, self.defs, self.body = [], [], [], [], []
        self._icons = set()

    def use(self, font, s):
        self.chars[font].update(s)

    def width(self, s, font="B7", size=16, ls=0):
        return FONTS[font].width(s, size, ls)

    def text(self, x, y, s, font="B7", size=16, fill=TEXT, anchor="start", ls=0, cls="", attrs=""):
        FONTS[font].width(s, size)  # validates glyphs
        self.use(font, s)
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        l = f' letter-spacing="{r1(ls)}"' if ls else ""
        c = f' class="{cls}"' if cls else ""
        return (f'<text x="{r1(x)}" y="{r1(y)}" font-family="{font}" font-size="{r1(size)}" fill="{fill}"'
                f'{a}{l}{c}{(" " + attrs) if attrs else ""}>{esc(s)}</text>')

    def icon(self, slug):
        if slug not in self._icons:
            self._icons.add(slug)
            self.defs.append(f'<symbol id="i-{slug}" viewBox="0 0 24 24"><path d="{ICONS[slug]["path"]}"/></symbol>')
        return f"i-{slug}"

    def use_icon(self, slug, x, y, size, fill, attrs=""):
        iid = self.icon(slug)
        return (f'<use href="#{iid}" x="{r1(x)}" y="{r1(y)}" width="{r1(size)}" height="{r1(size)}" '
                f'fill="{fill}"{(" " + attrs) if attrs else ""}/>')

    def dual(self, smil, still):
        if STATIC:
            return still
        return f'<g class="smil">{smil}</g><g class="still">{still}</g>'

    def kf(self, name, frames):
        self.anim.append(f"@keyframes {name}{{{frames}}}")

    def sample_tag(self, on=True, x=None, y=24):
        if not on:
            return ""
        label = "SAMPLE DATA"
        w = self.width(label, "FM", 10, 1.2) + 16
        x = (self.w - 22 - w) if x is None else x
        return (f'<g><rect x="{r1(x)}" y="{y}" width="{r1(w)}" height="20" rx="10" fill="none" '
                f'stroke="{BUTTER}" stroke-opacity=".6"/>'
                + self.text(x + 8, y + 14, label, "FM", 10, BUTTER, ls=1.2) + "</g>")

    def render(self):
        faces = []
        for k, chars in self.chars.items():
            if chars:
                faces.append(f"@font-face{{font-family:{k};src:url(data:font/woff;base64,"
                             f"{FONTS[k].subset_b64(chars)}) format('woff')}}")
        css = "".join(faces) + "text{font-kerning:none;font-variant-ligatures:none;white-space:pre}" + "".join(self.css)
        if STATIC:
            css += "".join(self.reduced)
        else:
            css += "".join(self.anim) + ".still{display:none}" + (REDUCED % "".join(self.reduced))
        frame = (f'<rect x=".5" y=".5" width="{self.w - 1}" height="{self.h - 1}" rx="18" fill="{BG}" '
                 f'stroke="{BORDER}"/>') if self.frame else ""
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
               f'viewBox="0 0 {self.w} {self.h}" role="img" aria-labelledby="title">'
               f'<title id="title">{esc(self.title)}</title><style>{css}</style>'
               f'<defs>{"".join(self.defs)}</defs>{frame}{"".join(self.body)}</svg>')
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"{self.name}.svg").write_text(svg, encoding="utf-8")
        print(f"  {self.name}.svg  {len(svg) / 1024:.0f} KB")
        return svg


# ────────────────────────────────────────────────────────────────────── data ──
def http(url, data=None, headers=None, timeout=30) -> bytes:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "profile-cards", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def gql(query, variables):
    body = json.dumps({"query": query, "variables": variables}).encode()
    res = json.loads(http("https://api.github.com/graphql", body,
                          {"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"}))
    if res.get("errors"):
        raise RuntimeError(res["errors"])
    return res["data"]


Q_USER = """query($login:String!,$after:String){user(login:$login){name login createdAt
followers{totalCount} pullRequests{totalCount} issues{totalCount}
repositoriesContributedTo(first:1,contributionTypes:[COMMIT,ISSUE,PULL_REQUEST,REPOSITORY]){totalCount}
contributionsCollection{contributionYears}
repositories(first:100,after:$after,ownerAffiliations:OWNER,isFork:false){totalCount pageInfo{hasNextPage endCursor}
nodes{stargazerCount languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}}}"""


def fetch_github(login):
    u = gql(Q_USER, {"login": login, "after": None})["user"]
    repos, info = list(u["repositories"]["nodes"]), u["repositories"]["pageInfo"]
    while info["hasNextPage"]:
        page = gql(Q_USER, {"login": login, "after": info["endCursor"]})["user"]["repositories"]
        repos += page["nodes"]
        info = page["pageInfo"]
    years = sorted(u["contributionsCollection"]["contributionYears"])
    parts = [f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z")'
             '{totalCommitContributions restrictedContributionsCount '
             'contributionCalendar{weeks{contributionDays{date contributionCount}}}}' for y in years]
    yd = gql("query($login:String!){user(login:$login){" + " ".join(parts) + "}}", {"login": login})["user"]
    days, commits = {}, 0
    for y in years:
        c = yd[f"y{y}"]
        commits += c["totalCommitContributions"] + c["restrictedContributionsCount"]
        for w in c["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[dt.date.fromisoformat(d["date"])] = d["contributionCount"]
    langs = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    created = dt.datetime.fromisoformat(u["createdAt"].replace("Z", "+00:00")).date()
    return {
        "name": u["name"] or CONFIG["name"], "login": u["login"],
        "followers": u["followers"]["totalCount"], "prs": u["pullRequests"]["totalCount"],
        "issues": u["issues"]["totalCount"], "contributed": u["repositoriesContributedTo"]["totalCount"],
        "repos": u["repositories"]["totalCount"], "stars": sum(r["stargazerCount"] for r in repos),
        "commits": commits, "created": created, "days": days,
        "langs": sorted(langs.items(), key=lambda kv: -kv[1]),
    }


def sample_github():
    rnd, today = random.Random(7), dt.date.today()
    days, d, mood = {}, dt.date(2019, 6, 3), 0.5
    while d <= today:
        mood = min(0.97, max(0.45, mood + rnd.uniform(-0.06, 0.06)))
        p = mood * (1.0 if d.weekday() < 5 else 0.6)
        days[d] = 0 if rnd.random() > p else rnd.choice([1, 1, 2, 2, 3, 3, 4, 5, 6, 8, 11, 14])
        d += dt.timedelta(days=1)
    for i in range(14):  # a live streak
        days[today - dt.timedelta(days=i)] = max(1, days[today - dt.timedelta(days=i)])
    return {
        "name": CONFIG["name"], "login": CONFIG["login"], "followers": 64, "prs": 186, "issues": 41,
        "contributed": 23, "repos": 38, "stars": 112, "commits": sum(days.values()) - 300,
        "created": dt.date(2019, 5, 20), "days": days,
        "langs": [("TypeScript", 3_900_000), ("JavaScript", 3_100_000), ("SCSS", 1_150_000),
                  ("HTML", 820_000), ("PHP", 560_000), ("Python", 260_000), ("Shell", 90_000)],
    }


def fetch_achievements(login):
    html = http(f"https://github.com/{login}?tab=achievements").decode("utf-8", "replace")
    names = []
    for m in re.finditer(r'alt="Achievement: ([^"]+)"', html):
        if m.group(1) not in [n for n, _ in names]:
            nxt = html.find('alt="Achievement:', m.end())
            seg = html[m.end(): nxt if nxt > 0 else m.end() + 4000]
            t = re.search(r"achievement-tier-label[^>]*>\s*x(\d)", seg)
            names.append((m.group(1), int(t.group(1)) if t else 1))
    if not names:
        raise RuntimeError("no achievements found")
    return names


SAMPLE_ACH = [("Arctic Code Vault Contributor", 1), ("Pull Shark", 2), ("Quickdraw", 1), ("YOLO", 1),
              ("Pair Extraordinaire", 1), ("Starstruck", 1)]


def fallback_avatar():
    img = Image.new("RGB", (320, 320))
    px = img.load()
    a, b = rgb(TANGERINE), rgb(BLUSH)
    for y in range(320):
        for x in range(320):
            t = (x + y) / 640
            px[x, y] = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(io.BytesIO(FONTS["B8"].ttf_bytes()), 150)
    d.text((160, 168), "JV", font=f, fill=INK, anchor="mm")
    return img


def build_data():
    data, notes = None, []
    if TOKEN:
        try:
            data = fetch_github(CONFIG["login"])
            data["sample"] = False
        except Exception as e:  # noqa: BLE001
            notes.append(f"GraphQL failed: {e}")
    else:
        notes.append("no GITHUB_TOKEN")
    if data is None:
        data = sample_github()
        data["sample"] = True
    try:
        data["ach"], data["ach_sample"] = fetch_achievements(CONFIG["login"]), False
    except Exception as e:  # noqa: BLE001
        notes.append(f"achievements failed: {e}")
        data["ach"], data["ach_sample"] = SAMPLE_ACH, True
    try:
        data["avatar"] = Image.open(io.BytesIO(http(
            f"https://avatars.githubusercontent.com/{CONFIG['login']}?s=320"))).convert("RGB")
        data["avatar_sample"] = False
    except Exception as e:  # noqa: BLE001
        notes.append(f"avatar failed: {e}")
        data["avatar"], data["avatar_sample"] = fallback_avatar(), True
    for n in notes:
        print("  ! " + n.splitlines()[0][:160], file=sys.stderr)

    today = dt.date.today()
    days = {d: c for d, c in data["days"].items() if d <= today}
    data["days"], data["today"] = days, today
    data["year_total"] = sum(c for d, c in days.items() if (today - d).days < 365)
    data["total"] = sum(days.values())
    data["first_day"] = min((d for d, c in days.items() if c), default=today)
    data["years"] = max(1, (today - data["created"]).days // 365)
    longest, run, run_start, best = 0, 0, today, (today, today)
    for d in sorted(days):
        if days[d]:
            run_start = d if run == 0 else run_start
            run += 1
            if run > longest:
                longest, best = run, (run_start, d)
        else:
            run = 0
    d = today if days.get(today) else today - dt.timedelta(days=1)
    cur, cur_end = 0, d
    while days.get(d):
        cur += 1
        d -= dt.timedelta(days=1)
    data["streak"] = {"cur": cur, "cur_range": (d + dt.timedelta(days=1), cur_end),
                      "long": longest, "long_range": best}
    start = today - dt.timedelta(days=(today.weekday() + 1) % 7) - dt.timedelta(weeks=52)
    data["grid"] = [[start + dt.timedelta(days=c * 7 + r) for r in range(7)] for c in range(53)]
    data["weekly"] = [sum(days.get(today - dt.timedelta(days=w * 7 + i), 0) for i in range(7))
                      for w in range(51, -1, -1)]
    data["rank"] = rank_of(data)
    return data


def rank_of(d):
    def exp_cdf(x):
        return 1 - 2 ** -x

    def log_cdf(x):
        return x / (1 + x)
    parts = [(2, exp_cdf(d["commits"] / 250)), (3, exp_cdf(d["prs"] / 50)), (1, exp_cdf(d["issues"] / 25)),
             (4, log_cdf(d["stars"] / 50)), (1, log_cdf(d["followers"] / 10))]
    pct = (1 - sum(w * v for w, v in parts) / sum(w for w, _ in parts)) * 100
    for cut, lvl in [(1, "S"), (12.5, "A+"), (25, "A"), (37.5, "A-"), (50, "B+")]:
        if pct <= cut:
            return lvl, pct
    return "B", pct


def heat_levels(values):
    nz = sorted(v for v in values if v)
    if not nz:
        return lambda v: 0
    qs = [nz[min(len(nz) - 1, int(len(nz) * q))] for q in (0.2, 0.45, 0.7, 0.9)]
    return lambda v: 0 if not v else 1 + sum(v > q for q in qs)


def photo_b64(img, size, quality=86):
    w, h = img.size
    s = min(w, h)
    im = img.crop(((w - s) // 2, (h - s) // 2, (w + s) // 2, (h + s) // 2)).resize((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


# ───────────────────────────────────────────────────────────────── helpers ──
def rrect(x, y, w, h, tl=16, tr=16, br=16, bl=16):
    return (f"M{r1(x + tl)} {r1(y)}H{r1(x + w - tr)}Q{r1(x + w)} {r1(y)} {r1(x + w)} {r1(y + tr)}"
            f"V{r1(y + h - br)}Q{r1(x + w)} {r1(y + h)} {r1(x + w - br)} {r1(y + h)}"
            f"H{r1(x + bl)}Q{r1(x)} {r1(y + h)} {r1(x)} {r1(y + h - bl)}V{r1(y + tl)}Q{r1(x)} {r1(y)} {r1(x + tl)} {r1(y)}Z")


def pts(points):
    return " ".join(f"{r1(x)},{r1(y)}" for x, y in points)


def card_title(c, title, sub, x=40, y=56, size=28):
    return (c.text(x, y, title, "B7", size) + c.text(x, y + 26, sub, "FM", 13, MUTED))


# ──────────────────────────────────────────────────────────── 1. header ──
def card_header(D):
    c = Card("header", FULL_W, 440, f"{D['name']} · GitHub profile header")
    CX, CY, R = 250, 220, 96
    av = D["avatar"]
    w, h = av.size
    s = min(w, h)
    sq = av.crop(((w - s) // 2, (h - s) // 2, (w + s) // 2, (h + s) // 2))
    N = 24
    small = sq.resize((N, N), Image.BOX)
    ts = 2 * R / N
    rnd = random.Random(3)
    tiles = []
    for j in range(N):
        for i in range(N):
            x, y = CX - R + i * ts, CY - R + j * ts
            mx, my = x + ts / 2 - CX, y + ts / 2 - CY
            if mx * mx + my * my > R * R:
                continue
            ang = math.atan2(my, mx) + rnd.uniform(-0.7, 0.7)
            dist = rnd.uniform(150, 330)
            delay = math.hypot(mx, my) / R * 0.7 + rnd.uniform(0, 0.15)
            tiles.append(
                f'<rect class="tl" x="{r1(x)}" y="{r1(y)}" width="{r1(ts + .5)}" height="{r1(ts + .5)}" '
                f'fill="{hexc(small.getpixel((i, j)))}" style="--dx:{r1(math.cos(ang) * dist)}px;'
                f'--dy:{r1(math.sin(ang) * dist)}px;--r:{rnd.randint(-220, 220)}deg;animation-delay:{delay:.2f}s"/>')
    c.ntiles = len(tiles)
    photo = photo_b64(sq, 200)
    c.defs.append(
        f'<clipPath id="av"><circle cx="{CX}" cy="{CY}" r="{R}"/></clipPath>'
        f'<linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{TANGERINE}"/>'
        f'<stop offset=".5" stop-color="{BUTTER}"/><stop offset="1" stop-color="{SAGE}"/></linearGradient>'
        f'<linearGradient id="scan" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
        f'<stop offset=".7" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/>'
        f'</linearGradient>')
    c.css.append(f".tl{{transform-box:fill-box;transform-origin:center}}.scan{{opacity:0}}"
                 f".spin{{transform-origin:{CX}px {CY}px}}")
    c.anim.append(
        ".tl{animation:tile 14s cubic-bezier(.2,.8,.2,1) infinite both}"
        ".ph{animation:ph 14s ease-in-out infinite both}.scan{animation:scan 14s linear infinite}"
        ".ring{animation:spin 9s linear infinite}.orb{animation:spin 60s linear infinite}"
        ".cr{animation:spin 60s linear infinite reverse}.hb{animation:hb 14s ease-out infinite both}"
        ".pulse{animation:pulse 1.6s ease-out infinite}.cur{animation:blink 1s steps(1) infinite}"
        ".up{animation:up .9s cubic-bezier(.2,.8,.2,1) both}")
    c.kf("tile", "0%{transform:translate(var(--dx),var(--dy)) rotate(var(--r)) scale(.3);opacity:0}"
         "16%,78%{transform:none;opacity:1}"
         "92%,100%{transform:translate(var(--dx),var(--dy)) rotate(var(--r)) scale(.3);opacity:0}")
    c.kf("ph", "0%,24%{opacity:0}34%,72%{opacity:1}80%,100%{opacity:0}")
    c.kf("scan", f"0%,38%{{transform:translateY(0);opacity:0}}40%{{opacity:1}}"
         f"54%{{transform:translateY({2 * R + 40}px);opacity:1}}56%,100%{{transform:translateY({2 * R + 40}px);opacity:0}}")
    c.kf("spin", "to{transform:rotate(360deg)}")
    c.kf("hb", "0%,6%{stroke-dashoffset:var(--L)}18%,80%{stroke-dashoffset:0}92%,100%{stroke-dashoffset:var(--L)}")
    c.kf("pulse", "0%{transform:scale(1);opacity:.8}100%{transform:scale(2.6);opacity:0}")
    c.kf("blink", "0%{opacity:1}50%{opacity:0}")
    c.kf("up", "from{transform:translateY(14px);opacity:0}")

    b = c.body
    # halo of weekly contributions
    wk = D["weekly"]
    lvl = heat_levels(wk)
    mx = max(wk) or 1
    for i, v in enumerate(wk):
        a = math.radians(-90 + i * 360 / len(wk))
        L = 5 + 24 * math.sqrt(v / mx)
        x1, y1 = CX + 114 * math.cos(a), CY + 114 * math.sin(a)
        x2, y2 = CX + (114 + L) * math.cos(a), CY + (114 + L) * math.sin(a)
        col = HEAT[max(1, lvl(v))] if v else "#2A2D33"
        b.append(f'<line class="hb" x1="{r1(x1)}" y1="{r1(y1)}" x2="{r1(x2)}" y2="{r1(y2)}" stroke="{col}" '
                 f'stroke-width="4" stroke-linecap="round" stroke-dasharray="{r1(L + 1)} {r1(L + 1)}" '
                 f'style="--L:{r1(L + 1)}px;animation-delay:{i * 0.02:.2f}s"/>')
    # orbit
    b.append(f'<circle cx="{CX}" cy="{CY}" r="178" fill="none" stroke="#33363C" stroke-dasharray="3 7"/>')
    orbit = []
    for k, slug in enumerate(CONFIG["orbit"]):
        a = math.radians(-90 + k * 360 / len(CONFIG["orbit"]))
        x, y = CX + 178 * math.cos(a), CY + 178 * math.sin(a)
        orbit.append(f'<g transform="translate({r1(x)} {r1(y)})"><g class="cr">'
                     f'<circle r="19" fill="#16181B" stroke="{BORDER}"/>'
                     + c.use_icon(slug, -10, -10, 20, TEXT) + "</g></g>")
    b.append(f'<g class="spin orb">{"".join(orbit)}</g>')
    # avatar
    b.append(f'<circle cx="{CX}" cy="{CY}" r="{R + 1}" fill="#16181B"/>')
    b.append("".join(tiles))
    b.append(f'<image class="ph" href="{photo}" x="{CX - R}" y="{CY - R}" width="{2 * R}" height="{2 * R}" '
             f'clip-path="url(#av)" preserveAspectRatio="xMidYMid slice"/>')
    b.append(f'<g clip-path="url(#av)"><rect class="scan" x="{CX - R}" y="{CY - R - 40}" width="{2 * R}" '
             f'height="40" fill="url(#scan)"/></g>')
    b.append(f'<circle cx="{CX}" cy="{CY}" r="100" fill="none" stroke="#16181B" stroke-width="8"/>')
    b.append(f'<circle class="spin ring" cx="{CX}" cy="{CY}" r="100" fill="none" stroke="url(#ring)" '
             f'stroke-width="7" stroke-linecap="round" stroke-dasharray="500 128"/>')
    # status bubble
    st = CONFIG["status"]
    sw = c.width(st, "FM", 12) + 40
    sx, sy = CX + 50, CY + 70
    b.append(f'<g><rect x="{sx}" y="{sy}" width="{r1(sw)}" height="28" rx="14" fill="#16181B" stroke="{BORDER}"/>'
             f'<circle cx="{sx + 16}" cy="{sy + 14}" r="4" fill="{SAGE}"/>'
             f'<circle class="pulse" cx="{sx + 16}" cy="{sy + 14}" r="4" fill="none" stroke="{SAGE}" '
             f'style="transform-origin:{sx + 16}px {sy + 14}px"/>'
             + c.text(sx + 28, sy + 18, st, "FM", 12, TEXT) + "</g>")

    # right column
    x0 = 500
    p1, p2 = "~/github", " $ "
    b.append(c.text(x0, 86, p1, "FM", 17, SAGE) + c.text(x0 + c.width(p1, "FM", 17), 86, p2, "FM", 17, MUTED)
             + c.text(x0 + c.width(p1 + p2, "FM", 17), 86, "whoami", "FM", 17, TEXT))
    b.append(c.text(x0 - 3, 162, D["name"], "B8", 70, TEXT))
    # typewriter
    pre = "> "
    b.append(c.text(x0, 212, pre, "FM", 22, TANGERINE))
    tx = x0 + c.width(pre, "FM", 22)
    roles = CONFIG["roles"]
    maxw = max(c.width(r, "FM", 22) for r in roles)
    c.defs.append(f'<clipPath id="tw"><rect x="{r1(tx - 2)}" y="188" width="{r1(maxw + 30)}" height="34"/></clipPath>')
    groups = []
    n = len(roles)
    slot = 100 / n
    for i, role in enumerate(roles):
        rw = c.width(role, "FM", 22)
        s0 = i * slot
        steps = len(role)
        if i == 0:
            g = f"0%,{slot - .1:.2f}%{{opacity:1}}{slot:.2f}%,100%{{opacity:0}}"
        else:
            g = (f"0%,{s0 - .1:.2f}%{{opacity:0}}{s0:.2f}%,{s0 + slot - .1:.2f}%{{opacity:1}}"
                 f"{s0 + slot:.2f}%,100%{{opacity:0}}")
        c.kf(f"g{i}", g)
        c.kf(f"c{i}", f"0%,{s0:.2f}%{{transform:translateX(0);animation-timing-function:steps({steps},end)}}"
                      f"{s0 + slot * .44:.2f}%{{transform:translateX({r1(rw)}px)}}"
                      f"{s0 + slot * .78:.2f}%{{transform:translateX({r1(rw)}px);animation-timing-function:steps({steps},end)}}"
                      f"{s0 + slot * .94:.2f}%,100%{{transform:translateX(0)}}")
        c.css.append(f".g{i}{{opacity:{1 if i == 0 else 0}}}.c{i}{{transform:translateX({r1(rw) if i == 0 else 0}px)}}")
        c.anim.append(f".g{i}{{animation:g{i} 16s linear infinite}}.c{i}{{animation:c{i} 16s linear infinite}}")
        groups.append(f'<g class="g{i}">' + c.text(tx, 212, role, "FM", 22, TEXT)
                      + f'<g class="c{i}"><rect x="{r1(tx)}" y="188" width="{r1(maxw + 30)}" height="34" fill="{BG}"/>'
                      f'<rect class="cur" x="{r1(tx + 1)}" y="193" width="12" height="24" fill="{TANGERINE}"/></g></g>')
    b.append(f'<g clip-path="url(#tw)">{"".join(groups)}</g>')
    # info lines
    icons = [
        f'<path d="M8 1.5a5 5 0 0 1 5 5c0 3.6-5 8.5-5 8.5S3 10.1 3 6.5a5 5 0 0 1 5-5z" fill="none" stroke="{TANGERINE}" '
        f'stroke-width="1.6"/><circle cx="8" cy="6.5" r="1.8" fill="{TANGERINE}"/>',
        f'<path d="M1 6l7-3.5L15 6 8 9.5zM4 7.6V11c0 1 1.8 2 4 2s4-1 4-2V7.6" fill="none" stroke="{BUTTER}" '
        f'stroke-width="1.6" stroke-linejoin="round"/>',
        f'<path d="M2 3h4.5A1.5 1.5 0 0 1 8 4.5V14a1.5 1.5 0 0 0-1.5-1.5H2zM14 3H9.5A1.5 1.5 0 0 0 8 4.5V14a1.5 1.5 0 '
        f'0 1 1.5-1.5H14z" fill="none" stroke="{SAGE}" stroke-width="1.6" stroke-linejoin="round"/>',
    ]
    lines = [CONFIG["location"], CONFIG["college"], "learning  " + CONFIG["learning"]]
    for k, (ic, ln) in enumerate(zip(icons, lines)):
        y = 262 + k * 30
        b.append(f'<g class="up" style="animation-delay:{.2 + k * .12:.2f}s">'
                 f'<g transform="translate({x0} {y - 13})">{ic}</g>' + c.text(x0 + 28, y, ln, "FM", 15, MUTED) + "</g>")
    # stats
    stats = [(D["followers"], "followers"), (D["stars"], "stars earned"), (D["repos"], "repositories"),
             (D["year_total"], "contributions · 1y")]
    for k, (v, lab) in enumerate(stats):
        x = x0 + k * 182
        if k:
            b.append(f'<line x1="{x - 24}" y1="362" x2="{x - 24}" y2="410" stroke="{BORDER}"/>')
        b.append(f'<g class="up" style="animation-delay:{.5 + k * .1:.2f}s">'
                 + c.text(x, 392, fmt(v), "B7", 34, [TANGERINE, BUTTER, SAGE, BLUSH][k])
                 + c.text(x, 414, lab, "FM", 12, MUTED) + "</g>")
    b.append(c.text(1240, 48, CONFIG["site"], "FM", 13, MUTED, anchor="end"))
    if D["sample"] or D["avatar_sample"]:
        b.append(c.sample_tag(True, y=60))
    return c


# ──────────────────────────────────────────────────────────── 2. about ──
def card_about(D):
    msgs = CONFIG["about"]
    size, lh, padx, maxw = 17, 24, 18, 620
    y = 112
    lay = []
    for kind, txt in msgs:
        lines = wrap(txt, "B5", size, maxw)
        bw = max(FONTS["B5"].width(l, size) for l in lines) + 2 * padx
        bh = lh * len(lines) + 20
        lay.append((kind, lines, bw, bh, y))
        y += bh + 14
    H = y + 22
    c = Card("about", FULL_W, H, "About me, as a chat")
    photo = photo_b64(D["avatar"], 96)
    c.defs.append('<clipPath id="ma"><circle cx="56" cy="44" r="22"/></clipPath>')
    b = c.body
    b.append(f'<path d="{rrect(1, 1, FULL_W - 2, 83, 17, 17, 0, 0)}" fill="#141518"/>'
             f'<line x1="1" y1="84" x2="{FULL_W - 1}" y2="84" stroke="{BORDER}"/>')
    b.append(f'<image href="{photo}" x="34" y="22" width="44" height="44" clip-path="url(#ma)"/>'
             f'<circle cx="73" cy="61" r="6" fill="{SAGE}" stroke="#141518" stroke-width="3"/>')
    b.append(c.text(92, 40, D["name"], "B7", 19) + c.text(92, 63, "online · usually replies in a commit", "FM", 13, MUTED))
    b.append(c.text(1240, 49, "ABOUT ME", "FM", 12, TANGERINE, anchor="end", ls=2.5))
    c.css.append(".bb{transform-box:fill-box}.ql{transform-origin:left bottom}.ar{transform-origin:right bottom}"
                 ".ty{opacity:0}.dt{transform-box:fill-box;transform-origin:center}")
    c.anim.append(".dt{animation:dot .9s ease-in-out infinite}")
    c.kf("dot", "0%,60%,100%{transform:translateY(0);opacity:.45}30%{transform:translateY(-5px);opacity:1}")
    T = 22.0
    for i, (kind, lines, bw, bh, by) in enumerate(lay):
        t0 = 0.5 + i * 2.1
        s, p = t0 / T * 100, (t0 + 1.0) / T * 100
        c.kf(f"b{i}", f"0%,{p:.2f}%{{opacity:0;transform:translateY(10px) scale(.9)}}"
                      f"{p + 2:.2f}%,93.6%{{opacity:1;transform:none}}97.3%,100%{{opacity:0;transform:none}}")
        c.kf(f"t{i}", f"0%,{s:.2f}%{{opacity:0}}{s + .8:.2f}%,{p - .3:.2f}%{{opacity:1}}{p:.2f}%,100%{{opacity:0}}")
        c.anim.append(f".b{i}{{animation:b{i} {T:g}s ease-out infinite both}}.t{i}{{animation:t{i} {T:g}s linear infinite}}")
        left = kind == "q"
        x = 40 if left else FULL_W - 40 - bw
        fill, tcol = ("#202226", TEXT) if left else (TANGERINE, INK)
        path = rrect(x, by, bw, bh, 18, 18, 18, 5) if left else rrect(x, by, bw, bh, 18, 18, 5, 18)
        txt = "".join(c.text(x + padx, by + 29 + k * lh, l, "B5", size, tcol) for k, l in enumerate(lines))
        b.append(f'<g class="bb b{i} {"ql" if left else "ar"}"><path d="{path}" fill="{fill}"/>{txt}</g>')
        tw = 70
        tx = 40 if left else FULL_W - 40 - tw
        dots = "".join(f'<circle class="dt" cx="{tx + 19 + k * 16}" cy="{by + 20}" r="4" '
                       f'fill="{MUTED if left else INK}" style="animation-delay:{k * .15:.2f}s"/>' for k in range(3))
        tp = rrect(tx, by, tw, 40, 18, 18, 18, 5) if left else rrect(tx, by, tw, 40, 18, 18, 5, 18)
        b.append(f'<g class="ty t{i}"><path d="{tp}" fill="{"#202226" if left else TANGERINE}"/>{dots}</g>')
    return c


# ──────────────────────────────────────────────────────── 3. tech stack ──
def card_tech(D):
    H = 456
    c = Card("tech", FULL_W, H, "Tech stack: 36 tools on three spinning rings")
    c.body.append(card_title(c, "Tech Stack", f"{sum(len(r[2]) for r in CONFIG['rings'])} tools · three orbits, "
                                               "always spinning"))
    c.defs.append(
        '<radialGradient id="bG" cx=".38" cy=".32" r=".78"><stop offset="0" stop-color="#FFFFFF"/>'
        '<stop offset=".45" stop-color="#F3EEE6"/><stop offset="1" stop-color="#B7AD9E"/></radialGradient>'
        '<radialGradient id="bR" cx=".5" cy=".5" r=".5"><stop offset=".7" stop-color="#3A2E22" stop-opacity="0"/>'
        '<stop offset="1" stop-color="#3A2E22" stop-opacity=".4"/></radialGradient>'
        '<radialGradient id="hub" cx=".4" cy=".35" r=".7"><stop offset="0" stop-color="#34373D"/>'
        '<stop offset="1" stop-color="#121316"/></radialGradient>'
        '<g id="ball"><ellipse cx="0" cy="28" rx="15" ry="3.5" fill="#000" opacity=".5"/>'
        '<circle r="22" fill="url(#bG)"/><circle r="22" fill="url(#bR)"/></g>'
        '<g id="gloss"><ellipse cx="-7" cy="-11" rx="8" ry="4.2" fill="#fff" opacity=".6" '
        'transform="rotate(-28 -7 -11)"/></g>')
    rx, ry, S, DUR = 168, 80, 60, 36
    hubs = ["UI", "API", "DX"]
    for ri, (title, col, slugs) in enumerate(CONFIG["rings"]):
        cx, cy = 220 + ri * 420, 284
        tilt = math.radians([-9, 9, -9][ri])
        direction = 1 if ri % 2 == 0 else -1
        ct, st = math.cos(tilt), math.sin(tilt)

        def at(th):
            lx, ly = rx * math.cos(th), ry * math.sin(th)
            dep = math.sin(th)
            return cx + lx * ct - ly * st, cy + lx * st + ly * ct, 0.66 + 0.56 * (dep + 1) / 2, 0.4 + 0.6 * (dep + 1) / 2

        n = len(slugs)
        anim_items, still_items = [], []
        samples = [at(direction * 2 * math.pi * j / S) for j in range(S + 1)]
        tv = ";".join(f"{r1(x)},{r1(y)}" for x, y, _, _ in samples)
        sv = ";".join(f"{s:.2f}" for _, _, s, _ in samples)
        ov = ";".join(f"{o:.2f}" for _, _, _, o in samples)
        for k, slug in enumerate(slugs):
            face = ('<use href="#ball"/>' + c.use_icon(slug, -11, -11, 22, on_cream(ICONS[slug]["hex"]))
                    + '<use href="#gloss"/>')
            begin = f"-{DUR * k / n:.2f}s"
            anim_items.append(
                f'<g><animateTransform attributeName="transform" type="translate" values="{tv}" dur="{DUR}s" '
                f'begin="{begin}" repeatCount="indefinite"/><animateTransform attributeName="transform" type="scale" '
                f'additive="sum" values="{sv}" dur="{DUR}s" begin="{begin}" repeatCount="indefinite"/>'
                f'<animate attributeName="opacity" values="{ov}" dur="{DUR}s" begin="{begin}" '
                f'repeatCount="indefinite"/>{face}</g>')
            x, y, s, o = at(direction * 2 * math.pi * k / n)
            still_items.append(f'<g transform="translate({r1(x)} {r1(y)}) scale({s:.2f})" opacity="{o:.2f}">{face}</g>')
        c.defs.append(f'<g id="ra{ri}">{"".join(anim_items)}</g><g id="rs{ri}">{"".join(still_items)}</g>')
        dx, dy, nx, ny = ct, st, -st, ct

        def half(sign):
            return pts([(cx - dx * 600, cy - dy * 600), (cx + dx * 600, cy + dy * 600),
                        (cx + dx * 600 + sign * nx * 400, cy + dy * 600 + sign * ny * 400),
                        (cx - dx * 600 + sign * nx * 400, cy - dy * 600 + sign * ny * 400)])
        c.defs.append(f'<clipPath id="bk{ri}"><polygon points="{half(-1)}"/></clipPath>'
                      f'<clipPath id="fr{ri}"><polygon points="{half(1)}"/></clipPath>')
        b = c.body
        b.append(c.text(cx, 146, title, "FM", 13, col, anchor="middle", ls=2.5))
        b.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" stroke="{col}" stroke-opacity=".35" '
                 f'stroke-dasharray="2 6" transform="rotate({[-9, 9, -9][ri]} {cx} {cy})"/>')
        back = (f'<use href="#ra{ri}" clip-path="url(#bk{ri})"/>', f'<use href="#rs{ri}" clip-path="url(#bk{ri})"/>')
        front = (f'<use href="#ra{ri}" clip-path="url(#fr{ri})"/>', f'<use href="#rs{ri}" clip-path="url(#fr{ri})"/>')
        b.append(c.dual(back[0], back[1]))
        b.append(f'<ellipse cx="{cx}" cy="{cy + 40}" rx="40" ry="7" fill="#000" opacity=".45"/>'
                 f'<circle cx="{cx}" cy="{cy}" r="32" fill="url(#hub)" stroke="{col}" stroke-opacity=".5"/>'
                 + c.text(cx, cy + 6, hubs[ri], "B8", 17, col, anchor="middle"))
        b.append(c.dual(front[0], front[1]))
    return c


# ───────────────────────────────────────────────── 4a. stats (half card) ──
def card_stats(D):
    H = 380
    c = Card("stats", HALF_W, H, "GitHub stats and rank")
    c.body.append(card_title(c, "GitHub Stats", "all time · log scale", 30, 48, 24))
    c.body.append(c.sample_tag(D["sample"]))
    metrics = [("commits", D["commits"], TANGERINE), ("PRs", D["prs"], BUTTER), ("issues", D["issues"], SAGE),
               ("stars", D["stars"], BLUSH), ("contrib", D["contributed"], "#E9DCC8")]
    by, a = 300, 24
    bb = a * math.tan(math.radians(30))
    mx = max(v for _, v, _ in metrics) or 1
    b = c.body
    x0, x1 = 42, 422
    b.append(f'<polygon points="{pts([(x0, by + bb + 10), (x0 + 30, by - bb - 10), (x1 + 30, by - bb - 10), (x1, by + bb + 10)])}" '
             f'fill="#15171A" stroke="{BORDER}"/>'
             f'<polygon points="{pts([(x0, by + bb + 10), (x1, by + bb + 10), (x1, by + bb + 16), (x0, by + bb + 16)])}" '
             f'fill="#0B0C0E" stroke="{BORDER}"/>')
    for k in range(1, 4):
        f = k / 4
        b.append(f'<line x1="{r1(x0 + 30 * f)}" y1="{r1(by + bb + 10 - (2 * bb + 20) * f)}" '
                 f'x2="{r1(x1 + 30 * f)}" y2="{r1(by + bb + 10 - (2 * bb + 20) * f)}" stroke="{BORDER}" '
                 f'stroke-dasharray="2 5"/>')
    c.css.append(".val{transform-box:fill-box;transform-origin:center bottom}")
    c.anim.append(".bar{animation:grow 9s cubic-bezier(.2,.8,.2,1) infinite both}"
                  ".val{animation:pop 9s ease-out infinite both}"
                  ".coin{animation:flip 6s ease-in-out infinite}.edge{animation:edge 6s ease-in-out infinite}"
                  ".csh{animation:csh 6s ease-in-out infinite}")
    c.kf("grow", "0%{transform:translateY(var(--h))}16%,84%{transform:translateY(0)}96%,100%{transform:translateY(var(--h))}")
    c.kf("pop", "0%,13%{transform:scale(0);opacity:0}19%{transform:scale(1.18);opacity:1}23%,84%{transform:scale(1);opacity:1}"
                "90%,100%{transform:scale(0);opacity:0}")
    for i, (lab, v, col) in enumerate(metrics):
        bx = 92 + i * 72
        h = 16 + 150 * math.log10(v + 1) / math.log10(mx + 1)
        W, E, S, N = (bx - a, by), (bx + a, by), (bx, by + bb), (bx, by - bb)

        def up(p, hh=h):
            return (p[0], p[1] - hh)
        c.defs.append(f'<clipPath id="cb{i}"><polygon points="{pts([(bx - a - 1, 0), (bx + a + 1, 0), (bx + a + 1, by), (bx, by + bb + .6), (bx - a - 1, by)])}"/></clipPath>')
        faces = (f'<polygon points="{pts([W, S, up(S), up(W)])}" fill="{col}"/>'
                 f'<polygon points="{pts([S, E, up(E), up(S)])}" fill="{mix(col, "#000000", .32)}"/>'
                 f'<polygon points="{pts([up(N), up(E), up(S), up(W)])}" fill="{mix(col, "#FFFFFF", .3)}"/>')
        d = f"animation-delay:{i * .15:.2f}s"
        b.append(f'<g clip-path="url(#cb{i})"><g class="bar" style="--h:{r1(h)}px;{d}">{faces}</g></g>')
        b.append(f'<g class="val" style="{d}">' + c.text(bx, by - bb - h - 9, compact(v), "B7", 17, TEXT, "middle") + "</g>")
        b.append(c.text(bx, by + bb + 38, lab, "FM", 11, MUTED, "middle"))
    # rank coin
    lvl, pct = D["rank"]
    cx, cy, R = 532, 178, 56
    c.defs.append('<radialGradient id="gold" cx=".35" cy=".3" r=".8"><stop offset="0" stop-color="#FFF4C8"/>'
                  '<stop offset=".45" stop-color="#FFD45C"/><stop offset="1" stop-color="#C98A1E"/></radialGradient>'
                  '<linearGradient id="edgeG" x1="0" x2="1"><stop offset="0" stop-color="#7A4A0E"/>'
                  '<stop offset=".5" stop-color="#E9B44A"/><stop offset="1" stop-color="#7A4A0E"/></linearGradient>')
    c.css.append(f".coin,.edge,.csh{{transform-origin:{cx}px {cy}px}}.edge{{opacity:0}}.csh{{transform-origin:{cx}px 264px}}")
    c.kf("flip", "0%,76%{transform:scaleX(1)}85%{transform:scaleX(.03)}94%,100%{transform:scaleX(1)}")
    c.kf("edge", "0%,79%{opacity:0}85%{opacity:1}91%,100%{opacity:0}")
    c.kf("csh", "0%,76%{transform:scaleX(1)}85%{transform:scaleX(.25)}94%,100%{transform:scaleX(1)}")
    b.append(f'<ellipse class="csh" cx="{cx}" cy="264" rx="44" ry="6" fill="#000" opacity=".55"/>')
    b.append(f'<g class="coin"><circle cx="{cx}" cy="{cy + 8}" r="{R}" fill="#8A5A12"/>'
             f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="url(#gold)"/>'
             f'<circle cx="{cx}" cy="{cy}" r="{R - 9}" fill="none" stroke="#B9801F" stroke-width="2"/>'
             f'<circle cx="{cx}" cy="{cy}" r="{R - 4}" fill="none" stroke="#FFF3C8" stroke-opacity=".45" '
             f'stroke-dasharray="1.5 5"/>'
             + c.text(cx + 1.5, cy + 16.5, lvl, "B8", 44, "#FFF6D6", "middle", attrs='opacity=".75"')
             + c.text(cx, cy + 15, lvl, "B8", 44, "#8A5A12", "middle") + "</g>")
    b.append(f'<rect class="edge" x="{cx - 6}" y="{cy - R}" width="12" height="{2 * R + 8}" rx="6" fill="url(#edgeG)"/>')
    b.append(c.text(cx, 314, "RANK", "FM", 11, MUTED, "middle", ls=2.5))
    b.append(c.text(cx, 340, f"top {max(1, round(pct))}%", "B7", 18, BUTTER, "middle"))
    return c


# ─────────────────────────────────────────────── 4b. languages (half card) ──
def card_langs(D):
    H = 380
    c = Card("languages", HALF_W, H, "Most used languages")
    c.body.append(card_title(c, "Most Used Languages", "by bytes · owned repos", 30, 48, 24))
    c.body.append(c.sample_tag(D["sample"]))
    langs = D["langs"][:]
    total = sum(v for _, v in langs) or 1
    top = langs[:6]
    rest = sum(v for _, v in langs[6:])
    if rest:
        top.append(("Other", rest))
    cx, cy, rx, ry, k_in, depth = 180, 222, 128, 74, 0.5, 24

    def P(th, k=1.0, dz=0.0):
        return (cx + rx * k * math.cos(th), cy + ry * k * math.sin(th) + dz)

    def arc(t0, t1, k, dz):
        n = max(3, int(abs(t1 - t0) * 28))
        return [P(t0 + (t1 - t0) * j / n, k, dz) for j in range(n + 1)]

    def cut(t0, t1, lo, hi):
        a_, b_ = max(t0, lo), min(t1, hi)
        return (a_, b_) if b_ - a_ > 1e-3 else None
    c.defs.append(f'<clipPath id="hole"><ellipse cx="{cx}" cy="{cy}" rx="{rx * k_in}" ry="{ry * k_in}"/></clipPath>')
    b = c.body
    b.append(f'<ellipse cx="{cx}" cy="{cy + depth + 16}" rx="{rx + 8}" ry="{ry * .45}" fill="#000" opacity=".45"/>')
    c.anim.append(".sl{animation:drop 1s cubic-bezier(.3,1.4,.5,1) both}.lift{animation:lift 5s ease-in-out 2s infinite}")
    c.kf("drop", "0%{transform:translateY(-60px);opacity:0}60%{opacity:1}100%{transform:none;opacity:1}")
    t = -math.pi / 2
    slices = []
    for i, (name, v) in enumerate(top):
        span = 2 * math.pi * v / total
        t0, t1 = t, t + span
        t = t1
        col = LANG_COLORS[i % len(LANG_COLORS)]
        wall = mix(col, "#000000", .38)
        parts = []
        for lo, hi in [(-math.pi / 2, 0), (math.pi, 1.5 * math.pi)]:
            seg = cut(t0, t1, lo, hi)
            if seg:
                parts.append(f'<polygon clip-path="url(#hole)" points="{pts(arc(*seg, k_in, 0) + arc(seg[1], seg[0], k_in, depth))}" '
                             f'fill="{mix(col, "#000000", .55)}"/>')
        seg = cut(t0, t1, 0, math.pi)
        if seg:
            parts.append(f'<polygon points="{pts(arc(*seg, 1, 0) + arc(seg[1], seg[0], 1, depth))}" fill="{wall}"/>')
        parts.append(f'<polygon points="{pts(arc(t0, t1, 1, 0) + arc(t1, t0, k_in, 0))}" fill="{col}" '
                     f'stroke="{BG}" stroke-width="1.5" stroke-linejoin="round"/>')
        inner = "".join(parts)
        if i == 0:
            mid = (t0 + t1) / 2
            c.kf("lift", f"0%,25%,100%{{transform:none}}45%,80%{{transform:translate({r1(math.cos(mid) * 8)}px,"
                         f"{r1(math.sin(mid) * 5 - 10)}px)}}")
            inner = f'<g class="lift">{inner}</g>'
        slices.append(f'<g class="sl" style="animation-delay:{.1 + i * .12:.2f}s">{inner}</g>')
    # draw back slices first so front walls overlap correctly
    order = sorted(range(len(slices)), key=lambda j: 0)
    b.extend(slices[j] for j in order)
    # legend
    lx, ly = 352, 112
    mxp = top[0][1] / total if top else 1
    for i, (name, v) in enumerate(top):
        y = ly + i * 36
        col = LANG_COLORS[i % len(LANG_COLORS)]
        p = v / total
        b.append(f'<g class="sl" style="animation-delay:{.3 + i * .08:.2f}s">'
                 f'<rect x="{lx}" y="{y - 11}" width="12" height="12" rx="3" fill="{col}"/>'
                 + c.text(lx + 22, y, name, "B5", 16, TEXT) + c.text(600, y, f"{p * 100:.1f}%", "FM", 13, MUTED, "end")
                 + f'<rect x="{lx + 22}" y="{y + 9}" width="{600 - lx - 22}" height="4" rx="2" fill="#1C1E22"/>'
                 f'<rect x="{lx + 22}" y="{y + 9}" width="{r1(max(3, (600 - lx - 22) * p / mxp))}" height="4" rx="2" '
                 f'fill="{col}"/></g>')
    return c


# ────────────────────────────────────────────────────────────── 5. streak ──
def flame(x, y, s=1.0):
    return (f'<g transform="translate({r1(x)} {r1(y)}) scale({s})"><g class="flame">'
            f'<path d="M0 -17C6 -9 12 -5 10 5C9 12 4 16 0 16C-4 16-9 12-10 5C-11-2-5-4-3-10C-2-6 0-5 0-5'
            f'C1-9-1-13 0-17Z" fill="{TANGERINE}"/><path d="M0-2C4 2 6 5 5 9C4 13 2 14 0 14C-2 14-4 13-5 9'
            f'C-5 6-2 4 0-2Z" fill="{BUTTER}"/><ellipse cx="0" cy="11" rx="2" ry="3" fill="#FFF6D6"/></g></g>')


def card_streak(D):
    H = 260
    c = Card("streak", FULL_W, H, "Contribution streaks")
    S = D["streak"]
    b = c.body
    b.append(c.sample_tag(D["sample"]))

    def rng(a, z):
        if a.year == z.year:
            return f"{ddate(a, False)} – {ddate(z, False)}, {z.year}" if a != z else ddate(a)
        return f"{ddate(a)} – {ddate(z)}"
    for x in (427, 853):
        b.append(f'<line x1="{x}" y1="48" x2="{x}" y2="212" stroke="{BORDER}"/>')
    c.anim.append(".up{animation:up .8s cubic-bezier(.2,.8,.2,1) both}.prog{animation:prog 1.6s .3s cubic-bezier(.3,.8,.3,1) both}"
                  ".flame{animation:fl 1.1s ease-in-out infinite}")
    c.kf("up", "from{transform:translateY(16px);opacity:0}")
    c.css.append(".flame{transform-box:fill-box;transform-origin:center bottom}")
    c.kf("fl", "0%,100%{transform:scale(1,1)}25%{transform:scale(1.07,.93)}50%{transform:scale(.94,1.08) skewX(3deg)}"
               "75%{transform:scale(1.03,.97) skewX(-2deg)}")
    b.append('<g class="up">' + c.text(213, 130, fmt(D["total"]), "B8", 54, TEXT, "middle")
             + c.text(213, 172, "Total Contributions", "B7", 18, TANGERINE, "middle")
             + c.text(213, 200, f"{ddate(D['first_day'])} – Present", "FM", 13, MUTED, "middle") + "</g>")
    cx, cy, R = 640, 110, 56
    C = 2 * math.pi * R
    ratio = max(0.04, min(1, S["cur"] / max(1, S["long"])))
    off = C * (1 - ratio)
    c.kf("prog", f"from{{stroke-dashoffset:{r1(C)}}}")
    b.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="#1C1E22" stroke-width="8"/>'
             f'<circle class="prog" cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="{TANGERINE}" stroke-width="8" '
             f'stroke-linecap="round" stroke-dasharray="{r1(C)}" stroke-dashoffset="{r1(off)}" '
             f'transform="rotate(-90 {cx} {cy})"/>'
             f'<circle cx="{cx}" cy="{cy - R}" r="17" fill="{BG}"/>' + flame(cx, cy - R - 1, 1.0))
    cur_txt = "no active streak" if not S["cur"] else rng(*S["cur_range"])
    b.append('<g class="up" style="animation-delay:.15s">' + c.text(cx, cy + 16, str(S["cur"]), "B8", 44, TEXT, "middle")
             + c.text(cx, 206, "Current Streak", "B7", 18, BUTTER, "middle")
             + c.text(cx, 232, cur_txt, "FM", 13, MUTED, "middle") + "</g>")
    b.append('<g class="up" style="animation-delay:.3s">' + c.text(1067, 130, str(S["long"]), "B8", 54, TEXT, "middle")
             + c.text(1067, 172, "Longest Streak", "B7", 18, SAGE, "middle")
             + c.text(1067, 200, rng(*S["long_range"]), "FM", 13, MUTED, "middle") + "</g>")
    return c


# ───────────────────────────────────────────────────── 6. contribution tetris ──
def card_tetris(D):
    H = 404
    c = Card("tetris", FULL_W, H, "Contribution Tetris: the last year of contributions")
    grid, days, today = D["grid"], D["days"], D["today"]
    vals = [days.get(d, 0) for col in grid for d in col if d <= today]
    lvl = heat_levels(vals)
    year_total = sum(vals)
    b = c.body
    b.append(card_title(c, "Contribution Tetris", f"{fmt(year_total)} contributions in the last year"))
    b.append(c.sample_tag(D["sample"]))
    cs, step = 15, 19
    x0, gy = 152, 196
    gw = 53 * step - 4
    # months
    last = -9
    for ci, col in enumerate(grid):
        d0 = col[0]
        if d0.day <= 7 and ci - last >= 3 and ci < 52:
            b.append(c.text(x0 + ci * step, gy - 12, f"{d0:%b}", "FM", 11, MUTED))
            last = ci
    for r, lab in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        b.append(c.text(x0 - 10, gy + r * step + 11, lab, "FM", 11, MUTED, "end"))
    # crane
    rx0, rx1, rail = x0 - 46, x0 + gw + 46, 124
    b.append(f'<g stroke="#2E3137" stroke-width="6" stroke-linecap="round">'
             f'<line x1="{rx0 + 6}" y1="{rail}" x2="{rx0 - 6}" y2="{gy + 7 * step + 4}"/>'
             f'<line x1="{rx1 - 6}" y1="{rail}" x2="{rx1 + 6}" y2="{gy + 7 * step + 4}"/></g>'
             f'<g stroke="#26292E" stroke-width="2"><line x1="{rx0 + 3}" y1="{rail + 40}" x2="{rx0 - 2}" y2="{rail + 90}"/>'
             f'<line x1="{rx1 - 3}" y1="{rail + 40}" x2="{rx1 + 2}" y2="{rail + 90}"/></g>'
             f'<rect x="{rx0 - 4}" y="{rail}" width="{rx1 - rx0 + 8}" height="7" rx="3" fill="#2E3137"/>'
             f'<line x1="{rx0}" y1="{rail + .5}" x2="{rx1}" y2="{rail + .5}" stroke="#4A4E55"/>')
    tx = x0 + cs / 2
    col_t = [0.3 + ci * 0.11 for ci in range(53)]
    T = 16.0
    xs = 52 * step
    c.kf("tr", f"0%,{col_t[0] / T * 100:.2f}%{{transform:translateX(0)}}{col_t[52] / T * 100:.2f}%,74%"
               f"{{transform:translateX({xs}px)}}92%,100%{{transform:translateX(0)}}")
    c.kf("bob", "0%,100%{transform:scaleY(1)}50%{transform:scaleY(1.35)}")
    c.kf("bobd", "0%,100%{transform:translateY(0)}50%{transform:translateY(13px)}")
    c.anim.append(f".trolley{{animation:tr {T:g}s linear infinite}}.cable{{animation:bob .44s ease-in-out infinite}}"
                  ".claw{animation:bobd .44s ease-in-out infinite}")
    c.css.append(".cable{transform-box:fill-box;transform-origin:center top}")
    b.append(f'<g class="trolley"><g transform="translate({r1(tx)} 0)">'
             f'<rect x="-20" y="{rail - 18}" width="40" height="15" rx="4" fill="{BUTTER}"/>'
             f'<rect x="-20" y="{rail - 18}" width="40" height="4" rx="2" fill="#FFF0B8"/>'
             f'<circle cx="-11" cy="{rail - 2}" r="4" fill="{TEXT}" stroke="{BG}" stroke-width="1.5"/>'
             f'<circle cx="11" cy="{rail - 2}" r="4" fill="{TEXT}" stroke="{BG}" stroke-width="1.5"/>'
             f'<line class="cable" x1="0" y1="{rail + 7}" x2="0" y2="{rail + 36}" stroke="{MUTED}" stroke-width="2"/>'
             f'<g class="claw"><path d="M-9 {rail + 46}V{rail + 38}H9V{rail + 46}" fill="none" stroke="{BUTTER}" '
             f'stroke-width="2.5" stroke-linejoin="round"/>'
             f'<rect x="-7.5" y="{rail + 41}" width="15" height="15" rx="3" fill="{TANGERINE}"/></g></g></g>')
    # cells
    cells, mask, best = [], [], (0, None, 0, 0)
    c.css.append(".cl{transform-box:fill-box;transform-origin:center}")
    for ci, col in enumerate(grid):
        p0 = col_t[ci] / T * 100
        pc = 74 + ci * 0.05
        c.kf(f"d{ci}", f"0%,{p0:.2f}%{{transform:translateY(var(--y));opacity:0}}{p0 + .5:.2f}%{{opacity:1}}"
                       f"{p0 + 2.6:.2f}%{{transform:translateY(0)}}{p0 + 3.3:.2f}%{{transform:translateY(-5px)}}"
                       f"{p0 + 4:.2f}%,{pc:.2f}%{{transform:none;opacity:1}}{pc + 2.4:.2f}%{{transform:scale(1.45);opacity:1}}"
                       f"{pc + 4.8:.2f}%,100%{{transform:scale(0);opacity:0}}")
        c.anim.append(f".k{ci}{{animation:d{ci} {T:g}s cubic-bezier(.45,0,.55,1) infinite both}}")
        for r, d in enumerate(col):
            if d > today:
                continue
            v = days.get(d, 0)
            x, y = x0 + ci * step, gy + r * step
            if v > best[0]:
                best = (v, d, x, y)
            cells.append(f'<rect class="cl k{ci}" x="{x}" y="{y}" width="{cs}" height="{cs}" rx="3" '
                         f'fill="{HEAT[lvl(v)]}" style="--y:{rail + 41 - y}px;animation-delay:{(6 - r) * .03:.2f}s"/>')
            mask.append(f'<rect x="{x}" y="{y}" width="{cs}" height="{cs}" rx="3"/>')
    c.defs.append(f'<mask id="cm" maskUnits="userSpaceOnUse" x="0" y="0" width="{FULL_W}" height="{H}">'
                  f'<g fill="#fff">{"".join(mask)}</g></mask>'
                  '<linearGradient id="sw" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
                  '<stop offset=".5" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" '
                  'stop-opacity="0"/></linearGradient>')
    b.append("".join(cells))
    c.css.append(".sweep{opacity:0}")
    c.anim.append(f".sweep{{animation:sweep {T:g}s linear infinite}}.tip{{animation:tip {T:g}s ease-out infinite}}"
                  ".today{animation:today 1.6s ease-out infinite}")
    c.kf("sweep", f"0%,47%{{transform:translateX(0);opacity:0}}48%{{opacity:1}}66%{{transform:translateX({gw + 200}px);"
                  f"opacity:1}}67%,100%{{transform:translateX({gw + 200}px);opacity:0}}")
    b.append(f'<g mask="url(#cm)"><rect class="sweep" x="{x0 - 170}" y="{gy}" width="150" height="{7 * step}" '
             f'fill="url(#sw)"/></g>')
    # today + tooltip
    tr_ = (today - grid[0][0]).days
    tdx, tdy = x0 + (tr_ // 7) * step, gy + (tr_ % 7) * step
    c.css.append(f".today{{transform-origin:{tdx + cs / 2}px {tdy + cs / 2}px}}")
    c.kf("today", "0%{transform:scale(1);opacity:.9}100%{transform:scale(2.1);opacity:0}")
    b.append(f'<rect x="{tdx - 2}" y="{tdy - 2}" width="{cs + 4}" height="{cs + 4}" rx="4" fill="none" stroke="{TEXT}" '
             f'stroke-width="1.5"/><rect class="today" x="{tdx}" y="{tdy}" width="{cs}" height="{cs}" rx="3" '
             f'fill="none" stroke="{TANGERINE}" stroke-width="2"/>')
    if best[1]:
        v, d, x, y = best
        label = f"{v} contributions · {ddate(d, False)}"
        tw = c.width(label, "FM", 11) + 20
        bx = min(max(x + cs / 2 - tw / 2, x0), x0 + gw - tw)
        above = (y - gy) // step >= 2
        ty = y - 34 if above else y + cs + 8
        ay = y - 8 if above else y + cs + 8
        arrow = (f"M{x + cs / 2 - 5} {ay}L{x + cs / 2} {ay + 5}L{x + cs / 2 + 5} {ay}Z" if above else
                 f"M{x + cs / 2 - 5} {ay}L{x + cs / 2} {ay - 5}L{x + cs / 2 + 5} {ay}Z")
        c.kf("tip", "0%,40%{opacity:0;transform:translateY(4px)}45%,72%{opacity:1;transform:none}75%,100%{opacity:0}")
        b.append(f'<g class="tip"><rect x="{r1(bx)}" y="{ty}" width="{r1(tw)}" height="26" rx="6" fill="#26292E" '
                 f'stroke="#3A3E45"/><path d="{arrow}" fill="#26292E"/>'
                 + c.text(bx + 10, ty + 17, label, "FM", 11, TEXT) + "</g>")
    # legend
    ly = gy + 7 * step + 34
    b.append(c.text(x0, ly + 10, "each day drops in like a block · the year clears every 16s", "FM", 11, MUTED))
    lx = x0 + gw - (6 * 17) - c.width("More", "FM", 11) - 8
    b.append(c.text(lx - 8, ly + 10, "Less", "FM", 11, MUTED, "end"))
    for k, col in enumerate(HEAT):
        b.append(f'<rect x="{lx + k * 17}" y="{ly}" width="13" height="13" rx="3" fill="{col}"/>')
    b.append(c.text(lx + 6 * 17 + 4, ly + 10, "More", "FM", 11, MUTED))
    return c


# ───────────────────────────────────────────────────── 7. activity ribbon ──
def card_activity(D):
    H = 400
    c = Card("activity", FULL_W, H, "Contribution activity, last 60 days")
    today, days = D["today"], D["days"]
    series = [(today - dt.timedelta(days=59 - i), days.get(today - dt.timedelta(days=59 - i), 0)) for i in range(60)]
    tot = sum(v for _, v in series)
    active = sum(1 for _, v in series if v)
    b = c.body
    b.append(card_title(c, "Contribution Activity", f"last 60 days · {fmt(tot)} contributions · {active} active days"))
    b.append(c.sample_tag(D["sample"]))
    X0, X1, FY, MH, DX, DY = 92, 1140, 330, 150, 30, -22
    stp = (X1 - X0) / 59
    mx = max(v for _, v in series) or 1
    F = [(X0 + i * stp, FY - max(2, MH * v / mx)) for i, (_, v) in enumerate(series)]
    B = [(x + DX, y + DY) for x, y in F]
    # floor + back wall grid
    b.append(f'<polygon points="{pts([(X0, FY), (X1, FY), (X1 + DX, FY + DY), (X0 + DX, FY + DY)])}" fill="#15171A" '
             f'stroke="{BORDER}"/>')
    for i in range(0, 60, 5):
        x = X0 + i * stp
        b.append(f'<line x1="{r1(x)}" y1="{FY}" x2="{r1(x + DX)}" y2="{FY + DY}" stroke="{BORDER}"/>')
    for f in (1 / 3, 2 / 3):
        b.append(f'<line x1="{r1(X0 + DX * f)}" y1="{r1(FY + DY * f)}" x2="{r1(X1 + DX * f)}" y2="{r1(FY + DY * f)}" '
                 f'stroke="{BORDER}"/>')
    for frac in (0.5, 1.0):
        y = FY + DY - MH * frac
        b.append(f'<line x1="{X0 + DX}" y1="{r1(y)}" x2="{X1 + DX}" y2="{r1(y)}" stroke="#2A2D33" stroke-dasharray="3 6"/>'
                 + c.text(X1 + DX + 10, y + 4, str(round(mx * frac)), "FM", 11, MUTED))
    c.defs.append(f'<linearGradient id="fg" gradientUnits="userSpaceOnUse" x1="0" y1="{FY - MH}" x2="0" y2="{FY}">'
                  f'<stop offset="0" stop-color="{TANGERINE}" stop-opacity=".95"/>'
                  f'<stop offset="1" stop-color="{TANGERINE}" stop-opacity=".12"/></linearGradient>')
    roofs = []
    for i in range(59):
        hh = ((FY - F[i][1]) + (FY - F[i + 1][1])) / 2 / MH
        col = mix(BUTTER, TANGERINE, min(1, hh))
        if F[i + 1][1] < F[i][1]:
            col = mix(col, "#FFFFFF", .12)
        roofs.append(f'<polygon points="{pts([F[i], F[i + 1], B[i + 1], B[i]])}" fill="{col}" stroke="{col}" '
                     f'stroke-width=".6" stroke-linejoin="round"/>')
    front = f'<polygon points="{pts(F + [(X1, FY), (X0, FY)])}" fill="url(#fg)"/>'
    cap = (f'<polygon points="{pts([F[-1], B[-1], (X1 + DX, FY + DY), (X1, FY)])}" '
           f'fill="{mix(TANGERINE, "#000000", .45)}"/>')
    ridge = f'<polyline points="{pts(F)}" fill="none" stroke="#FFE3A0" stroke-width="1.5" stroke-linejoin="round"/>'
    c.css.append(f".rib{{transform-origin:0 {FY}px}}")
    c.anim.append(".rib{animation:rise 12s cubic-bezier(.2,.8,.2,1) infinite both}.dotc{animation:dotc 12s linear infinite}"
                  ".tag{animation:tag 12s ease-out infinite}")
    c.kf("rise", "0%{transform:scaleY(.02)}14%,86%{transform:scaleY(1)}96%,100%{transform:scaleY(.02)}")
    c.kf("dotc", "0%,15%{opacity:0}18%,84%{opacity:1}87%,100%{opacity:0}")
    c.kf("tag", "0%,14%{opacity:0;transform:translateY(6px)}19%,84%{opacity:1;transform:none}88%,100%{opacity:0}")
    b.append(f'<g class="rib">{"".join(roofs)}{front}{cap}{ridge}</g>')
    # dot riding the ridge
    mid = [(x + DX / 2, y + DY / 2) for x, y in F]
    path = "M" + " L".join(f"{r1(x)} {r1(y)}" for x, y in mid)
    dot = (f'<circle r="9" fill="{TANGERINE}" opacity=".35"/><circle r="5" fill="#FFFFFF" stroke="{TANGERINE}" '
           f'stroke-width="2"/>')
    pi = max(range(60), key=lambda i: series[i][1])
    smil = (f'<g class="dotc">{dot}<animateMotion path="{path}" dur="12s" repeatCount="indefinite" '
            f'keyPoints="0;0;1;1" keyTimes="0;.16;.86;1" calcMode="linear"/></g>')
    still = f'<g transform="translate({r1(mid[pi][0])} {r1(mid[pi][1])})">{dot}</g>'
    b.append(c.dual(smil, still))
    # peak tag
    pv, pd = series[pi][1], series[pi][0]
    label = f"peak · {pv} on {ddate(pd, False)}"
    tw = c.width(label, "FM", 12) + 22
    px, py = B[pi]
    bx = min(max(px - tw / 2, X0), X1 + DX - tw)
    b.append(f'<g class="tag"><line x1="{r1(px)}" y1="{r1(py - 6)}" x2="{r1(px)}" y2="{r1(py - 26)}" stroke="{BUTTER}" '
             f'stroke-dasharray="2 3"/><rect x="{r1(bx)}" y="{r1(py - 54)}" width="{r1(tw)}" height="28" rx="14" '
             f'fill="#1C1E22" stroke="{BUTTER}" stroke-opacity=".7"/>'
             + c.text(bx + 11, py - 35, label, "FM", 12, BUTTER) + "</g>")
    for i in list(range(0, 60, 10)) + [59]:
        if i == 50:
            continue
        b.append(c.text(X0 + i * stp, FY + 24, ddate(series[i][0], False), "FM", 11, MUTED, "middle"))
    return c


# ──────────────────────────────────────────────────────── 8. trophy cabinet ──
METALS = {
    "gold": (["#7A4A0E", "#E9B44A", "#FFF2C4", "#FFD45C", "#B9801F", "#7A4A0E"], "#FFD45C"),
    "silver": (["#4A4F57", "#AEB3BA", "#FFFFFF", "#C9CDD3", "#7D838C", "#4A4F57"], "#C9CDD3"),
    "bronze": (["#5A2E12", "#B8743F", "#F5C9A0", "#D08A52", "#8A4E24", "#5A2E12"], "#D08A52"),
    "steel": (["#2A2D33", "#4B5058", "#8A9099", "#5B6069", "#3A3D44", "#2A2D33"], "#6B7079"),
}


def card_trophies(D):
    H = 440
    c = Card("trophies", FULL_W, H, "Trophy cabinet")
    cats = [("Commits", D["commits"], (100, 500, 1500)), ("Stars", D["stars"], (10, 50, 200)),
            ("Pull Requests", D["prs"], (10, 50, 200)), ("Repositories", D["repos"], (10, 30, 60)),
            ("Followers", D["followers"], (10, 50, 200)), ("Issues", D["issues"], (5, 25, 100)),
            ("Years", D["years"], (2, 5, 8))]
    rows = []
    for name, v, t in cats:
        tier = sum(v >= x for x in t)
        metal = ["steel", "bronze", "silver", "gold"][tier]
        letter = "S" if v >= 2 * t[2] else ["C", "B", "A", "A+"][tier]
        ladder = [0, *t, 2 * t[2]]
        nxt = next((x for x in ladder if x > v), None)
        prev = max(x for x in ladder if x <= v)
        prog = 1.0 if nxt is None else (v - prev) / (nxt - prev)
        rows.append((tier, v / t[2], name, v, metal, letter, nxt, prog))
    rows.sort(key=lambda r: (-r[0], -r[1]))
    b = c.body
    b.append(card_title(c, "Trophy Cabinet", "auto-ranked from your GitHub numbers · gold, silver, bronze"))
    b.append(c.sample_tag(D["sample"]))
    for m, (stops, _) in METALS.items():
        st = "".join(f'<stop offset="{k / (len(stops) - 1):.2f}" stop-color="{s}"/>' for k, s in enumerate(stops))
        c.defs.append(f'<linearGradient id="{m}A" x1="0" x2="1" spreadMethod="repeat">{st}'
                      f'<animateTransform attributeName="gradientTransform" type="translate" values="0 0;1 0" '
                      f'dur="4s" repeatCount="indefinite"/></linearGradient>'
                      f'<linearGradient id="{m}S" x1="0" x2="1">{st}</linearGradient>')
        c.css.append(f".m-{m}{{fill:url(#{m}A)}}.s-{m}{{stroke:url(#{m}A)}}")
        c.reduced.append(f".m-{m}{{fill:url(#{m}S)}}.s-{m}{{stroke:url(#{m}S)}}")
    c.defs.append('<linearGradient id="spot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFF6E0" '
                  'stop-opacity=".2"/><stop offset="1" stop-color="#FFF6E0" stop-opacity="0"/></linearGradient>')
    c.anim.append(".fl{animation:fl 4s ease-in-out infinite alternate}.sh{animation:sh 4s ease-in-out infinite alternate}"
                  ".spot{animation:spot 5s ease-in-out infinite}.pg{animation:pg 1.4s .4s cubic-bezier(.3,.8,.3,1) both}")
    c.kf("fl", "from{transform:translateY(0)}to{transform:translateY(-9px)}")
    c.kf("sh", "from{transform:scale(1);opacity:.55}to{transform:scale(.7);opacity:.3}")
    c.kf("spot", "0%,100%{opacity:1}45%{opacity:.75}50%{opacity:.95}55%{opacity:.8}")
    c.kf("pg", "from{transform:scaleX(0)}")
    c.css.append(".pg{transform-box:fill-box;transform-origin:left center}")
    colw = 1200 / 7
    for i, (tier, _, name, v, metal, letter, nxt, prog) in enumerate(rows):
        cx = 40 + colw * (i + .5)
        solid = METALS[metal][1]
        d = f"animation-delay:{i * .35:.2f}s"
        b.append(f'<rect x="{r1(cx - 15)}" y="100" width="30" height="8" rx="3" fill="#2E3137"/>'
                 f'<polygon class="spot" style="{d}" points="{pts([(cx - 10, 108), (cx + 10, 108), (cx + 70, 290), (cx - 70, 290)])}" '
                 f'fill="url(#spot)"/>')
        # pedestal
        py, a, bb, ph = 262, 56, 14, 50
        W, N, E, S = (cx - a, py), (cx, py - bb), (cx + a, py), (cx, py + bb)
        b.append(f'<polygon points="{pts([W, S, (S[0], S[1] + ph), (W[0], W[1] + ph)])}" fill="#24272C"/>'
                 f'<polygon points="{pts([S, E, (E[0], E[1] + ph), (S[0], S[1] + ph)])}" fill="#191B1F"/>'
                 f'<polygon points="{pts([W, N, E, S])}" fill="#30333A"/>'
                 f'<polyline points="{pts([W, S, E])}" fill="none" stroke="#454951"/>'
                 f'<line x1="{r1(cx)}" y1="{py + bb}" x2="{r1(cx)}" y2="{py + bb + ph}" stroke="#2E3137"/>')
        b.append(f'<ellipse class="sh" style="{d};transform-origin:{r1(cx)}px {py}px" cx="{r1(cx)}" cy="{py}" rx="26" '
                 f'ry="5" fill="#000" opacity=".55"/>')
        # trophy
        m = f"m-{metal}"
        dark = mix(solid, "#000000", .55)
        trophy = (f'<path class="s-{metal}" d="M-31 8C-50 8-50 38-22 44M31 8C50 8 50 38 22 44" fill="none" stroke-width="5" '
                  f'stroke-linecap="round"/>'
                  f'<path class="{m}" d="M-34 0H34C34 40 18 60 0 62C-18 60-34 40-34 0Z"/>'
                  f'<ellipse cx="0" cy="0" rx="34" ry="6" fill="{dark}"/>'
                  f'<rect class="{m}" x="-6" y="58" width="12" height="22"/>'
                  f'<ellipse class="{m}" cx="0" cy="66" rx="11" ry="4"/>'
                  f'<path class="{m}" d="M-24 92L-18 78H18L24 92Z"/>'
                  f'<rect class="{m}" x="-30" y="91" width="60" height="9" rx="2"/>'
                  + c.text(1.2, 33.2, letter, "B8", 22, mix(solid, "#FFFFFF", .6), "middle", attrs='opacity=".7"')
                  + c.text(0, 32, letter, "B8", 22, dark, "middle"))
        b.append(f'<g class="fl" style="{d}"><g transform="translate({r1(cx)} 150)">{trophy}</g></g>')
        # labels
        b.append(c.text(cx, 354, name, "B7", 15, TEXT, "middle"))
        b.append(c.text(cx, 374, f"{fmt(v)} · {metal if tier else 'unranked'}", "FM", 12, MUTED, "middle"))
        bw = 112
        b.append(f'<rect x="{r1(cx - bw / 2)}" y="386" width="{bw}" height="6" rx="3" fill="#1C1E22"/>'
                 f'<rect class="pg" style="{d}" x="{r1(cx - bw / 2)}" y="386" width="{r1(max(4, bw * prog))}" height="6" '
                 f'rx="3" fill="{solid}"/>')
        b.append(c.text(cx, 410, "maxed out" if nxt is None else f"next at {fmt(nxt)}", "FM", 10, MUTED, "middle"))
    return c


# ─────────────────────────────────────────────────────────── 9. achievements ──
def glyph(name, col):
    n = name.lower()
    s = f'stroke="{col}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" fill="none"'
    if "shark" in n:
        return (f'<path d="M-17 9Q-5 5 2-18Q4-2 17 9Z" fill="{col}"/>'
                f'<path d="M-20 15q5-4 10 0t10 0t10 0t10 0" {s}/>')
    if "yolo" in n:
        return f'<polygon points="-3,-20 11,-20 3,-4 12,-4 -7,20 -2,2 -11,2" fill="{col}"/>'
    if "quickdraw" in n:
        return (f'<circle cx="0" cy="3" r="14" {s}/><path d="M0 3L6-4M-4-17H4M0-17V-11M12-9l3-3" {s}/>')
    if "starstruck" in n or "star" in n:
        p = []
        for k in range(10):
            rr = 19 if k % 2 == 0 else 8
            a = math.radians(-90 + k * 36)
            p.append((rr * math.cos(a), rr * math.sin(a)))
        return f'<polygon points="{pts(p)}" fill="{col}"/>'
    if "pair" in n:
        return (f'<circle cx="-7" cy="-6" r="5.5" {s}/><circle cx="8" cy="-6" r="5.5" {s}/>'
                f'<path d="M-17 15a10 9 0 0 1 20 0M-2 15a10 9 0 0 1 20 0" {s}/>')
    if "galaxy" in n:
        return (f'<ellipse cx="0" cy="0" rx="19" ry="7" transform="rotate(-25)" {s}/>'
                f'<circle r="6" fill="{col}"/><circle cx="14" cy="-12" r="2.5" fill="{col}"/>')
    if "arctic" in n:
        arms = "".join(f'<g transform="rotate({a})"><path d="M0-18V18M-5-13L0-8L5-13M-5 13L0 8L5 13" {s}/></g>'
                       for a in (0, 60, 120))
        return arms
    if "sponsor" in n or "heart" in n:
        return f'<path d="M0 16C-18 4-16-14-6-14C-2-14 0-10 0-8C0-10 2-14 6-14C16-14 18 4 0 16Z" fill="{col}"/>'
    if "mars" in n:
        return (f'<circle r="10" fill="{col}"/><ellipse rx="19" ry="5.5" transform="rotate(-20)" {s}/>')
    if "sourcerer" in n:
        return f'<path d="M0-18L4-4L18 0L4 4L0 18L-4 4L-18 0L-4-4Z" fill="{col}"/>'
    return f'<circle r="6" {s}/><path d="M-19 0H-6M6 0H19" {s}/>'


def card_achievements(D):
    ach = D["ach"]
    per = 7
    nrows = math.ceil(len(ach) / per)
    H = 112 + nrows * 196
    c = Card("achievements", FULL_W, H, "GitHub achievements")
    b = c.body
    b.append(card_title(c, "GitHub Achievements", f"{len(ach)} unlocked · tiers shown as x2, x3, x4"))
    b.append(c.sample_tag(D["ach_sample"]))
    R = 56
    c.defs.append('<radialGradient id="hx" cx=".4" cy=".3" r=".8"><stop offset="0" stop-color="#2A2D33"/>'
                  '<stop offset="1" stop-color="#141518"/></radialGradient>')
    c.anim.append(".sp{animation:spin-in 1.1s cubic-bezier(.3,1.3,.5,1) both}.fp{animation:fp 10s ease-in-out infinite}")
    c.kf("spin-in", "0%{transform:rotate(-200deg) scale(0);opacity:0}70%{transform:rotate(10deg) scale(1.06);opacity:1}"
                    "100%{transform:none;opacity:1}")
    c.kf("fp", "0%,86%{transform:scaleX(1)}91%{transform:scaleX(0)}96%,100%{transform:scaleX(1)}")
    for i, (name, tier) in enumerate(ach):
        row, k = divmod(i, per)
        m = min(per, len(ach) - row * per)
        cx = 640 - (m - 1) * 166 / 2 + k * 166
        cy = 112 + row * 196 + R + 6
        col = ACCENTS[i % 4]
        hexp = pts([(cx + R * math.cos(math.radians(-90 + j * 60)), cy + R * math.sin(math.radians(-90 + j * 60)))
                    for j in range(6)])
        hexi = pts([(cx + R * .8 * math.cos(math.radians(-90 + j * 60)), cy + R * .8 * math.sin(math.radians(-90 + j * 60)))
                    for j in range(6)])
        o = f"transform-origin:{r1(cx)}px {r1(cy)}px"
        badge = (f'<polygon points="{hexp}" fill="url(#hx)" stroke="{col}" stroke-width="3" stroke-linejoin="round"/>'
                 f'<polygon points="{hexi}" fill="none" stroke="{col}" stroke-opacity=".28" stroke-linejoin="round"/>'
                 f'<g transform="translate({r1(cx)} {r1(cy)})">{glyph(name, col)}</g>')
        chip = ""
        if tier > 1:
            chip = (f'<rect x="{r1(cx + 26)}" y="{r1(cy - 58)}" width="32" height="22" rx="11" fill="{BUTTER}" '
                    f'stroke="{BG}" stroke-width="3"/>' + c.text(cx + 42, cy - 43, f"x{tier}", "FM", 12, INK, "middle"))
        b.append(f'<g class="sp" style="{o};animation-delay:{i * .12:.2f}s"><g class="fp" style="{o};animation-delay:'
                 f'{2 + i * 1.3:.2f}s">{badge}</g>{chip}</g>')
        lines = wrap(name, "B7", 14, 150, 2)
        for j, ln in enumerate(lines):
            b.append(c.text(cx, cy + R + 26 + j * 18, ln, "B7", 14, TEXT, "middle"))
    return c


# ─────────────────────────────────────────────── 10. competitive programming ──
def card_cp(D):
    cfg = CONFIG["cp"]
    H = 340
    c = Card("competitive", FULL_W, H, "Competitive programming")
    b = c.body
    b.append(card_title(c, "Competitive Programming", "problem solving across four platforms"))
    b.append(c.sample_tag(cfg["sample"]))
    w, h, gap = 290, 206, (1200 - 4 * 290) / 3
    c.defs.append('<linearGradient id="shine" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
                  '<stop offset=".5" stop-color="#fff" stop-opacity=".45"/><stop offset="1" stop-color="#fff" '
                  'stop-opacity="0"/></linearGradient>')
    c.anim.append(".fl{animation:fl 5s ease-in-out infinite alternate}.shn{animation:shn 6s ease-in-out infinite}"
                  ".pg{animation:pg 1.4s .3s cubic-bezier(.3,.8,.3,1) both}")
    c.kf("fl", "from{transform:translateY(0)}to{transform:translateY(-6px)}")
    c.kf("shn", f"0%,55%{{transform:translateX(0)}}80%,100%{{transform:translateX({w + 220}px)}}")
    c.kf("pg", "from{transform:scaleX(0)}")
    c.css.append(".pg{transform-box:fill-box;transform-origin:left center}")
    for i, it in enumerate(cfg["items"]):
        x, y = 40 + i * (w + gap), 108
        c.defs.append(f'<clipPath id="cc{i}"><rect x="{r1(x)}" y="{y}" width="{w}" height="{h}" rx="16"/></clipPath>')
        ratio = max(0.03, min(1, it["value"] / it["goal"]))
        inner = (f'<rect x="{r1(x)}" y="{y}" width="{w}" height="{h}" fill="{it["color"]}"/>'
                 + c.use_icon(it["icon"], x + w - 118, y + h - 116, 140, INK, 'opacity=".08"')
                 + f'<g transform="skewX(-18)"><rect class="shn" style="animation-delay:{i * .5:.1f}s" '
                   f'x="{r1(x - 140 + (y + h / 2) * math.tan(math.radians(18)))}" y="{y}" width="90" height="{h}" '
                   f'fill="url(#shine)"/></g>')
        body = (c.use_icon(it["icon"], x + 22, y + 22, 22, INK) + c.text(x + 54, y + 40, it["name"], "B7", 18, INK)
                + c.text(x + 22, y + 112, fmt(it["value"]), "B8", 52, INK)
                + c.text(x + 22, y + 138, it["label"], "B5", 15, mix(it["color"], INK, .78))
                + c.text(x + 22, y + 162, it["meta"], "FM", 12, mix(it["color"], INK, .7))
                + f'<rect x="{r1(x + 22)}" y="{y + 178}" width="{w - 44}" height="8" rx="4" fill="{INK}" opacity=".15"/>'
                f'<rect class="pg" x="{r1(x + 22)}" y="{y + 178}" width="{r1((w - 44) * ratio)}" height="8" rx="4" '
                f'fill="{INK}"/>')
        b.append(f'<g class="fl" style="animation-delay:{i * .6:.1f}s"><g clip-path="url(#cc{i})">{inner}</g>{body}</g>')
    return c


# ─────────────────────────────────────────────────────── 11. project cards ──
def card_project(i, p):
    W, H = HALF_W, 196
    c = Card(f"project-{i + 1}", W, H, f"Project: {p['name']}", frame=False)
    col = p["color"]
    sub = mix(col, INK, .78)
    b = c.body
    c.defs.append(f'<clipPath id="pc"><rect x="0" y="0" width="{W}" height="{H}" rx="18"/></clipPath>'
                  '<linearGradient id="shine" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
                  '<stop offset=".5" stop-color="#fff" stop-opacity=".4"/><stop offset="1" stop-color="#fff" '
                  'stop-opacity="0"/></linearGradient>')
    c.anim.append(".shn{animation:shn 7s ease-in-out infinite}")
    c.kf("shn", f"0%,60%{{transform:translateX(0)}}85%,100%{{transform:translateX({W + 300}px)}}")
    b.append(f'<g clip-path="url(#pc)"><rect width="{W}" height="{H}" fill="{col}"/>'
             + c.use_icon(p["tech"][0], W - 150, H - 128, 160, INK, 'opacity=".08"')
             + f'<g transform="skewX(-18)"><rect class="shn" style="animation-delay:{i * .8:.1f}s" '
               f'x="{r1(-160 + H / 2 * math.tan(math.radians(18)))}" y="0" width="100" height="{H}" fill="url(#shine)"/>'
               f'</g></g>')
    b.append(c.use_icon("repo", 28, 27, 20, INK))
    nw = c.width(p["name"], "B7", 21)
    b.append(c.text(56, 44, p["name"], "B7", 21, INK))
    cw = c.width(p["chip"], "FM", 11) + 18
    b.append(f'<rect x="{r1(68 + nw)}" y="27" width="{r1(cw)}" height="22" rx="11" fill="none" stroke="{INK}" '
             f'stroke-opacity=".45"/>' + c.text(68 + nw + 9, 42, p["chip"], "FM", 11, sub))
    b.append(f'<path d="M{W - 44} 42L{W - 30} 28M{W - 40} 28H{W - 30}V38" fill="none" stroke="{INK}" stroke-width="2.2" '
             f'stroke-linecap="round" stroke-linejoin="round"/>')
    for k, ln in enumerate(wrap(p["desc"], "B5", 15, W - 60, 2)):
        b.append(c.text(28, 84 + k * 22, ln, "B5", 15, sub))
    b.append(f'<circle cx="34" cy="{H - 41}" r="6" fill="{INK}"/>' + c.text(48, H - 36, p["lang"], "FM", 13, INK))
    x = W - 28
    for slug in reversed(p["tech"]):
        x -= 36
        b.append(f'<rect x="{x}" y="{H - 58}" width="32" height="32" rx="9" fill="{INK}" fill-opacity=".1"/>'
                 + c.use_icon(slug, x + 7, H - 51, 18, INK))
        x -= 6
    return c


# ─────────────────────────────────────────────────── 12. buttons + footer ──
def on_dark(h):
    h = "#" + h.lstrip("#")
    while lum(h) < 0.12:
        h = mix(h, "#FFFFFF", .2)
    return h


def card_button(i, label, slug):
    W, H = 172, 56
    c = Card(f"btn-{label.lower()}", W, H, label, frame=False)
    c.defs.append(f'<linearGradient id="ul" gradientUnits="userSpaceOnUse" x1="30" x2="{W - 30}" y1="0" y2="0">'
                  '<stop offset="0" stop-color="#FF8A3D"/>'
                  '<stop offset="1" stop-color="#FFD45C"/></linearGradient>')
    lw = c.width(label, "B7", 15)
    x0 = (W - (20 + 10 + lw)) / 2
    col = on_dark(ICONS[slug]["hex"])
    c.css.append(f".ul{{transform-origin:{W / 2}px 46px}}")
    c.anim.append(f".ul{{animation:ul 3.2s ease-in-out {i * .25:.2f}s infinite}}")
    c.kf("ul", "0%,100%{transform:scaleX(.35);opacity:.55}50%{transform:scaleX(1);opacity:1}")
    c.body.append(f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="{BG}" stroke="{BORDER}"/>'
                  + c.use_icon(slug, x0, 15, 20, col) + c.text(x0 + 30, 31, label, "B7", 15, TEXT)
                  + f'<g class="ul"><line x1="30" y1="46" x2="{W - 30}" y2="46" stroke="url(#ul)" stroke-width="8" '
                    f'stroke-linecap="round" opacity=".22"/><line x1="30" y1="46" x2="{W - 30}" y2="46" stroke="url(#ul)" '
                    f'stroke-width="2.5" stroke-linecap="round"/></g>')
    return c


def card_footer():
    W, H = FULL_W, 96
    c = Card("footer", W, H, CONFIG["footer"])
    s = CONFIG["footer"]
    size = 20
    tw = c.width(s, "FM", size)
    x = (W - tw) / 2
    n = len(s)
    c.css.append(f".cv{{transform:translateX({r1(tw)}px)}}")
    c.anim.append(".cv{animation:cv 12s linear infinite}.cur{animation:blink 1s steps(1) infinite}")
    c.kf("cv", f"0%,4%{{transform:translateX(0);animation-timing-function:steps({n},end)}}40%,84%"
               f"{{transform:translateX({r1(tw)}px);animation-timing-function:steps({n},end)}}94%,100%{{transform:translateX(0)}}")
    c.kf("blink", "0%{opacity:1}50%{opacity:0}")
    c.defs.append(f'<clipPath id="fc"><rect x="{r1(x - 2)}" y="30" width="{r1(tw + 24)}" height="36"/></clipPath>')
    c.body.append('<g clip-path="url(#fc)">' + c.text(x, 55, s, "FM", size, TEXT)
                  + f'<g class="cv"><rect x="{r1(x)}" y="30" width="{r1(tw + 24)}" height="36" fill="{BG}"/>'
                    f'<rect class="cur" x="{r1(x + 2)}" y="37" width="11" height="24" fill="{TANGERINE}"/></g></g>')
    return c


# ───────────────────────────────────────────────────────────────────── main ──
def main():
    print(f"rendering {'STATIC' if STATIC else 'animated'} cards for {CONFIG['login']}")
    D = build_data()
    for f in (card_header, card_about, card_tech, card_stats, card_langs, card_streak, card_tetris,
              card_activity, card_trophies, card_achievements, card_cp):
        f(D).render()
    for i, p in enumerate(CONFIG["projects"]):
        card_project(i, p).render()
    for i, (label, slug) in enumerate(CONFIG["links"]):
        card_button(i, label, slug).render()
    card_footer().render()


if __name__ == "__main__":
    main()
