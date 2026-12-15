import calendar
import math
from collections import defaultdict
import json
import os
import re
import time
from datetime import date, datetime, timezone
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageChops, ImageOps, ImageFilter
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

cfg = json.loads(Path("profile.config.json").read_text(encoding="utf-8"))
login = cfg["username"]
url = f"https://github.com/{login}"
api = "https://api.github.com"
http = requests.Session()
http.mount("https://", HTTPAdapter(max_retries=Retry(
    total=3, backoff_factor=1, status_forcelist=[403, 429, 500, 502, 503, 504])))
mint, bg = cfg["accent"], cfg["background"]
white, muted, violet = "#e3ebf9", "#94a5c0", "#b49aff"


def fetch(address, **params):
    headers = {"Cache-Control": "no-cache"}
    if address.startswith(api + "/") and os.getenv("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    r = http.get(address, params=params, headers=headers, timeout=30)
    r.raise_for_status()
    return r


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}
        self.tips = {}
        self.tip = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "data-date" in a and "data-level" in a:
            self.days[date.fromisoformat(a["data-date"])] = (int(a["data-level"]), a["id"])
        if tag == "tool-tip":
            self.tip = a.get("for")

    def handle_data(self, data):
        if self.tip:
            m = re.match(r"(No|[0-9,]+) contributions? on ", data.strip())
            if m:
                self.tips[self.tip] = int(m[1].replace(",", "")) if m[1] != "No" else 0

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.tip = None


def live():
    user = fetch(f"{api}/users/{login}").json()
    repos = []
    page = f"{api}/users/{login}/repos?type=owner&per_page=100"
    while page:
        result = fetch(page)
        repos.extend(result.json())
        page = result.links.get("next", {}).get("url")
    for attempt in range(4):
        search = fetch(api + "/search/commits", q=f"author:{login} is:public", per_page=1).json()
        if not search["incomplete_results"]:
            break
        time.sleep(2 ** attempt)
    else:
        raise ValueError("Commit search incomplete")
    graph = Calendar()
    graph.feed(fetch(f"https://github.com/users/{login}/contributions").text)
    today = datetime.now(timezone.utc).date()
    if len(graph.days) < 360 or not 0 <= (today - max(graph.days)).days <= 2:
        raise ValueError("Incomplete or stale GitHub calendar")
    days = {d: (level, graph.tips[key]) for d, (level, key) in graph.days.items()}
    stats = [(user["public_repos"], "Repositories"),
             (sum(r["stargazers_count"] for r in repos if not r["fork"]), "Stars"),
             (search["total_count"], "Public commits")]
    return user, stats, days


def rect(x, y, w, h, fill, radius=0):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}"/>'


def label(x, y, value, color=white, size=17, bold=False, anchor="start"):
    weight = 700 if bold else 400
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')


def svg(w, h, title, content):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" font-family="Consolas, DejaVu Sans Mono, monospace">'
            f'<title>{escape(title)}</title>{rect(0, 0, w, h, bg, 15)}\n'
            + "\n".join(content) + "\n</svg>\n").encode()


def portrait(user):
    p = cfg["portrait"]
    raw = fetch(user["avatar_url"]).content if p["source"] == "avatar" else Path(p["source"]).read_bytes()
    im = ImageOps.fit(Image.open(BytesIO(raw)).convert("L"), (100, 100))
    # Keep the entire scene. Blend low-detail areas into a soft, cool halftone.
    soft = im.filter(ImageFilter.GaussianBlur(p["background_blur"]))
    sharp = im.filter(ImageFilter.UnsharpMask(radius=1.6, percent=135, threshold=2))
    detail = ImageChops.difference(im, soft).filter(ImageFilter.GaussianBlur(2))
    # Eye coordinates are tied to the actual photo. Never draw eyes on a replacement avatar.
    eyes = p["eyes"] if sha256(raw).hexdigest() == p["eye_photo"] else []
    layers = defaultdict(lambda: defaultdict(list))
    for y in range(100):
        for x in range(100):
            point = x, y
            weight = min(1, detail.getpixel(point)/10)
            t = max(0, min(1, (sharp.getpixel(point)-22)/131))
            haze = 0.25 + soft.getpixel(point)/720
            weight *= min(1, max(.12, (152-soft.getpixel(point))/52))
            value = weight*t + (1-weight)*haze
            dot = f"M{28+x*3} {28+y*3}h.01"
            layer = "fur"
            for n, (cx, cy, rx, ry, slope) in enumerate(eyes):
                u, v = (x-cx)/rx, (y-cy-slope*(x-cx))/ry
                if u*u + v*v > 1.22:
                    continue
                # Under each eye, sample nearby fur to form the two curved lids.
                seam = .28 - .48*u*u
                coat = soft.getpixel((x, round(cy-ry-2)))/220
                lid = .03 if abs(v-seam)<.17 else coat + (.17 if .17<v-seam<.48 else 0)
                layers["fur"][round(31*lid)].append(dot)
                layer = f"eye{n}"
                value = .04 + (.26+.16*v)*max(0, (u*u+v*v-.36)*1.55) + .24*value
                if n == 0 and (u+.23)**2+(v+.37)**2 < .044:
                    value = 1
                break
            layers[layer][min(31,round(31*value))].append(dot)
    yield '<clipPath id="frame"><rect x="26" y="26" width="301" height="301" rx="22"/></clipPath>'
    yield '<g clip-path="url(#frame)" stroke-linecap="round">'
    for layer, bands in layers.items():
        if layer != "fur":
            cx,cy,rx,ry,slope = eyes[int(layer[-1])]
            angle = math.degrees(math.atan(slope))
            pivot = f"{28+cx*3} {28+(cy+.18*ry)*3}"
            yield f'<g transform="rotate({angle} {pivot})"><g class="eye" style="transform-origin:{28+cx*3}px {28+(cy+.18*ry)*3}px"><g transform="rotate({-angle} {pivot})">'
        for i, dots in sorted(bands.items()):
            t = i / 31
            color = "#{:02x}{:02x}{:02x}".format(int(20+145*t), int(32+218*t), int(58+180*t))
            yield f'<path d="{"".join(dots)}" stroke="{color}" stroke-width="{1.25+1.74*t:.2f}"/>'
        if layer != "fur":
            yield "</g></g></g>"
    yield '</g>'


def profile(user, stats):
    out = ["""<style>
    @keyframes blink {
      0%,25%,30%,78%,83%,100%{transform:scaleY(1)}
      27%,27.8%,80%,80.8%{transform:scaleY(.015)}
    }
    @keyframes glint {0%,100%{opacity:.25}50%{opacity:1}}
    @media (prefers-reduced-motion:no-preference){
      .eye{animation:blink 7.4s ease-in-out infinite}
      .spark{animation:glint 2.8s ease-in-out infinite}
    }</style>""", '<g id="portrait">', *portrait(user), '</g>']
    out += [label(373, 91, "HELLO, I'M", mint, 17, True),
            label(369, 154, login, white, 53, True),
            label(373, 195, " ".join((user.get("bio") or "").split())[:40], muted, 19),
            rect(373, 228, 484, 1, "#2a364d")]
    for x, (n, title) in zip([373, 561, 716], stats):
        out += [label(x, 273, f"{n:,}", mint, 26, True), label(x, 301, title, muted, 15)]
    out += [rect(679, 119, 178, 42, "#19383e", 21),
            label(768, 146, "Pet the cat ↗", mint, 16, True, "middle")]
    for i, (x,y,r) in enumerate([(732,80,10),(796,61,6),(846,95,8),(699,97,5)]):
        out.append(f'<path class="spark" style="animation-delay:-{i*.65}s" fill="{mint}" d="M{x} {y-r}l{r*.25} {r*.75} {r*.75} {r*.25} {-r*.75} {r*.25} {-r*.25} {r*.75} {-r*.25} {-r*.75} {-r*.75} {-r*.25} {r*.75} {-r*.25}Z"/>')
    return svg(900, 353, login + " | GitHub", out)


def heatmap(days):
    start = min(days)
    offset = (start.weekday()+1) % 7
    def pos(d):
        return 63 + ((d-start).days + offset)//7 * 15
    total = sum(n for _, n in days.values())
    out = ["""<style>
    @keyframes wave {0%,35%,100%{opacity:1}17%{opacity:.5}}
    @media (prefers-reduced-motion:no-preference){.active{animation:wave 6s ease-in-out infinite}}
    </style>""", label(27, 35, "Contributions", white, 18, True),
           label(870, 35, f"{total:,} in the last year", mint, 16, anchor="end")]
    for i, name in enumerate(["Mon", "Wed", "Fri"]):
        out.append(label(24, 104+i*30, name, muted, 12))
    for d, (level, count) in sorted(days.items()):
        x = pos(d)
        if d.day == 1 and x < 836:
            out.append(label(x, 67, calendar.month_abbr[d.month], muted, 13))
        y = 78 + (d.weekday()+1)%7 * 15
        motion = f' class="active" style="animation-delay:{(x-855)/180:.2f}s"' if level else ""
        out.append(f'<g{motion}><title>{d}: {count}</title>{rect(x, y, 12, 12, cfg["levels"][level], 3)}</g>')
    out.extend([label(63, 211, f"{start}  /  {max(days)}", muted, 13),
                label(690, 211, "Less", muted, 13), label(826, 211, "More", muted, 13)])
    for i, color in enumerate(cfg["levels"]):
        out.append(rect(732+i*17, 200, 12, 12, color, 3))
    return svg(900, 233, f"{total} contributions", out)


def main():
    user, stats, days = live()
    files = {"profile": profile(user, stats), "activity": heatmap(days)}
    buttons = []
    def src(name):
        digest = sha256(files[name]).hexdigest()[:16]
        return f"https://raw.githubusercontent.com/{login}/{login}/main/assets/{name}.svg?v={digest}"
    for i, (num, title, href) in enumerate(cfg["links"]):
        key = f"link-{i+1}"
        files[key] = svg(290, 58, title, [
            label(20, 35, num, mint, 15), label(56, 35, title, white, 17, True),
            label(248, 36, "↗", mint, 22)])
        target = escape(href.format(url=url, login=login), quote=True)
        buttons.append(f'<a href="{target}"><img width="31.5%" alt="{escape(title)}" src="{src(key)}"></a>')
    best = max(days, key=lambda d: days[d][1])
    active = sum(n>0 for _, n in days.values())
    play = escape(cfg["play_url"])
    readme = (f'<a href="{play}"><img width="100%" alt="{login} · Pet the cat" src="{src("profile")}"></a>\n\n'
              + '<p align="center">' + ' &nbsp; '.join(buttons) + '</p>\n\n'
              + f'<a href="{play}#pond"><img width="100%" alt="GitHub contributions · Catch fish" src="{src("activity")}"></a>\n'
              + f'<details><summary>Year in review</summary>\n\n{active} active days · Busiest day: {best} ({days[best][1]} contributions) · [Go fishing]({play}#pond)\n\n</details>\n')
    Path("assets").mkdir(exist_ok=True)
    for key, data in files.items():
        Path(f"assets/{key}.svg").write_bytes(data)
    Path("README.md").write_bytes(readme.encode())
    build_page(files["profile"].decode(), user, stats, days)


def build_page(card, user, stats, days):
    # Inline the generated portrait so the page can animate individual eyelids.
    portrait_svg = card[card.index("<style>"):card.index("<text ")]
    values = {
        "login": escape(login), "bio": escape((user.get("bio") or "").strip()),
        "portrait": portrait_svg, "url": escape(url),
        "days": json.dumps([[str(d), *days[d]] for d in sorted(days)]),
        "stats": "".join(f"<div><strong>{n:,}</strong>{title}</div>" for n,title in stats),
        "links": "".join(f'<a href="{escape(href.format(url=url, login=login))}">{escape(title)} ↗</a>'
                         for _,title,href in cfg["links"]),
    }
    page = Path("play.html").read_text(encoding="utf-8")
    page = re.sub(r"@@(\w+)@@", lambda m: values[m[1]], page)
    Path("_site").mkdir(exist_ok=True)
    Path("_site/index.html").write_bytes(page.encode())


if __name__ == "__main__":
    main()
