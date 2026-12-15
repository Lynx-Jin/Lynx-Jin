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
    stats = (user["public_repos"],
             sum(r["stargazers_count"] for r in repos if not r["fork"]),
             search["total_count"])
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
    # All body sections share the action beats. Weight falls off toward the ground.
    frames = [
        (0,0,0,0),(4,4,-6,-6),(9,7,-11,-12),(13,10,0,1),
        (16,-5,8,6),(18,9,-7,-8),(20,4,-2,-3),(23,-3,7,6),
        (25,7,-8,-9),(26.5,-5,0,5),(28,3,-2,-6),(29,0,0,1),
        (32,0,-6,-5),(35,-5,12,6),(38,2,-7,-3),(42,0,7,1),
        (51,0,3,0),(58,0,8,1),(63,2,-4,-2),(66,0,12,6),
        (69,-2,-6,-4),(72,0,1,1),(76,1,-3,-3),(81,1,6,6),
        (85,6,15,14),(88,5,11,11),(91,6,16,15),(94,6,12,12),
        (96,6,15,14),(98,-2,-4,-4),(100,0,0,0)
    ]
    yield """<style>
    .joint{transform-origin:149px 214px}
    .lift,.roll{transform-origin:182px 175px}
    .magic{opacity:0;transform-origin:144px 218px}
    .whiskers{transform-origin:263px 225px}
    .aura,.dream,.heart,.meteor{opacity:0}
    .moth{transform:translate(331px,153px)}
    .paw{transform-origin:161px 343px;transform:rotate(73deg);opacity:0}
    .wing{transform-origin:0 0}
    @keyframes lift {
      0%,35%,65%,100%{transform:translate(0,0) scale(1)}
      35%{animation-timing-function:cubic-bezier(.17,.71,.34,1)}
      40%{transform:translate(-20px,-63px) scale(.72)}
      44%{transform:translate(-96px,-49px) scale(.7)}
      53%{transform:translate(126px,-55px) scale(.74)}
      56%{transform:translate(143px,-32px) scale(.74)}
      61%{transform:translate(12px,-65px) scale(.73);animation-timing-function:cubic-bezier(.55,0,.9,.6)}
    }
    @keyframes roll {
      0%,40%{transform:rotate(0deg)}
      42%{transform:rotate(-18deg);animation-timing-function:cubic-bezier(.32,0,.68,1)}
      53%{transform:rotate(372deg)}
      57%{transform:rotate(350deg)}
      63%,100%{transform:rotate(360deg)}
    }
    @keyframes portal {
      0%,35%,65%,100%{opacity:0;transform:scale(.33)}
      39%,61%{opacity:1;transform:scale(1)}
    }
    @keyframes drift {
      0%{opacity:0;transform:translateY(15px) scale(.3)}
      40%{opacity:1}100%{opacity:0;transform:translateY(-32px) scale(1.25)}
    }
    @keyframes stream {to{stroke-dashoffset:-60}}
    @keyframes brighten{0%,35%,65%,100%{opacity:0}40%,61%{opacity:1}}
    @keyframes blink {
      0%,2%,4%,24%,26%,34%,37%,64%,68%,80%,98%,100%{transform:scaleY(1)}
      3%,25%,35%,66%,83%,96%{transform:scaleY(.02)}
    }
    @keyframes breeze{0%,100%{transform:rotate(-7deg)}50%{transform:rotate(14deg)}}
    @keyframes twitch{0%,100%{transform:rotate(3deg)}50%{transform:rotate(-6deg)}}
    @keyframes heart{
      0%,68%,80%,100%{opacity:0;transform:translate(244px,125px) scale(.3)}
      71%{opacity:1;transform:translate(258px,91px) scale(1)}
      76%{opacity:.85;transform:translate(275px,54px) scale(1.18)}
      79%{opacity:0;transform:translate(278px,44px) scale(1.25)}
    }
    @keyframes chase{
      0%,100%{transform:translate(331px,153px) rotate(10deg)}
      6%{transform:translate(296px,126px) rotate(-14deg)}
      9%{transform:translate(337px,94px) rotate(23deg)}
      14%{transform:translate(287px,194px) rotate(-17deg)}
      18%{transform:translate(304px,171px) rotate(4deg)}
      21%{transform:translate(371px,129px) rotate(39deg)}
      24%{transform:translate(318px,216px) rotate(-25deg)}
      27%{transform:translate(375px,110px) rotate(28deg)}
      34%{transform:translate(482px,52px) rotate(45deg)}
      75%{transform:translate(485px,215px) rotate(-35deg)}
      86%{transform:translate(364px,209px) rotate(17deg)}
      92%{transform:translate(303px,236px) rotate(-15deg)}
      96%{transform:translate(279px,232px) rotate(0deg)}
    }
    @keyframes flap {0%,100%{transform:scaleX(1)}50%{transform:scaleX(.24)}}
    @keyframes bat {
      0%,13%,30%,100%{transform:rotate(73deg);opacity:0}
      15%,27%{opacity:1}
      16%{transform:rotate(49deg)}
      18%{transform:rotate(-8deg)}
      21%{transform:rotate(32deg)}
      24%{transform:rotate(5deg)}
      26%{transform:rotate(28deg)}
    }
    @keyframes nap{
      0%,82%,97%,100%{opacity:0;transform:translate(268px,162px) scale(.4)}
      86%{opacity:1;transform:translate(292px,140px) scale(.72)}
      93%{opacity:1;transform:translate(312px,110px) scale(1)}
      96%{opacity:0;transform:translate(322px,89px) scale(1.12)}
    }
    @keyframes twinkle{0%,100%{opacity:.28}50%{opacity:1}}
    @keyframes shooting{
      0%,28%{opacity:0;transform:translate(0,0)}
      29%{opacity:1}34%,100%{opacity:0;transform:translate(-182px,86px)}
    }
    @media(max-width:480px){.dots use{stroke-width:2.85}}
    """
    for k in range(1,25):
        t = k/24
        w = t*t*(3-2*t)
        yield f'@keyframes look{k}{{'
        for pct,dx,dy,deg in frames:
            yield (f'{pct}%{{transform:translate({dx*w:.2f}px,{dy*w:.2f}px) '
                   f'rotate({deg*w:.2f}deg)}}')
        yield '}'
    yield '@media(prefers-reduced-motion:no-preference){'
    for part,key in [('lift','lift'),('roll','roll'),('magic','portal'),('aura','brighten'),
                     ('eye','blink'),('paw','bat'),('moth','chase'),('heart','heart'),
                     ('dream','nap'),('meteor','shooting'),('joint','var(--look)')]:
        yield f'.{part}{{animation:{key} 18s ease-in-out infinite}}'
    yield """
      .dust{animation:drift 1.5s ease-out infinite}
      .orbit{animation:stream 1.4s linear infinite}
      .lock{animation:breeze 2.35s ease-in-out infinite}
      .whiskers{animation:twitch 2.1s ease-in-out infinite}
      .wing{animation:flap .29s ease-in-out infinite}
      .star{animation:twinkle 3.6s ease-in-out infinite}
    }
    </style>"""


def night(stats):
    # Public activity seeds the sky. Bound the output size for large accounts.
    repos,stars,commits = stats
    rng = random.Random(login)
    yield """<defs>
    <radialGradient id="skywash" cx="38%" cy="59%" r="70%">
      <stop stop-color="#255863"/><stop offset=".52" stop-color="#192f49"/><stop offset="1" stop-color="#0c1021"/>
    </radialGradient>
    <radialGradient id="glow"><stop stop-color="#e5daff" stop-opacity=".45"/><stop offset="1" stop-color="#a88aff" stop-opacity="0"/></radialGradient>
    <pattern id="screen" width="3" height="3" patternUnits="userSpaceOnUse" x="1" y="1">
      <circle cx="1.5" cy="1.5" r=".68" fill="#93d3e0" opacity=".25"/>
    </pattern>
    <path id="spark" d="M0 -6L1 -1 6 0 1 1 0 6 -1 1 -6 0 -1 -1Z"/>
    </defs>
    <path fill="url(#skywash)" d="M-80 12H458V326H-80Z"/>
    <path fill="url(#screen)" d="M-80 12H458V326H-80Z"/>
    <circle cx="-15" cy="72" r="63" fill="url(#glow)"/>
    <path d="M-9 49A23 23 0 1 0 7 81A21 21 0 0 1 -9 49" fill="#fee5b9"/>"""
    for _ in range(85+min(commits,180)):
        x,y = rng.randrange(-78,456),rng.randrange(13,325)
        yield f'<circle cx="{x}" cy="{y}" r="{rng.uniform(.28,.94):.2f}" fill="#d4e5ff" opacity="{rng.uniform(.28,.85):.2f}"/>'
    for i in range(7+min(stars,18)):
        x,y = rng.randrange(-60,440),rng.randrange(32,296)
        yield (f'<use href="#spark" class="star" x="{x}" y="{y}" fill="{[mint,violet,"#ffdc9d"][i%3]}" '
               f'style="animation-delay:-{rng.random()*3:.2f}s"/>')
    points = [(323,64),(348,48),(365,63),(391,54),(412,76),(430,75),(436,94)]
    points = points[:min(len(points),max(3,repos))]
    yield '<polyline fill="none" stroke="#a3abd6" stroke-opacity=".6" stroke-width=".8" points="' + ' '.join(f'{x},{y}' for x,y in points)+'"/>'
    for x,y in points:
        yield f'<circle cx="{x}" cy="{y}" r="1.9" fill="#efe7ff"/>'
    yield """<g class="meteor"><path d="M336 49l96 -40 -93 44Z" fill="#a3ecff" opacity=".7"/><use href="#spark" x="336" y="51" fill="white"/></g>"""
    for i,color in enumerate(["#172c49","#102137","#0c172c"]):
        path = "M-80 326"
        for x in range(-80,464,6):
            y = 260+20*i+13*math.sin(x/39+i*2)+rng.uniform(-3,3)
            path += f"L{x} {y:.1f}"
        yield f'<path d="{path}V326Z" fill="{color}" opacity=".9"/>'


def butterfly():
    yield '<g class="moth"><circle r="36" fill="url(#glow)"/>'
    for side in [1,-1]:
        yield f'<g transform="scale({side} 1)"><g class="wing">'
        yield """<path d="M0 0Q-8 -15 -21 -15Q-24 -2 -9 2Q-16 3 -13 11Q-4 15 0 1" fill="#ffc57b"/>
        <path d="M-1 1L-19 -12Q-17 -2 -1 1M-2 2L-11 9Q-5 12 -2 2" fill="#fa8799"/>
        <circle cx="-17" cy="-11" r="1.7" fill="#fff4ce"/></g>
        <path d="M0 -3Q-1 -8 -5 -8" stroke="#fff0c3" stroke-width="1.2" fill="none"/></g>"""
    yield """<path stroke="#fff2cd" stroke-width="3" d="M0 -3V6"/></g>
    <g class="dream" stroke="#d4c5ff" stroke-width="3" fill="none" stroke-linejoin="round">
      <path d="M0 0h8l-8 9h8M14 -13h12l-12 14h12M34 -31h15l-15 18h15"/>
    </g>"""


def forepaw():
    # Pivot below the bottom of the frame. The second swing follows the moth down.
    yield """<g class="paw">
      <path fill="#142638" stroke="#619d9d" stroke-width="1.4"
        d="M148 397Q173 278 254 213Q261 184 278 192Q290 181 299 196Q313 193 311 212Q309 235 281 248Q227 319 216 388Z"/>
      <path d="M150 392Q171 285 260 215Q269 187 280 195Q301 181 308 209Q309 235 277 245Q211 326 210 368Z" fill="url(#screen)"/>
      <path d="M265 215Q280 218 284 232M284 198L288 208M300 200L301 209M236 240l26 12M222 253l24 10M204 269l23 11" stroke="#578091" stroke-width="4" fill="none" stroke-dasharray="1 3"/>
      <g fill="#da94ab"><ellipse cx="271" cy="204" rx="5" ry="7"/><ellipse cx="289" cy="198" rx="5" ry="7"/>
      <ellipse cx="302" cy="212" rx="5" ry="7"/><path d="M271 224Q274 211 283 219Q298 221 287 232Q279 239 271 224"/></g>
    </g>"""



def joint(k):
    return f'<g class="joint" style="--look:look{k}">'


def stipple(bands):
    for i, dots in sorted(bands.items()):
        t = i/31
        color = "#{:02x}{:02x}{:02x}".format(int(20+145*t), int(32+218*t), int(58+180*t))
        yield f'<path d="{"".join(dots)}" stroke="{color}" stroke-width="{1.27+1.68*t:.2f}"/>'


def portrait(user,stats):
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
    # The head includes both cheeks and ears. Reconstruct the hidden shoulder
    # underneath it so it can lift off without leaving a head-shaped hole.
    head = Image.new("1", im.size)
    if eyes:
        ImageDraw.Draw(head).polygon([
            (16,45),(22,34),(26,31),(32,29),(32,16),(79,16),(86,42),(86,67),
            (74,71),(64,74),(56,77),(47,77),(37,74),(28,68),(21,61),
            (17,56),(15,51)
        ], fill=1)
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
            if eyes and (not silhouette.getpixel(point) or (x==0 and y<67)):
                continue
            # Diagonal sections of the ruff flex toward the planted chest.
            # The face, chin, eye highlights and whisker roots travel as one.
            k = min(24,max(0,round((99-y+.34*(x-56))*.96))) if eyes else 0
            layer = k
            if eyes and not head.getpixel(point):
                shoulder = 56+.013*(x-23)**2
                if x<27 and (y < shoulder or y<67-.98*x):
                    continue
                if x<27 and y < shoulder+2:
                    value = .44+.075*math.sin(x*1.5)
            if head.getpixel(point):
                layer = 25
                top = 56 + .010*(x-23)**2
                if y >= top and x <= 60:
                    coat = .22+.08*math.sin(x*.7+y*.35)+.035*math.sin(x*1.55-y)
                    coat += .24*math.exp(-(y-top)/2.3)
                    layers[k][round(31*coat)].append(dot)
            for n,(cx,cy,rx,ry,slope) in enumerate(eyes):
                u,v = (x-cx)/rx,(y-cy-slope*(x-cx))/ry
                if u*u+v*v>1.22:
                    continue
                seam = .28-.48*u*u
                coat = soft.getpixel((x,round(cy-ry-2)))/220
                lid = .03 if abs(v-seam)<.17 else coat+(.21 if .17<v-seam<.48 else 0)
                layers[25][round(31*lid)].append(dot)
                layer = f"eye{n}"
                value = .04+(.26+.16*v)*max(0,(u*u+v*v-.36)*1.55)+.24*value
                if n==0 and (u+.23)**2+(v+.37)**2<.044:
                    value = 1
                break
            layers[layer][min(31,round(31*value))].append(dot)
    if eyes:
        # Continue the cropped coat beyond the original photograph.
        for x in range(-38,0):
            edge = 67 - .89*x + .008*x*x
            for y in range(math.ceil(edge),100):
                tone = .24+.08*math.sin(.34*y+.52*x)+.045*math.cos(.92*y-.32*x)
                tone += .33*math.exp(-(y-edge)/3)
                # Mirror and fade the photographed fur at the left seam.
                seam = min(1,-x/15)
                t = max(0,min(1,(sharp.getpixel((-x-1,y))-22)/131))
                tone = tone*seam+t*(1-seam)
                k = min(24,max(0,round((99-y+.34*(x-56))*.96)))
                layers[k][round(31*tone)].append(f"M{28+x*3} {28+y*3}h.01")
    yield from motion()
    yield '<g id="portrait">'
    yield '<clipPath id="frame"><rect x="-80" y="12" width="538" height="314" rx="12"/></clipPath>'
    yield '<g clip-path="url(#frame)" stroke-linecap="round">'
    yield from night(stats)
    # Use the very same moving paths to back the dots. A fixed cutout would
    # leave a dark sliver along the shoulder when the cat looks up.
    yield '<defs>'
    for k in range(26):
        for i,dots in sorted(layers[k].items()):
            yield f'<path id="coat{k}_{i}" d="{"".join(dots)}"/>'
    yield '</defs>'
    yield from coat_layers(layers, range(25))
    if eyes:
        yield from stardust()
        yield '<g class="lift">'
        yield '<radialGradient id="halo"><stop stop-color="#72fbdb" stop-opacity=".94"/><stop offset="1" stop-color="#73fcea" stop-opacity="0"/></radialGradient>'
        yield '<circle class="aura" cx="182" cy="175" r="135" fill="url(#halo)"/>'
        yield '<g class="roll">'
        yield joint(24)
        yield from coat_layers(layers, [25])
        # A wider highlight at small airborne sizes keeps the dot texture legible.
        yield '<g class="aura">'
        for i in sorted(layers[25]):
            t = i/31
            color = "#{:02x}{:02x}{:02x}".format(int(24+167*t),int(40+215*t),int(66+182*t))
            yield f'<use href="#coat25_{i}" stroke="{color}" stroke-width="{2.95+1.25*t:.2f}"/>'
        yield '</g>'
    for n,(cx,cy,rx,ry,slope) in enumerate(eyes):
        angle = math.degrees(math.atan(slope))
        x,y = 28+cx*3,28+(cy+.18*ry)*3
        yield f'<g transform="rotate({angle} {x} {y})"><g class="eye" style="transform-origin:{x}px {y}px"><g transform="rotate({-angle} {x} {y})">'
        yield from stipple(layers[f"eye{n}"])
        yield "</g></g></g>"
    if eyes:
        yield from wisps()
        yield '</g></g></g>'
    if eyes:
        yield '<path class="heart" fill="#ff8ca9" d="M0 10C-24 -4 -11 -20 0 -9C11 -20 24 -4 0 10Z"/>'
        yield from forepaw()
        yield from butterfly()
    yield '</g></g>'


def coat_layers(layers, indices):
    for under in [True,False]:
        yield '<g class="base">' if under else '<g class="dots">'
        for k in indices:
            if 0 < k < 25:
                yield joint(k)
            for i in sorted(layers[k]):
                t = i/31
                color = "#0c1524" if under else "#{:02x}{:02x}{:02x}".format(int(20+145*t), int(32+218*t), int(58+180*t))
                width = 4.9 if under else 1.54+1.46*t
                yield f'<use href="#coat{k}_{i}" stroke="{color}" stroke-width="{width:.2f}"/>'
            if 0 < k < 25:
                yield '</g>'
        yield '</g>'


def stardust():
    yield '<g class="magic">'
    yield '<ellipse cx="144" cy="218" rx="60" ry="10" fill="#152c40" stroke="#72ebd1" stroke-width="2"/>'
    yield '<ellipse class="orbit" cx="144" cy="218" rx="73" ry="16" fill="none" stroke="#c1acff" stroke-width="2.5" stroke-dasharray="14 6"/>'
    for i,(x,y) in enumerate([(78,179),(116,200),(141,198),(177,202),(212,188),
                              (242,172),(63,112),(267,91),(281,149),(92,74)]):
        r = 5+i%5
        color = [mint,"#fdd481",violet][i%3]
        yield (f'<g transform="translate({x} {y})"><path class="dust" fill="{color}" '
               f'style="animation-delay:-{i*.37:.2f}s" d="M0 {-r}L2 -2 {r} 0 2 2 0 {r} -2 2 {-r} 0 -2 -2Z"/></g>')
    yield '</g>'


def profile(user,stats):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="1076" height="628" '
            'viewBox="-80 12 538 314"><title>Cat under the stars</title>\n'
            + "\n".join(part.rstrip() for part in portrait(user,stats))+'\n</svg>\n').encode()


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
    files = {"profile": profile(user,stats), "activity": heatmap(days)}

    def image(name,alt):
        digest = sha256(files[name]).hexdigest()[:16]
        src = f"https://raw.githubusercontent.com/{login}/{login}/main/assets/{name}.svg?v={digest}"
        return f'<img width="100%" alt="{alt}" src="{src}">'

    readme = image("profile","A cat chasing a butterfly under the stars") + "\n\n" + image("activity","GitHub contributions") + "\n"
    Path("assets").mkdir(exist_ok=True)
    for key, data in files.items():
        Path(f"assets/{key}.svg").write_bytes(data)
    Path("README.md").write_bytes(readme.encode())
    build_page(files["profile"].decode(), days)


def build_page(card, days):
    # Inline the generated portrait so the page can animate individual eyelids.
    portrait_svg = card[card.index("<style>"):card.index("</svg>")]
    values = {
        "login": escape(login), "portrait": portrait_svg, "url": escape(url),
        "days": json.dumps([[str(d), *days[d]] for d in sorted(days)]),
    }
    page = Path("play.html").read_text(encoding="utf-8")
    page = re.sub(r"@@(\w+)@@", lambda m: values[m[1]], page)
    Path("_site").mkdir(exist_ok=True)
    Path("_site/index.html").write_bytes(page.encode())


if __name__ == "__main__":
    main()
