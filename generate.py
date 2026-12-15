import calendar
from base64 import b64encode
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
    .moth{transform:translate(341px,182px)}
    .paw{transform-origin:147px 317px;transform:rotate(76deg);opacity:0}
    .wrist{transform-origin:150px 312px}
    .torso,.breath{transform-origin:112px 335px}
    @keyframes breathe{
      0%,100%{transform:scale(.995,.987)}
      45%{transform:scale(1.025,1.04)}
    }
    @keyframes sway{
      0%,100%{transform:rotate(0deg) scale(1)}
      9%{transform:rotate(3deg) scale(1.015,1.045)}
      14%{transform:rotate(-3deg) scale(1.03,.95)}
      18%{transform:rotate(5deg) scale(1,1.065)}
      21%{transform:rotate(-2deg) scale(1.04,.965)}
      24%{transform:rotate(5deg) scale(1.01,1.025)}
      28%{transform:rotate(-2deg) scale(1.01,1)}
      35%{transform:rotate(-3deg) scale(1.08,.89)}
      38%{transform:rotate(2deg) scale(.97,1.085)}
      43%{transform:rotate(-3deg) scale(1.04,.945)}
      55%{transform:rotate(4deg) scale(1,.99)}
      62%{transform:rotate(1deg) scale(1,1.04)}
      66%{transform:rotate(2deg) scale(1.08,.895)}
      69%{transform:rotate(-2deg) scale(.98,1.055)}
      74%{transform:rotate(0deg) scale(1)}
      85%,95%{transform:rotate(4deg) scale(1.04,.95)}
      98%{transform:rotate(-1deg) scale(1,1.03)}
    }
    @keyframes flick{
      0%,15%,30%,100%{transform:rotate(0deg)}
      18%{transform:rotate(-3deg)}
      21%{transform:rotate(4deg)}
      24%{transform:rotate(-1deg)}
    }
    .wing{transform-origin:0 0}
    @keyframes lift {
      0%,35%,65%,100%{transform:translate(0,0) scale(1)}
      35%{animation-timing-function:cubic-bezier(.17,.71,.34,1)}
      40%{transform:translate(-20px,-63px) scale(.72)}
      44%{transform:translate(-50px,-53px) scale(.7)}
      53%{transform:translate(137px,-28px) scale(.74)}
      56%{transform:translate(167px,35px) scale(.74)}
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
      0%,100%{transform:translate(341px,182px) rotate(10deg)}
      6%{transform:translate(290px,161px) rotate(-14deg)}
      9%{transform:translate(291px,91px) rotate(23deg)}
      14%{transform:translate(287px,194px) rotate(-17deg)}
      18%{transform:translate(304px,171px) rotate(4deg)}
      21%{transform:translate(383px,171px) rotate(39deg)}
      24%{transform:translate(320px,224px) rotate(-25deg)}
      27%{transform:translate(433px,130px) rotate(28deg)}
      34%{transform:translate(563px,52px) rotate(45deg)}
      75%{transform:translate(558px,215px) rotate(-35deg)}
      86%{transform:translate(364px,209px) rotate(17deg)}
      92%{transform:translate(303px,236px) rotate(-15deg)}
      96%{transform:translate(279px,232px) rotate(0deg)}
    }
    @keyframes flap {0%,100%{transform:scaleX(1)}50%{transform:scaleX(.24)}}
    @keyframes bat {
      0%,13%,30%,100%{transform:rotate(73deg);opacity:0}
      15%,27%{opacity:1}
      16%{transform:rotate(49deg)}
      18%{transform:rotate(2deg)}
      21%{transform:rotate(32deg)}
      24%{transform:rotate(8deg)}
      26%{transform:rotate(28deg)}
    }
    @keyframes nap{
      0%,82%,97%,100%{opacity:0;transform:translate(268px,162px) scale(.4)}
      86%{opacity:1;transform:translate(256px,122px) scale(.72)}
      93%{opacity:1;transform:translate(271px,82px) scale(1)}
      96%{opacity:0;transform:translate(281px,64px) scale(1.12)}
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
                     ('eye','blink'),('torso','sway'),('wrist','flick'),('paw','bat'),('moth','chase'),('heart','heart'),
                     ('dream','nap'),('meteor','shooting'),('joint','var(--look)')]:
        yield f'.{part}{{animation:{key} 18s ease-in-out infinite}}'
    yield """
      .breath{animation:breathe 3.6s ease-in-out infinite}
      .dust{animation:drift 1.5s ease-out infinite}
      .orbit{animation:stream 1.4s linear infinite}
      .lock{animation:breeze 2.35s ease-in-out infinite}
      .whiskers{animation:twitch 2.1s ease-in-out infinite}
      .wing{animation:flap .29s ease-in-out infinite}
      .star{animation:twinkle 3.6s ease-in-out infinite}
    }
    </style>"""


def campus(stats):
    # Embed the backdrop so the README image makes no cross-origin requests.
    raw = Path(cfg["campus"]).read_bytes()
    data = b64encode(raw).decode("ascii")
    yield f'<image x="-80" y="12" width="538" height="314" preserveAspectRatio="xMidYMid slice" href="data:image/jpeg;base64,{data}"/>'
    yield """<defs>
    <linearGradient id="shade"><stop stop-color="#09172d" stop-opacity=".52"/>
    <stop offset=".58" stop-color="#121b34" stop-opacity=".18"/>
    <stop offset="1" stop-color="#182147" stop-opacity=".05"/></linearGradient>
    <radialGradient id="glow"><stop stop-color="#ffe6aa" stop-opacity=".75"/><stop offset="1" stop-color="#fbbfff" stop-opacity="0"/></radialGradient>
    <path id="spark" d="M0 -5L1 -1 5 0 1 1 0 5 -1 1 -5 0 -1 -1Z"/>
    </defs>
    <path fill="url(#shade)" d="M-80 12H458V326H-80Z"/>"""
    repos,stars,commits = stats
    rng = random.Random(login)
    for i in range(min(56, commits+repos)):
        x,y = rng.randrange(128,396),rng.randrange(16,65)
        yield f'<circle cx="{x}" cy="{y}" r="{rng.uniform(.25,.72):.2f}" fill="#dce9ff" opacity=".67"/>'
    for i in range(min(16,5+stars)):
        x,y = rng.randrange(-65,441),rng.randrange(205,306)
        yield f'<use href="#spark" x="{x}" y="{y}" fill="#ffda95" class="star" style="animation-delay:-{rng.random()*3:.2f}s"/>'
    yield '<g class="meteor"><path d="M330 22l69 -22 -68 24Z" fill="#a3ecff" opacity=".55"/><use href="#spark" x="330" y="22" fill="white"/></g>'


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
    # The foreleg is sampled on the portrait's 3-unit lattice. Coordinates u,v
    # run along/across the forearm and curve gently into the wrist.
    bands = defaultdict(list)
    rng = random.Random(42)
    toes = [(13,-25,10,8), (27,-10,12,9), (27,9,12,9), (14,25,10,8)]
    for x in range(70,340,3):
        for y in range(163,406,3):
            u = .8*(x-277)-.6*(y-218)
            v = .6*(x-277)+.8*(y-218)
            z = max(0,min(1,-u/185))
            centre = 10*math.sin(z*math.pi)-6*z
            radius = 23+15*z**1.5
            limb = math.hypot(min(0,u+155)/43,(v-centre)/radius) if u<0 else 2
            palm = math.hypot(u/33,v/34)
            beans = min(math.hypot((u-a)/rx,(v-b)/ry) for a,b,rx,ry in toes)
            dist = min(limb,palm,beans)
            if dist>1+rng.uniform(-.035,.035):
                continue
            fur = .035*math.sin(.54*u+.83*v)+rng.uniform(-.06,.06)
            tone = .34-.12*(v-centre)/radius+fur
            tone += .09*math.sin(.13*u+.27*v)*z
            tone += .29*max(0,(dist-.77)/.23)*(1-z*.86)
            if u < -25:
                tone -= .095*max(0,math.cos((u+.34*v)*.24))
            pad = min(math.hypot((u+7)/12,v/13),
                      math.hypot((u+12)/8,(abs(v)-10)/7))
            if min(beans/.64,pad)<1:
                tone = .62+.33*(1-min(beans/.64,pad))+fur
            elif min(beans/.72,pad/1.19)<1:
                tone = .09
            bands[max(0,min(31,round(tone*31)))].append(f"M{x} {y}h.01")
    yield '<g class="paw"><g class="wrist"><defs>'
    for i,dots in sorted(bands.items()):
        yield f'<path id="coat26_{i}" d="{"".join(dots)}"/>'
    yield '</defs>'
    yield from coat_layers({26:bands},[26])
    yield '</g></g>'


def shoulders(layers, im):
    # Extend the rounded back, chest and ruff underneath the face.
    # The upper ribs follow the shoulder, the lower chest takes less of its turn.
    rng = random.Random(118)
    for y in range(54,115):
        v = min(1,(y-54)/46)
        arc = math.sqrt(max(0,1-(1-v)**2))
        left = 25-67*arc+4*v*v+1.25*math.sin(.53*y)
        right = 25+40*arc+3*math.sin(v*math.pi)-3*math.exp(-((y-77)/6)**2)+.7*math.sin(.74*y)
        for x in range(round(left),round(right)+1):
            edge = min(x-left,right-x)
            flank = (x-left)/max(1,right-left)
            grain = rng.uniform(-.06,.06)+.038*math.cos(.78*x+.31*y)
            # Sample local coat texture from the photo, feather into the extension.
            px = min(54,abs(x))
            py = min(98,max(68, y+round(3*math.sin(.23*x))))
            raw = max(0,min(1,(im.getpixel((px,py))-26)/125))
            tone = .16+.41*raw+grain
            tone += .12*math.exp(-((flank-.82)/.13)**2)
            tone += .10*math.sin(.44*y-.15*x-.005*x*x)*math.exp(-((flank-.77)/.31)**2)
            tone += .32*math.exp(-max(0,edge)/2.3)
            tone -= .10*math.exp(-((y-73-.24*x)/4)**2)
            tone += .08*math.sin(.32*x-.52*y)*max(0,1-v)
            weight = (109-y+.13*(x-30))/44
            k = min(24,max(0,round(24*weight)))
            layer = layers[k]
            layer[min(31,max(0,round(tone*31)))].append(f"M{28+x*3} {28+y*3}h.01")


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
    # Keep the photographed cheeks and ears on the independent head layer.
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
            if eyes and not (head.getpixel(point) and silhouette.getpixel(point)):
                continue
            layer = 25 if eyes else 0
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
        shoulders(layers, sharp)
    yield from motion()
    yield '<g id="portrait">'
    yield '<clipPath id="frame"><rect x="-80" y="12" width="538" height="314" rx="12"/></clipPath>'
    yield '<g clip-path="url(#frame)" stroke-linecap="round">'
    yield from campus(stats)
    yield '<g transform="translate(-61 0)"><g class="breath"><g class="torso">'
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
    yield '</g></g>'
    if eyes:
        yield from butterfly()
    yield '</g>'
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
            'viewBox="-80 12 538 314"><title>Cat at the BUPT gate</title>\n'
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

    # Raw GitHub can cache the branch path independently of its query string.
    # Keep a previous snapshot while cached profile HTML still points to it.
    assets = Path("assets")
    assets.mkdir(exist_ok=True)
    def image(name, alt):
        data = files[name]
        digest = sha256(data).hexdigest()[:16]
        stable = assets / f"{name}.svg"
        snapshot = assets / f"{name}-{digest}.svg"
        if stable.exists() and stable.read_bytes() != data:
            old = stable.read_bytes()
            previous = assets / f"{name}-{sha256(old).hexdigest()[:16]}.svg"
            previous.write_bytes(old)
            for path in assets.glob(f"{name}-*.svg"):
                if path not in (previous, snapshot) and not path.is_symlink():
                    # Only retire unmodified, generator-owned snapshots.
                    actual = sha256(path.read_bytes()).hexdigest()[:16]
                    if path.name == f"{name}-{actual}.svg":
                        path.unlink()
        stable.write_bytes(data)
        snapshot.write_bytes(data)
        src = f"https://raw.githubusercontent.com/{login}/{login}/refs/heads/main/{snapshot.as_posix()}?v={digest}"
        return f'<img width="100%" alt="{alt}" src="{src}">'

    readme = image("profile","点阵猫在北京邮电大学校门前扑蝶") + "\n\n" + image("activity","GitHub contributions") + "\n"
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
