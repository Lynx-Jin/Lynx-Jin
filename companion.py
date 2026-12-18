"""Publish the personal log separately from the repository-scoped SVG build."""
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path
import json
import os
import subprocess
from urllib.request import Request, urlopen
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
cfg = json.loads((HERE / "profile.config.json").read_text(encoding="utf-8"))
login = cfg["username"]
orbit = cfg["orbit"]
clock = timezone(timedelta(hours=8))


def credentials():
    if os.environ.get("ORBIT_TOKEN"):
        return os.environ["ORBIT_TOKEN"]
    # Resolve only this user's GitHub credential, without prompts or disk copies.
    git = Path(os.environ["ProgramFiles"]) / "Git/cmd/git.exe"
    result = subprocess.run(
        [str(git), "-c", "credential.interactive=false", "credential", "fill"],
        input=f"protocol=https\nhost=github.com\nusername={login}\n\n",
        cwd=HERE, text=True, capture_output=True, check=True,
        env={**os.environ,"GIT_TERMINAL_PROMPT":"0","GCM_INTERACTIVE":"Never"})
    return next(v[9:] for v in result.stdout.splitlines() if v.startswith("password="))


def sync(create=False):
    token = credentials()

    def request(path, method="GET", **body):
        req = Request("https://api.github.com"+path, method=method,
                      data=json.dumps(body).encode() if body else None,
                      headers={"Authorization":"Bearer "+token,
                               "Content-Type":"application/json","User-Agent":"Lynx-Orbit"})
        with urlopen(req, timeout=20) as response:
            data=json.load(response)
        if isinstance(data,dict) and data.get("errors"):
            raise RuntimeError(data["errors"][0]["message"])
        return data

    user = request("/user")
    if user["login"] != login:
        raise ValueError("Different account, skipping")
    now = datetime.now(clock)
    today = now.date()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    query = f"author:{login} is:public author-date:>={start.isoformat()}"
    results = request("/search/commits?"+urlencode({"q":query,"per_page":1}))
    if results['incomplete_results']:
        raise RuntimeError("Incomplete public commit search")
    commits = results["total_count"]
    projects = []
    page = 1
    while True:
        batch = request(f"/users/{login}/repos?type=owner&per_page=100&page={page}")
        projects += [r for r in batch if not r["fork"] and not r["private"]]
        if len(batch)<100:
            break
        page += 1
    fish = next(r["stargazers_count"] for r in projects if r["name"]==login)
    languages = Counter(r["language"] for r in projects if r["language"])
    _, emoji, text = max(s for s in orbit["hours"] if now.hour>=s[0])
    mood = "purring" if commits>=3 else "curious" if commits else "dreaming"
    message = f"{text} · {mood}"
    line = orbit["diary"][today.toordinal()%len(orbit["diary"])]
    bio = f"u can call me catcatcat 🐾\n{line}"
    if (user["bio"] or "").strip() != bio:
        request("/user","PATCH",bio=bio)
    mutation = """mutation($s:ChangeUserStatusInput!){changeUserStatus(input:$s){status{message}}}"""
    request("/graphql","POST",query=mutation,variables={"s":{"emoji":emoji,"message":message}})
    eye = "-" if now.hour<6 else "o" if not commits else "^"
    art = "  /\\_/\\     " + today.isoformat() + "  ·  UTC+8\n"
    art += f" ( {eye}.{eye} )    {text}\n  > ^ <     {line}\n\n"
    art += f"Today's public commits  {commits}\n"
    art += f"Fish (profile stars)    {fish}\n"
    art += f"Companion stars         {user['followers']}\n"
    art += "Public projects by primary language\n"
    for language,n in languages.most_common(5):
        art += f"  {language:18} {'▰'*min(n,12)} {n}\n"
    name = "orbit.txt"
    body = dict(description="🛰️ catcatcat · 每日飞行日志",files={name:{"content":art}})
    if create:
        return request("/gists","POST",public=True,**body)["html_url"]
    gist = request("/gists/"+orbit["gist"])
    if gist["owner"]["login"]!=login or name not in gist["files"]:
        raise ValueError("Different log, skipping")
    if gist["files"][name]["content"] != art:
        request("/gists/"+orbit["gist"],"PATCH",**body)
    return message


if __name__ == "__main__":
    import sys
    result = sync(create="--create-log" in sys.argv)
    if sys.stdout:
        print(result)
