import calendar
import math
import random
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
from PIL import Image, ImageDraw, ImageChops, ImageOps, ImageFilter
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


def motion():
    # All skin weights share one pivot and the same timeline. The planted
    # forefeet stay still while the withers carry the head through each arc.
    poses = {
        "look": [(0,0,0,0), (16,2,-4,-3), (28,6,-10,-10),
                 (39,5,-8,-8), (58,2,4,5), (74,-3,-3,-4),
                 (87,-2,-2,-2), (100,0,0,0)],
        "rub": [(0,0,1,3), (23,-6,-6,-5), (46,-3,-8,-10),
                (67,5,-3,-2), (85,4,2,4), (100,0,1,3)]
    }
    yield """<style>
    @keyframes blink {
      0%,34%,40%,72%,79%,100%{transform:scaleY(1)}
      36%,37%,75%,76%{transform:scaleY(.02)}
    }
    @keyframes breeze{0%,100%{transform:rotate(-7deg)}50%{transform:rotate(14deg)}}
    @keyframes twitch{0%,100%{transform:rotate(3deg)}50%{transform:rotate(-6deg)}}
    @keyframes heart{0%{opacity:0;transform:translate(236px,112px) scale(.6)}
      28%,58%{opacity:1}100%{opacity:0;transform:translate(266px,39px) scale(1.25)}}
    .whiskers{transform-origin:263px 225px}
    .heart{opacity:0}
    .mist{display:none}
    @media(max-width:184px){
      svg.card .dots use{stroke-width:3.6}
      svg.card .backdrop{display:none}
      svg.card .mist{display:block}
    }
    .joint{transform-origin:149px 214px}
    """
    for k in range(1,25):
        t = k / 24
        w = t*t*(3-2*t)
        for name, frames in poses.items():
            yield f'@keyframes {name}{k}{{'
            for pct,dx,dy,deg in frames:
                yield (f'{pct}%{{transform:translate({dx*w:.2f}px,{dy*w:.2f}px) '
                       f'rotate({deg*w:.2f}deg)}}')
            yield '}'
    yield """@media(prefers-reduced-motion:no-preference){
      .lock{animation:breeze 2.35s ease-in-out infinite}
      .whiskers{animation:twitch 2.1s ease-in-out infinite}
      .eye{animation:blink 8s ease-in-out infinite}
      .joint{animation:var(--look) 8s ease-in-out infinite}
    }
    """
    # The same illustration is embedded inline on Pages and as an image in the README.
    for selector, media in [("#cat.happy ", "all"), ("", "(min-width:239px)")]:
        root = "svg.card " if not selector else selector
        yield f"""@media {media}{{
          {root}.eye{{animation:none;transform:scaleY(.02)}}
          {root}.heart{{opacity:1;transform:translate(254px,75px)}}
        }}
        @media {media} and (prefers-reduced-motion:no-preference){{
          {root}.joint{{animation:var(--rub) 2.85s ease-in-out infinite}}
          {root}.heart{{animation:heart 2.85s ease-out infinite}}
        }}"""
    yield "</style>"


def joint(k):
    return f'<g class="joint" style="--look:look{k};--rub:rub{k}">'


def stipple(bands):
    for i, dots in sorted(bands.items()):
        t = i/31
        color = "#{:02x}{:02x}{:02x}".format(int(20+145*t), int(32+218*t), int(58+180*t))
        yield f'<path d="{"".join(dots)}" stroke="{color}" stroke-width="{1.27+1.68*t:.2f}"/>'


def portrait(user):
    p = cfg["portrait"]
    raw = fetch(user["avatar_url"]).content if p["source"] == "avatar" else Path(p["source"]).read_bytes()
    im = ImageOps.fit(Image.open(BytesIO(raw)).convert("L"), (100, 100))
    soft = im.filter(ImageFilter.GaussianBlur(p["background_blur"]))
    sharp = im.filter(ImageFilter.UnsharpMask(radius=1.6, percent=135, threshold=2))
    detail = ImageChops.difference(im, soft).filter(ImageFilter.GaussianBlur(2))
    eyes = p["eyes"] if sha256(raw).hexdigest() == p["eye_photo"] else []
    silhouette = Image.new("1", im.size)
    outline = [(0,67),(7,57),(12,47),(17,42),(22,38),(26,32),(31,32),
               (33,22),(39,24),(43,21),(54,21),(62,19),(75,20),(72,26),
               (77,34),(81,45),(80,55),(82,62),(79,66),(74,71),(64,74),
               (60,79),(58,86),(61,96),(65,100),(0,100)]
    if eyes:
        ImageDraw.Draw(silhouette).polygon(outline, fill=1)
    perimeter = silhouette.convert("L").filter(ImageFilter.MaxFilter(13))
    layers = defaultdict(lambda: defaultdict(list))
    for y in range(100):
        for x in range(100):
            point = x,y
            weight = min(1, detail.getpixel(point)/10)
            t = max(0, min(1, (sharp.getpixel(point)-22)/131))
            haze = .25 + soft.getpixel(point)/720
            weight *= min(1, max(.12, (152-soft.getpixel(point))/52))
            value = weight*t + (1-weight)*haze
            dot = f"M{28+x*3} {28+y*3}h.01"
            if eyes:
                # Paint the continuation of the diffuse background behind the moving coat.
                sky = .35+.18*(1-x/100)+.025*math.sin(x/10+y/6)
                if not perimeter.getpixel(point):
                    sky = .4*value+.6*sky
                layers["sky"][round(31*sky)].append(dot)
                if not silhouette.getpixel(point):
                    continue
            # Diagonal sections of the ruff flex toward the planted chest.
            # The face, chin, eye highlights and whisker roots travel as one.
            k = min(24,max(0,round((99-y+.34*(x-56))*.96))) if eyes else 0
            layer = k
            for n,(cx,cy,rx,ry,slope) in enumerate(eyes):
                u,v = (x-cx)/rx,(y-cy-slope*(x-cx))/ry
                if u*u+v*v>1.22:
                    continue
                seam = .28-.48*u*u
                coat = soft.getpixel((x,round(cy-ry-2)))/220
                lid = .03 if abs(v-seam)<.17 else coat+(.21 if .17<v-seam<.48 else 0)
                layers[24][round(31*lid)].append(dot)
                layer = f"eye{n}"
                value = .04+(.26+.16*v)*max(0,(u*u+v*v-.36)*1.55)+.24*value
                if n==0 and (u+.23)**2+(v+.37)**2<.044:
                    value = 1
                break
            layers[layer][min(31,round(31*value))].append(dot)
    yield from motion()
    yield '<g id="portrait">'
    yield '<clipPath id="frame"><rect x="26" y="26" width="301" height="301" rx="22"/></clipPath>'
    yield '<g clip-path="url(#frame)" stroke-linecap="round">'
    yield '<radialGradient id="mist" cx="32%" cy="25%" r="85%"><stop stop-color="#467a84"/><stop offset="1" stop-color="#182c40"/></radialGradient>'
    yield '<rect class="mist" x="26" y="26" width="301" height="301" fill="url(#mist)"/>'
    yield '<g class="backdrop">'
    yield from stipple(layers["sky"])
    yield '</g>'
    # Use the very same moving paths to back the dots. A fixed cutout would
    # leave a dark sliver along the shoulder when the cat looks up.
    yield '<defs>'
    for k in range(25):
        for i,dots in sorted(layers[k].items()):
            yield f'<path id="coat{k}_{i}" d="{"".join(dots)}"/>'
    yield '</defs>'
    for under in [True,False]:
        yield '<g class="base">' if under else '<g class="dots">'
        for k in range(25):
            if k:
                yield joint(k)
            for i in sorted(layers[k]):
                t = i/31
                color = "#0c1524" if under else "#{:02x}{:02x}{:02x}".format(int(20+145*t), int(32+218*t), int(58+180*t))
                width = 4.9 if under else 1.54+1.46*t
                yield f'<use href="#coat{k}_{i}" stroke="{color}" stroke-width="{width:.2f}"/>'
            if k:
                yield '</g>'
        yield '</g>'
    yield joint(24)
    for n,(cx,cy,rx,ry,slope) in enumerate(eyes):
        angle = math.degrees(math.atan(slope))
        x,y = 28+cx*3,28+(cy+.18*ry)*3
        yield f'<g transform="rotate({angle} {x} {y})"><g class="eye" style="transform-origin:{x}px {y}px"><g transform="rotate({-angle} {x} {y})">'
        yield from stipple(layers[f"eye{n}"])
        yield "</g></g></g>"
    if eyes:
        yield from wisps()
    yield '</g>'
    if eyes:
        yield '<path class="heart" fill="#ff8ca9" d="M0 10C-24 -4 -11 -20 0 -9C11 -20 24 -4 0 10Z"/>'
    yield '</g></g>'


def profile(user):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" class="card" width="236" height="236" '
            f'viewBox="26 26 301 301"><title>{escape(login)}</title>\n'
            + rect(26,26,301,301,bg,22)+"\n"+"\n".join(part.rstrip() for part in portrait(user))+'\n</svg>\n').encode()


def info(user,stats):
    out = [label(31,48,"HELLO, I'M",mint,15,True),
           label(29,107,login,white,47,True),
           label(31,148," ".join((user.get("bio") or "").split())[:37],muted,17),
           rect(31,177,434,1,"#2a364d")]
    for x,(n,title) in zip([31,193,321],stats):
        out += [label(x,222,f"{n:,}",mint,25,True), label(x,248,title,muted,15)]
    out.append('<path d="M407 54l4 13 13 4-13 4-4 13-4-13-13-4 13-4Z M446 36l2 7 7 2-7 2-2 7-2-7-7-2 7-2Z" fill="#c3aeff"/>')
    compact = [label(31,76,login,white,58,True),
               label(31,131," ".join((user.get("bio") or "").split())[:27],muted,25)]
    for x,(n,title) in zip([31,190,340],stats):
        compact += [label(x,220,f"{n:,}",mint,44,True),
                    label(x,267,{"Repositories":"Repos","Public commits":"Commits"}.get(title,title),muted,27)]
    return svg(496,314,login,[
        '<style>.small{display:none}@media(max-width:265px){.small{display:inline}.full{display:none}}</style>',
        '<g class="full" transform="translate(0 16)">',*out,'</g>',
        '<g class="small">',*compact,'</g>']).replace(
        b'width="496" height="314"', b'width="416" height="263"', 1)


def purr():
    out = ["""<style>@keyframes pulse{50%{transform:scaleY(.25)}}
    @media(prefers-reduced-motion:no-preference){.bar{transform-origin:0 14px;animation:pulse .68s ease-in-out infinite}}</style>"""]
    for x in [20,178]:
        for i,h in enumerate([4,8,15,11,6,13,8,4]):
            out.append(f'<g class="bar" style="animation-delay:-{i*.12}s">{rect(x+6*i,14-h/2,3,h,mint,1.5)}</g>')
    out.append(label(122,19,"purrrrr ♡",white,14,True,"middle"))
    return svg(250,28,"Purring",out)


def wisps():
    rng = random.Random(7)
    # Each lock has its own root, length and phase. Short strokes break the contour.
    for x,y,dx,dy in [(104,145,-14,-17),(112,135,-10,-20),(123,130,-15,-17),
                      (134,111,-5,-25),(145,106,-7,-22),(155,105,-6,-25),
                      (166,99,-8,-21),(177,98,-5,-19),(189,98,-3,-17),
                      (202,98,4,-19),(216,96,8,-15),(231,98,15,-13),
                      (243,110,14,-12),(254,136,10,-9),(243,240,9,9),
                      (228,246,9,13),(211,252,10,11),(202,259,8,15)]:
        delay = rng.uniform(-3,0)
        yield f'<g class="lock" style="transform-origin:{x}px {y}px;animation-delay:{delay:.2f}s" fill="none">'
        for j in range(7):
            k = rng.uniform(.44,1.18)
            a,b = x+rng.randint(-5,5), y+rng.randint(-3,3)
            c = rng.choice(["#305669","#347482","#519b9c","#72beba"])
            yield (f'<path d="M{a} {b}q{dx*k*.83:.1f} {dy*k*.26:.1f} {dx*k:.1f} {dy*k:.1f}" '
                   f'stroke="{c}" opacity="{rng.uniform(.44,.9):.2f}" stroke-width="1.5" stroke-dasharray=".3 2.1"/>')
        yield "</g>"
    yield '<g class="whiskers" fill="none" stroke="#95e7db" stroke-width="1.25" stroke-dasharray=".6 2.3" opacity=".73">'
    for i in range(4):
        yield f'<path d="M{249+i*2} {224+i*3}q-37 {i*3-8} {-74+i*7} {i*11-3}"/>'
        yield f'<path d="M269 {223+i*2}q20 {i*3-6} 45 {i*9-5}"/>'
    yield "</g>"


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
    files = {"profile": profile(user), "info": info(user,stats), "purr": purr(), "activity": heatmap(days)}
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
    # Linking into a closed disclosure lets browsers open it on the image click.
    # Keep the target above the portrait so fragment scrolling never hides the cat.
    readme = (f'<div align="center"><table><tr>\n<td align="center" valign="middle">'
              + '<div><details><summary>🐾 摸摸头</summary><a name="purr"></a>'
              + f'<a href="#user-content-purr"><img width="100%" alt="Purrr" src="{src("purr")}"></a></details></div>\n'
              + f'<a href="#user-content-purr"><img width="100%" alt="{login} · 摸摸头" src="{src("profile")}"></a></td>\n'
              + f'<td align="center"><a href="{url}"><img width="100%" alt="{login} · GitHub" src="{src("info")}"></a></td>\n</tr></table></div>\n\n'
              + '<p align="center">' + ' &nbsp; '.join(buttons) + '</p>\n\n'
              + f'<a href="#user-content-year"><img width="100%" alt="GitHub contributions" src="{src("activity")}"></a>\n\n'
              + f'<details><summary>Year in review</summary><a name="year"></a>\n\n{active} active days · Busiest day: {best} ({days[best][1]} contributions)\n\n</details>\n')
    Path("assets").mkdir(exist_ok=True)
    for key, data in files.items():
        Path(f"assets/{key}.svg").write_bytes(data)
    Path("README.md").write_bytes(readme.encode())
    build_page(files["profile"].decode(), user, stats, days)


def build_page(card, user, stats, days):
    # Inline the generated portrait so the page can animate individual eyelids.
    portrait_svg = card[card.index("<style>"):card.index("</svg>")]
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
