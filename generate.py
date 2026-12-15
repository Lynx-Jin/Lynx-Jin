import calendar
import json
import os
import re
import time
from collections import Counter
from datetime import date, datetime, timezone
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageOps, ImageFilter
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
    langs = Counter(r["language"] for r in repos if r["language"] and not r["fork"])
    stars = sum(r["stargazers_count"] for r in repos if not r["fork"])
    age = (today - date.fromisoformat(user["created_at"][:10])).days
    rows = [
        ("OS", cfg["os"]),
        ("Uptime", f"{age:,} days on GitHub"),
        ("Languages", " / ".join(k for k, _ in langs.most_common(3)) or "—"),
        ("Focus", cfg["focus"]),
        ("Contact", cfg["contact"].format(login=login)),
        ("Repos", f"{user['public_repos']} public   /   {stars:,} stars"),
        ("Commits", f"{search['total_count']:,} public"),
        ("Network", f"{user['followers']:,} followers   /   {user['following']:,} following"),
    ]
    print(rows, len(days), sum(n for _, n in days.values()))
    return user, rows, days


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
    im = ImageOps.fit(Image.open(BytesIO(raw)).convert("RGBA"), (100, 100))
    # This gray cat has almost no chroma. Its outline only applies to this exact photo.
    mask = None
    if sha256(raw).hexdigest() == p.get("silhouette_sha256"):
        mask = Image.new("1", im.size)
        ImageDraw.Draw(mask).polygon([(round(x*100), round(y*100)) for x, y in p["silhouette"]], 1)
    gray = im.convert("L").filter(ImageFilter.UnsharpMask(radius=2, percent=125, threshold=2))
    tone = ImageOps.autocontrast(gray, cutoff=3, mask=mask.convert("L") if mask else None)
    saturation = im.convert("RGB").convert("HSV").getchannel("S")
    for y in range(100):
        for x in range(100):
            if not im.getpixel((x, y))[3]:
                continue
            if mask is not None:
                if not mask.getpixel((x, y)):
                    continue
            elif saturation.getpixel((x, y)) < 255 * p["saturation_floor"]:
                continue
            # Luminance controls ink density only, never background extraction.
            t = tone.getpixel((x, y))/255
            color = "#{:02x}{:02x}{:02x}".format(int(27+132*t), int(39+211*t), int(65+162*t))
            yield f'<circle cx="{37+x*3}" cy="{50+y*3}" r="{.79+t*.70:.2f}" fill="{color}"/>'


def terminal(user, rows):
    out = [rect(0, 44, 900, 1, "#293145"), label(450, 28, f"{login}  —  ~/profile", muted, 15, anchor="middle")]
    for x, c in zip([25, 45, 65], ["#ff7d93", "#ffcd7b", mint]):
        out.append(rect(x, 17, 11, 11, c, 6))
    out.extend(portrait(user))
    out += [label(366, 84, login + "@github", mint, 21, True),
            label(366, 107, "─" * 25, muted, 15)]
    for i, (key, value) in enumerate(rows):
        y = 135 + i*29
        out += [label(366, y, key, violet, 17, True), label(474, y, ":", muted),
                label(500, y, value, white, min(17, 590//max(1, len(value))))]
    out += [label(37, 381, "~ $", mint, 19, True), label(86, 381, "neofetch", white, 18), rect(186, 364, 10, 19, mint)]
    for i, color in enumerate(["#34425a", "#fe8298", mint, "#ffd18b", "#82baff", violet, "#7fddee", white]):
        out.append(rect(366+i*32, 363, 32, 18, color))
    return svg(900, 408, login + " | neofetch", out)


def heatmap(days):
    start = min(days)
    offset = (start.weekday()+1) % 7
    def pos(d):
        return 63 + ((d-start).days + offset)//7 * 15
    total = sum(n for _, n in days.values())
    out = [label(27, 35, "$", mint, 19, True), label(51, 35, "git contributions", white, 18, True),
           label(870, 35, f"{total:,} in the last year", mint, 16, anchor="end")]
    for i, name in enumerate(["Mon", "Wed", "Fri"]):
        out.append(label(24, 104+i*30, name, muted, 12))
    for d, (level, count) in sorted(days.items()):
        x = pos(d)
        if d.day == 1 and x < 836:
            out.append(label(x, 67, calendar.month_abbr[d.month], muted, 13))
        y = 78 + (d.weekday()+1)%7 * 15
        out.append(f'<g><title>{d}: {count}</title>{rect(x, y, 12, 12, cfg["levels"][level], 3)}</g>')
    out.extend([label(63, 211, f"{start}  /  {max(days)}", muted, 13),
                label(690, 211, "Less", muted, 13), label(826, 211, "More", muted, 13)])
    for i, color in enumerate(cfg["levels"]):
        out.append(rect(732+i*17, 200, 12, 12, color, 3))
    return svg(900, 233, f"{total} contributions", out)


def main():
    user, rows, days = live()
    files = {"terminal": terminal(user, rows), "activity": heatmap(days)}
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
    readme = (f'<img width="100%" alt="{login} neofetch" src="{src("terminal")}">\n\n'
              + '<p align="center">' + ' &nbsp; '.join(buttons) + '</p>\n\n'
              + f'<img width="100%" alt="GitHub contributions" src="{src("activity")}">\n')
    Path("assets").mkdir(exist_ok=True)
    for key, data in files.items():
        Path(f"assets/{key}.svg").write_bytes(data)
    Path("README.md").write_bytes(readme.encode())


if __name__ == "__main__":
    main()
