import calendar
import subprocess
import math
import random
from collections import defaultdict
import json
import os
import re
import time
from datetime import date, datetime, timezone, timedelta
import orbit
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
    now = datetime.now(orbit.beijing)
    this_day = now.date()
    target = cfg["orbit"]["suit_days"]
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)-timedelta(days=target)
    dates = defaultdict(int)
    for page_number in range(1,11):
        batch = fetch(api+"/search/commits",
                      q=f"author:{login} is:public author-date:>={start.isoformat()}",
                      per_page=100, page=page_number, sort="author-date", order="desc").json()
        if batch["incomplete_results"]:
            raise ValueError("Incomplete recent commit search")
        for item in batch["items"]:
            stamp = item["commit"]["author"]["date"]
            dates[datetime.fromisoformat(stamp.replace('Z','+00:00')).astimezone(orbit.beijing).date()] += 1
        if len(batch["items"])<100 or page_number*100 >= batch["total_count"]:
            break
    end = this_day if this_day in dates else this_day-timedelta(days=1)
    suit = all(end-timedelta(days=i) in dates for i in range(target))
    total = sum(n for _,n in days.values())
    milestones = cfg["orbit"]["milestones"]
    record = Path("assets/unlocks.json")
    past = json.loads(record.read_text()) if record.is_file() else {}
    unlocks = {"rank":max(past.get("rank",0),sum(total>=n for n in milestones)),
               "suit":suit or past.get("suit",False)}
    state = dict(unlocks, day=this_day, season=orbit.season(this_day), commits=dates[this_day],
                 followers=user["followers"], fish=next(r["stargazers_count"] for r in repos if r["name"]==login),
                 transit=this_day.toordinal()%cfg["orbit"]["wormhole_days"]==0)
    return stats, days, state


def rect(x, y, w, h, fill, radius=0):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}"/>'


def label(x, y, value, color=white, size=17, bold=False, anchor="start"):
    weight = 700 if bold else 400
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')


def smooth(poses):
    # Cubic Hermite interpolation keeps velocity through passing poses, while
    # leaving deliberate changes of direction and hold poses stationary.
    def slope(i, dim):
        if i == 0 or i == len(poses)-1:
            return 0
        a,b,c = poses[i-1:i+2]
        left = (b[dim]-a[dim])/(b[0]-a[0])
        right = (c[dim]-b[dim])/(c[0]-b[0])
        return 2*left*right/(left+right) if left*right>0 else 0

    for i,(a,b) in enumerate(zip(poses, poses[1:])):
        span = b[0]-a[0]
        steps = min(14, math.ceil(span*2))
        for j in range(steps):
            u = j/steps
            row = [round(a[0]+span*u,3)]
            for dim in range(1,len(a)):
                value = (a[dim]+(b[dim]-a[dim])*u*u*(3-2*u)
                         +span*u*(1-u)*((1-u)*slope(i,dim)-u*slope(i+1,dim)))
                row.append(round(value,3))
            yield row
    yield poses[-1]


def trajectory(name, poses):
    yield f'@keyframes {name}{{'
    for pct,x,y,deg in smooth(poses):
        yield f'{pct}%{{transform:translate({x}px,{y}px) rotate({deg}deg)}}'
    yield '}'


def motion():
    # Keep the neck, chest and shoulder movement on the same timeline.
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
      0%,35%,66%,100%{opacity:0;transform:scale(.33)}
      39%,62%{opacity:1;transform:scale(1)}
    }
    .tuck{transform-origin:144px 218px}
    @keyframes tuck {
      0%,35%,66%,100%{opacity:1;transform:scale(1)}
      37%,64%{opacity:.85;transform:scale(.94,.92)}
      41%,61%{opacity:0;transform:scale(.35,.08)}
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
    @keyframes flap {0%,100%{transform:scaleX(1)}50%{transform:scaleX(.24)}}
    @keyframes bat {
      0%,13%,30%,100%{transform:rotate(73deg);opacity:0}
      15%,27%{opacity:1}
      16%{transform:rotate(38deg)}
      18%{transform:rotate(2deg)}
      21%{transform:rotate(18deg)}
      24%{transform:rotate(5deg)}
      26%{transform:rotate(24deg)}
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
    .chest{transform-origin:120px 325px}
    """
    # A continuous shear around the planted chest couples the ribcage to the neck.
    # The browser interpolates the transforms at its own refresh rate.
    yield from trajectory("look", frames)
    yield from trajectory("chase", [
        (0, 341, 182, 10),
        (6, 290, 161, -14),
        (9, 291, 91, 23),
        (14, 287, 194, -17),
        (18, 304, 171, 4),
        (21, 383, 171, 39),
        (24, 320, 224, -25),
        (27, 433, 130, 28),
        # Fly above the contribution heading and turn in the open right corner.
        (33, 507, 41, 36),
        (43, 727, 34, 9),
        (49, 1010, 41, 32),
        (52, 1049, 64, 17),
        (55, 1023, 38, -24),
        (57, 1044, 53, 19),
        (60, 973, 46, -20),
        (66, 801, 34, -24),
        (76, 514, 45, -37),
        (81, 449, 134, -20),
        (86, 364, 209, 17),
        (92, 303, 236, -15),
        (96, 279, 232, 0),
        (100, 341, 182, 10),
    ])
    yield '@keyframes follow{'
    for pct,dx,dy,deg in smooth(frames):
        yield f'{pct}%{{transform:skewX({-.35*dx-.12*deg:.2f}deg) scaleY({1-dy/170:.3f})}}'
    yield '}'
    yield '@media(prefers-reduced-motion:no-preference){'
    for part,key in [('lift','lift'),('roll','roll'),('magic','portal'),('aura','brighten'),
                     ('eye','blink'),('torso','sway'),('wrist','flick'),('paw','bat'),('moth','chase'),('heart','heart'),
                     ('dream','nap'),('meteor','shooting'),('joint','look'),('chest','follow'),
                     ('tuck','tuck')]:
        easing = "linear" if part in ("joint", "chest", "moth") else "ease-in-out"
        yield f'.{part}{{animation:{key} 18s {easing} infinite}}'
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


def cosmos(stats, backdrop):
    yield backdrop
    yield """<defs>
    <radialGradient id="glow"><stop stop-color="#a5fce4" stop-opacity=".75"/><stop offset="1" stop-color="#4fcded" stop-opacity="0"/></radialGradient>
    <path id="spark" d="M0 -5L1 -1 5 0 1 1 0 5 -1 1 -5 0 -1 -1Z"/>
    </defs>"""
    repos,stars,commits = stats
    rng = random.Random(login)
    for i in range(min(56, commits+repos)):
        x,y = rng.randrange(-69,221),rng.randrange(16,125)
        yield f'<circle cx="{x}" cy="{y}" r="{rng.uniform(.25,.72):.2f}" fill="#dce9ff" opacity=".67"/>'
    glints = [(-37,71),(32,39),(213,63),(362,173),(242,287),
              (339,238),(287,271),(92,166),(-16,140),(375,293),
              (231,144),(184,36),(251,217),(26,167),(382,124),(57,86)]
    for x,y in glints[:5+stars]:
        color = rng.choice([mint,"#c6baff","#ffeaca"])
        yield f'<use href="#spark" x="{x}" y="{y}" fill="{color}" class="star" style="animation-delay:-{rng.random()*3:.2f}s"/>'
    yield '<g class="meteor"><path d="M220 24l69 -22 -68 24Z" fill="#a3ecff" opacity=".55"/><use href="#spark" x="220" y="24" fill="white"/></g>'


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
    points = []
    rng = random.Random(42)
    toes = [(9,-20,9,7), (21,-8,10,8), (22,8,10,8), (9,20,9,7)]
    for x in range(70,340,3):
        for y in range(163,406,3):
            u = .8*(x-289)-.6*(y-222)
            v = .6*(x-289)+.8*(y-222)
            z = max(0,min(1,-u/185))
            centre = 11*math.sin(z*math.pi)-28*z**4
            radius = 18+21*z**1.5
            limb = math.hypot(min(0,u+156)/41,(v-centre)/radius) if u<0 else 2
            palm = math.hypot(u/29,v/26)
            beans = min(math.hypot((u-a)/rx,(v-b)/ry) for a,b,rx,ry in toes)
            dist = min(limb,palm,beans)
            if dist>1+rng.uniform(-.035,.035):
                continue
            fur = .035*math.sin(.54*u+.83*v)+rng.uniform(-.06,.06)
            tone = .35-.135*(v-centre)/radius+fur
            tone += .10*math.sin(.13*u+.21*v)*z
            tone += .22*max(0,(dist-.8)/.2)*(1-z)
            if u < -25:
                tone -= .095*max(0,math.cos((u+.34*v)*.24))
            pad = min(math.hypot((u+5)/9,v/10),
                      math.hypot((u+9)/6,(abs(v)-7)/6))
            if min(beans/.58,pad)<1:
                tone = .56+.24*(1-min(beans/.58,pad))+fur
            elif min(beans/.73,pad/1.24)<1:
                tone = .12
            points.append((x,y,round(tone*31)))
    return points


def shoulders(im):
    points = []
    rng = random.Random(118)
    for y in range(47,115):
        v = min(1,(y-47)/53)
        arc = math.sqrt(max(0,1-(1-v)**2))
        left = 22-38*math.sin(1.55*v**.78)+3*v*v+.6*math.sin(.53*y)
        right = 31+30*arc-4*v*v+.6*math.sin(.74*y)
        for x in range(round(left),round(right)+1):
            edge = min(x-left,right-x)
            flank = (x-left)/max(1,right-left)
            grain = rng.uniform(-.06,.06)+.038*math.cos(.78*x+.31*y)
            # Sample local coat texture from the photo, feather into the extension.
            px = min(54,abs(x))
            py = min(98,max(68, y+round(3*math.sin(.23*x))))
            raw = max(0,min(1,(im.getpixel((px,py))-26)/125))
            tone = .155+.42*raw+grain
            # Light on the bib curls around the shoulder, below the chin.
            bib = math.exp(-((right-x-6-.14*(y-75))/9)**2)
            tone += (.24+.11*math.sin(.7*y+.5*x))*bib
            tone -= .22*math.exp(-((y-64-.29*x)/4.8)**2)
            shoulder = math.hypot((x-26)/22, (y-102)/19)
            tone += .16*math.exp(-((shoulder-.88)/.23)**2)
            tone -= .11*math.exp(-((shoulder-1.18)/.13)**2)
            tone += .095*math.sin(.40*y-.25*x-.004*x*x)*max(0,1-flank)
            tone += .18*math.exp(-max(0,edge)/2.3)
            points.append((28+x*3,28+y*3,round(tone*31)))
    return points


def sprites(parts):
    payload = json.dumps({"space":cfg["space"], "parts":parts})
    result = subprocess.run(["node", "dots.cjs"], input=payload, text=True,
                            encoding="utf-8", stdout=subprocess.PIPE, check=True)
    return json.loads(result.stdout)


def stipple(bands):
    for i, dots in sorted(bands.items()):
        t = i/31
        color = "#{:02x}{:02x}{:02x}".format(int(20+145*t), int(32+218*t), int(58+180*t))
        yield f'<path d="{"".join(dots)}" stroke="{color}" stroke-width="{1.27+1.68*t:.2f}"/>'


def kitten(x, y, tone):
    # Work in the avatar's 100 x 100 grid. Blend the ear rims back into
    # the photographed coat and carry its light down the bridge of the nose.
    grain = .042*math.sin(1.8*x+.73*y)+.035*math.cos(2.7*y-.78*x)
    for tip, top, lean, height, width in [(31,14,.46,24,.51), (72,15,-.39,15,.49)]:
        h = y-top
        if 0 <= h < height:
            a = (x-tip-lean*h)/(1.75+width*h)
            if abs(a) <= 1:
                fade = min(1, (height-h)/6)
                ear = .21+.22*(h/height)+grain
                ear += .39*math.exp(-((abs(a)-.81)/.15)**2)
                ear -= .15*math.exp(-((a-.28)/.46)**2)
                ear += .12*math.sin(1.5*h+.7*x)*min(1,h/20)
                return tone*(1-fade)+ear*fade
    def spot(cx, cy, w, h):
        return math.exp(-((x-cx)/w)**2-((y-cy)/h)**2)
    coat = .69*tone + .095 + grain
    coat += .19*spot(56,60,11,8) + .26*spot(70,67,9,6)
    coat += .18*spot(73+.34*(y-51),51,1.7,11)
    coat -= .15*spot(67,52,9,7)
    coat += .26*spot(65,57,6,1.8)
    coat += .17*spot(62,44,6,1.8)
    # Tapering tabby stripes above the brows and along the cheek.
    for k in range(3):
        coat -= .14*spot(54+k*6+.44*(y-29),28,1.65,9+k)
        coat -= .135*spot(47,49+k*5+.28*(x-49),10,1.35)
    if 60 <= y <= 64 and abs(x-79) <= (65-y)*.78:
        return .08 if y>60 else .42
    if (x,y) in [(68,64),(71,65),(67,67),(72,62)]:
        return .1
    return coat


def portrait(raw, eyes, stats, state):
    p = cfg["portrait"]
    im = ImageOps.fit(Image.open(BytesIO(raw)).convert("L"), (100, 100))
    soft = im.filter(ImageFilter.GaussianBlur(p["background_blur"]))
    sharp = im.filter(ImageFilter.UnsharpMask(radius=1.6, percent=135, threshold=2))
    detail = ImageChops.difference(im, soft).filter(ImageFilter.GaussianBlur(2))
    # Keep the photographed cheeks and ears on the independent head layer.
    head = Image.new("1", im.size)
    if eyes:
        ImageDraw.Draw(head).polygon([
            (17,46),(20,38),(26,32),(30,29),(29,18),(30,14),(32,14),(36,16),
            (44,24),(52,21),(61,22),(69,16),(72,15),(74,17),(74,29),(78,35),
            (81,44),(81,52),(80,55),(82,61),(80,65),(76,69),(70,72),
            (61,75),(54,77),(44,76),(35,73),(26,67),(19,59),(16,53)
        ], fill=1)
    face = []
    iris = [defaultdict(list) for _ in eyes]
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
                if not head.getpixel(point):
                    continue
                value = kitten(x, y, value)

            for n,(cx,cy,rx,ry,slope) in enumerate(eyes):
                u,v = (x-cx)/rx,(y-cy-slope*(x-cx))/ry
                if u*u+v*v>1.22:
                    continue
                seam = .23-.45*u*u
                coat = soft.getpixel((x,round(cy-ry-2)))/220
                lid = .02 if abs(v-seam)<.18 else coat+(.26 if .18<v-seam<.42 else 0)
                face.append((28+x*3,28+y*3,round(31*lid)))
                radius = math.hypot(u, v)
                value = .025
                if radius < .99 and math.hypot((u-.08)/.60,(v+.1)/.75)>1:
                    value = .49+.25*v+.12*math.sin(9*math.atan2(v,u))
                if (u+.28)**2+(v+.34)**2 < .062 or (u-.32)**2+(v-.28)**2 < .014:
                    value = 1
                iris[n][min(31,round(31*value))].append(dot)
                break
            else:
                face.append((28+x*3,28+y*3,round(31*value)))
    parts = {"face":face}
    if eyes:
        parts.update(body=shoulders(sharp), paw=forepaw())
    art = sprites(parts)
    backdrops = ["\n".join(scenery(stats, art[key], state, key=="dawn")) for key in ("space","dawn")]
    return backdrops, "\n".join(cat_layers(art, eyes, iris, state))


def scenery(stats, backdrop, state, light):
    yield '<clipPath id="frame"><rect x="-80" y="12" width="538" height="314" rx="12"/></clipPath>'
    yield '<g clip-path="url(#frame)" stroke-linecap="round">'
    yield from cosmos(stats, backdrop)
    yield from orbit.animals(state, light)
    yield '</g>'


def cat_layers(art, eyes, iris, state):
    # The head travels in banner coordinates. Apply the shared body motion
    # inside its flight transform so breathing never displaces the landing.
    yield '<g id="portrait" transform="translate(-61 0)" stroke-linecap="round">'
    follow = '<g class="breath"><g class="torso">'
    if eyes:
        yield follow
        yield f'<g class="tuck"><g class="chest">{art["body"]}</g></g>'
        yield from stardust()
        yield '</g></g><g class="lift">'
        yield '<radialGradient id="halo"><stop stop-color="#72fbdb" stop-opacity=".94"/><stop offset="1" stop-color="#73fcea" stop-opacity="0"/></radialGradient>'
        yield '<circle class="aura" cx="182" cy="175" r="135" fill="url(#halo)"/>'
        yield '<g class="roll">'
        yield follow
        yield '<g class="joint">'
    yield art["face"]
    for n,(cx,cy,rx,ry,slope) in enumerate(eyes):
        angle = math.degrees(math.atan(slope))
        x,y = 28+cx*3,28+(cy+.18*ry)*3
        eye_class = "eye near-eye" if n==0 else "eye"
        yield f'<g transform="rotate({angle} {x} {y})"><g class="{eye_class}" style="transform-origin:{x}px {y}px"><g transform="rotate({-angle} {x} {y})">'
        yield from stipple(iris[n])
        yield "</g></g></g>"
    if eyes:
        yield from wisps()
        yield from orbit.costume(state)
        yield '</g></g></g></g></g>'
        yield follow
        yield '<path class="heart" fill="#ff8ca9" d="M0 10C-24 -4 -11 -20 0 -9C11 -20 24 -4 0 10Z"/>'
        yield f'<g class="paw"><g class="wrist">{art["paw"]}</g></g>'
        yield '</g></g>'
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


def profile(scene, cat, flight, days, state, light):
    total = sum(count for _, count in days.values())
    cells = calendar_cells(days)
    content = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="2200" height="628" '
        'viewBox="0 0 1100 314" font-family="Consolas, DejaVu Sans Mono, monospace">',
        f'<title>Cat in orbit · {total:,} GitHub contributions</title>',
        '<clipPath id="banner"><rect width="1100" height="314" rx="12"/></clipPath>',
        '<g clip-path="url(#banner)">',
        rect(0, 0, 1100, 314, bg, 12),
        '<g transform="translate(80 -12)">', scene, '</g>',
        f'<linearGradient id="dusk"><stop stop-color="{bg}" stop-opacity="0"/>'
        f'<stop offset=".95" stop-color="{bg}"/></linearGradient>',
        rect(412, 0, 128, 314, "url(#dusk)"),
        *heatmap(days, total, cells),
        *orbit.constellation(days, light),
        *(orbit.portals() if state["transit"] and flight else []),
        *(visit(days, cells, state) if flight else []),
        '<g transform="translate(80 -12)">', cat, flight, '</g></g>',
        '</svg>\n',
    ]
    svg = "\n".join(content)
    if light:
        dawn = cfg["dawn"]
        for a,b in [(bg,dawn["background"]),(white,dawn["ink"]),(muted,dawn["labels"]),
                    (mint,dawn["accent"]),*zip(cfg["levels"],dawn["levels"])]:
            svg = svg.replace(a,b)
    return svg.encode()


def wisps():
    rng = random.Random(7)
    # Each lock has its own root, length and phase. Short strokes break the contour.
    for x,y,dx,dy in [(82,181,-12,-6),(88,158,-14,-12),(94,145,-17,-8),
                      (104,133,-12,-14),(114,123,-14,-14),(126,126,-11,-13),
                      (162,107,-7,-13),(174,100,-6,-13),(188,96,-8,-12),
                      (201,98,-5,-10),(213,99,3,-8),(257,141,9,-7),
                      (241,239,6,6),(226,246,6,8),(213,249,7,9),(197,255,4,9)]:
        delay = rng.uniform(-3,0)
        yield f'<g class="lock" style="transform-origin:{x}px {y}px;animation-delay:{delay:.2f}s" fill="none">'
        for j in range(3):
            k = rng.uniform(.44,1.18)
            a,b = x+rng.randint(-5,5), y+rng.randint(-3,3)
            c = rng.choice(["#305669","#347482","#519b9c","#72beba"])
            yield (f'<path d="M{a} {b}q{dx*k*.83:.1f} {dy*k*.26:.1f} {dx*k:.1f} {dy*k:.1f}" '
                   f'stroke="{c}" opacity="{rng.uniform(.44,.9):.2f}" stroke-width="1.5" stroke-dasharray=".3 2.1"/>')
        yield "</g>"
    yield '<g class="whiskers" fill="none" stroke="#95e7db" stroke-width="1.25" stroke-dasharray=".6 2.3" opacity=".73">'
    for i in range(4):
        yield f'<path d="M{246+i*2} {220+i*3}q-37 {i*5-11} {-72+i*8} {i*13-3}"/>'
        yield f'<path d="M268 {218+i*2}q20 {i*3-7} 43 {i*8-7}"/>'
    yield "</g>"


def calendar_cells(days):
    start, end = min(days), max(days)
    offset = (start.weekday()+1) % 7

    def week(day):
        return ((day-start).days + offset)//7

    # Fit even a partial first or last week without stretching the cells.
    step = 492 / (week(end)+1)
    side = round(step*.81, 2)
    return {d: (round(574 + week(d)*step, 2), 143 + (d.weekday()+1)%7 * 11, side)
            for d in sorted(days)}


def visit(days, cells, state):
    # Reserve the clear space to the right of the heading for the two nods.
    # If recent weeks are empty, visit today without inventing any activity.
    target = max((d for d, (_, n) in days.items() if n and cells[d][0] >= 920),
                 default=max(days))
    x, y, side = cells[target]
    cx, cy = x + side/2, y + side/2
    poses = [
        # time (%), head centre in the banner, rotation, scale
        (35,201,163,0,1), (38,166,120,-20,.79),
        (41,334,81,182,.56), (43,480,35,341,.30),
        (45,621,27,359,.23), (47,770,29,368,.23),
        (50,cx-74,67,354,.52), (52.5,cx-30,87,392,.52),
        (54.6,cx-48,61,356,.52), (56.5,cx-26,85,392,.52),
        (58.5,cx-85,60,362,.48), (61,725,30,356,.22),
        (62.5,532,31,358,.23), (64.5,301,91,374,.65),
        (66,201,163,360,1),
    ]
    if state["transit"]:
        poses = [p for p in poses if p[0] not in (45,47)]
        poses[4:4] = [(44,480,35,540,0),(46,866,40,550,0),(48,866,40,720,.25)]
        poses = [(t,a,b,deg+360 if t>48 else deg,s) for t,a,b,deg,s in poses]
    yield '<style>@keyframes visit{'
    # (201,163) is the rest position of the pivot (182,175) in the banner.
    for pct, px, py, angle, scale in smooth(poses):
        yield (f'{pct}%{{transform:translate({px-201:.2f}px,{py-163:.2f}px) '
               f'rotate({angle}deg) scale({scale})}}')
    yield f'100%{{transform:translate(0,0) rotate({poses[-1][3]}deg) scale(1)}}'
    yield """
    0%{transform:translate(0,0) rotate(0deg) scale(1)}}
    .ping,.echo,.drop,.ripple{opacity:0}
    @keyframes ping{
      0%,53.3%,59%,100%{opacity:0;transform:scale(.25)}
      53.5%{opacity:1;transform:scale(.55)}
      56.5%{opacity:0;transform:scale(2.7)}
    }
    @keyframes drop{
      0%,52.5%,55%,100%{opacity:0;transform:translateY(var(--rise))}
      52.6%{opacity:1;transform:translateY(var(--rise))}
      53.5%{opacity:1;transform:translateY(0)}
      54.2%{opacity:0;transform:translateY(0)}
    }
    @keyframes ripple{
      0%,53.5%,100%{opacity:0;transform:scale(.8)}
      54.1%{opacity:1;transform:scale(1.5)}
      56.5%{opacity:0;transform:scale(1)}
    }
    @media(prefers-reduced-motion:no-preference){
      .lift{animation:visit 18s linear infinite}
      .roll{animation:none}
      .ping,.echo{animation:ping 18s ease-out infinite}
      .echo{animation-delay:.72s}
      .drop{animation:drop 18s ease-in infinite}
      .ripple{animation:ripple 18s ease-out infinite}
    }</style>"""
    yield f'<g transform="translate({cx:.2f} {cy:.2f})">'
    for cls, color in [('ping', mint), ('echo', '#ffc57b')]:
        yield f'<circle class="{cls}" r="10" fill="none" stroke="{color}" stroke-width="1.4"/>'
    for delay in (0, .72):
        yield (f'<g class="drop" style="--rise:{142-cy:.2f}px;animation-delay:{delay}s">'
               '<use href="#spark" fill="#fff4be" transform="scale(1.6)"/></g>')
    yield '</g>'
    for d, (left, top, size) in cells.items():
        if days[d][1]:
            delay = (x-left)/420
            yield (f'<g transform="translate({left+size/2:.2f} {top+size/2:.2f})">'
                   f'<rect class="ripple" style="animation-delay:{delay:.3f}s" '
                   f'x="-4.5" y="-4.5" width="9" height="9" rx="2" fill="none" stroke="{mint}"/></g>')


def heatmap(days, total, cells):
    start, end = min(days), max(days)
    yield """<style>
    @keyframes wave {0%,35%,100%{opacity:1}17%{opacity:.67}}
    @media (prefers-reduced-motion:no-preference){.active{animation:wave 6s ease-in-out infinite}}
    </style>"""
    title = "contribution" if total == 1 else "contributions"
    yield (f'<text x="530" y="85" font-weight="700" fill="{mint}" font-size="42">{total:,}'
           f'<tspan dx="14" fill="{white}" font-size="26">{title}</tspan></text>')
    yield '<use href="#spark" x="1035" y="54" fill="#8cebd9" class="star"/>'
    yield '<use href="#spark" x="970" y="80" fill="#b49aff" class="star" style="animation-delay:-1.7s"/>'
    for i, name in enumerate(["Mon", "Wed", "Fri"]):
        yield label(530, 163+i*22, name, muted, 15)
    last_label = 0
    for d, (level, count) in sorted(days.items()):
        x, y, side = cells[d]
        if d.day == 1 and last_label+60 <= x <= 1036:
            yield label(x, 125, calendar.month_abbr[d.month], muted, 15)
            last_label = x
        motion = f' class="active" style="animation-delay:{(x-1066)/110:.2f}s"' if level else ""
        cell = rect(x, y, side, side, cfg["levels"][level], 2)
        yield f'<g{motion}><title>{d}: {count}</title>{cell}</g>'
    yield label(530, 259, f"{start:%d %b %Y} – {end:%d %b %Y}", muted, 15)
    yield label(887, 259, "Less", muted, 15)
    yield label(1066, 259, "More", muted, 15, anchor="end")
    for i, color in enumerate(cfg["levels"]):
        yield rect(937+i*16, 248, 11, 11, color, 3)


def main():
    stats, days, state = live()
    p = cfg["portrait"]
    raw = Path(p["source"]).read_bytes()
    eyes = p["eyes"] if sha256(raw).hexdigest() == p["eye_photo"] else []
    backdrops, cat = portrait(raw, eyes, stats, state)
    css = "\n".join(part.rstrip() for part in motion())
    flight = ""
    if eyes:
        flight = ('<g transform="translate(-61 0)" stroke-linecap="round">'
                  + "".join(butterfly()) + "</g>")
    urls = [publish_profile(profile(css+back,cat,flight,days,state,i==1), name)
            for i,(back,name) in enumerate(zip(backdrops,("profile","sunrise")))]
    alt = "点阵猫在星云或日出云海中追逐蝴蝶，轻点 GitHub 贡献热力图"
    readme = ('<picture>\n'
              f'  <source media="(prefers-color-scheme: light)" srcset="{urls[1]}">\n'
              f'  <img width="100%" alt="{alt}" src="{urls[0]}">\n</picture>\n')
    Path("README.md").write_bytes(readme.encode())
    Path("assets/unlocks.json").write_bytes((json.dumps({k:state[k] for k in ("rank","suit")})+"\n").encode())
    build_page(css + backdrops[0] + '<g clip-path="url(#frame)">' + cat + flight + '</g>', days)


def publish_profile(data, name):
    # Raw GitHub can cache the branch path independently of its query string.
    # Keep a previous snapshot while cached profile HTML still points to it.
    assets = Path("assets")
    assets.mkdir(exist_ok=True)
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
    return src


def build_page(portrait_svg, days):
    # The playground already renders an interactive copy of the calendar.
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
