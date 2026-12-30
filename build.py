"""Pobiera terminarze z wozkosz.pl i buduje docs/data.json oraz docs/ics/*.ics"""
import json, re, sys, time, unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

BASE = "https://wozkosz.pl"
M = {"U11M":143,"U12M":76,"U13M":74,"U14M":70,"U15M":72,"U16M":68,"U17M":317,"U18M":66,"U19M":316,"U20M":64}
K = {"U11K":144,"U12K":77,"U13K":75,"U14K":71,"U15K":73,"U16K":69,"U17K":318,"U18K":67,"U19K":315,"U22K":65}
LEAGUES = [(n,i,"meskie") for n,i in M.items()] + [(n,i,"zenskie") for n,i in K.items()]
DOCS = Path(__file__).parent / "docs"
SUFFIX = re.compile(r"\s+(Orange|White|Black|Blue|Red|Green|II|III|I|SJ)$", re.I)

def slug(s):
    s = unicodedata.normalize("NFKD", s.replace("ł","l").replace("Ł","L")).encode("ascii","ignore").decode()
    return re.sub(r"[^a-z0-9]+","-",s.lower()).strip("-")

def parse(html):
    out = {}
    for a in BeautifulSoup(html,"html.parser").select('a[href*="/mecz/"]'):
        tok = list(a.stripped_strings)
        text = " ".join(tok)
        d = re.search(r"\b\d{2}\.\d{2}\.\d{4}\b", text)
        t = re.search(r"(?<![\d.])\d{2}\.\d{2}(?![\d.])", text)
        mid = re.search(r"/mecz/(\d+)", a["href"])
        if not (d and t and mid): continue
        names = [x for x in tok if re.search(r"[^\W\d_]", x)]
        names = [x for i,x in enumerate(names) if i == 0 or x != names[i-1]]
        if len(names) != 2: continue
        out[mid[1]] = {"id":mid[1], "date":datetime.strptime(d[0],"%d.%m.%Y").strftime("%Y-%m-%d"),
            "time":t[0].replace(".",":"), "home":names[0], "away":names[1],
            "url":BASE + a["href"].replace(BASE,"")}
    return sorted(out.values(), key=lambda m:(m["date"],m["time"]))

def parse_venue(html):
    a = BeautifulSoup(html,"html.parser").select_one('a[href*="google.com/maps"]')
    return {"hall":a.get_text(" ",strip=True), "maps":a["href"]} if a else {}

def add_venues(teams):
    """Hale ze stron meczów. Cache w docs/venues.json; na przebieg max 500 stron."""
    f = DOCS/"venues.json"
    cache = json.loads(f.read_text("utf-8")) if f.exists() else {}
    now = time.time(); today = datetime.now(ZoneInfo("Europe/Warsaw")).date()
    upcoming = {m["id"]:m for t in teams for m in t["matches"] if m["date"] >= str(today)}
    soon = str(today+timedelta(14))
    todo = [m for i,m in upcoming.items() if i not in cache
            or (m["date"] <= soon and now-cache[i]["checked"] > (10000 if m["date"] <= str(today+timedelta(1)) else 86400))]
    for m in sorted(todo, key=lambda m:m["date"])[:500]:
        try:
            r = requests.get(m["url"], timeout=30, headers={"User-Agent":"kalendarz-rodzicow/1.0"})
            r.raise_for_status()
            cache[m["id"]] = {**cache.get(m["id"],{}), **parse_venue(r.text), "checked":int(now)}
        except requests.RequestException as e:
            print("Pominięto halę:", m["url"], e)
        time.sleep(0.5)
    for t in teams:
        for m in t["matches"]:
            v = cache.get(m["id"],{})
            if "hall" in v: m.update(hall=v["hall"], maps=v["maps"])
    print("Mecze z halą:", sum("hall" in v for v in cache.values()), "| sprawdzone teraz:", min(len(todo),500))
    f.write_text(json.dumps(cache,ensure_ascii=False),"utf-8")

def esc(s): return s.replace("\\","\\\\").replace(";","\\;").replace(",","\\,")

def fold(line):
    parts, cur = [], ""
    for c in line:
        if len((cur+c).encode()) > 73: parts.append(cur); cur = ""
        cur += c
    return "\r\n ".join(parts+[cur])

def ics(name, matches):
    L = ["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//kalendarz-koszykowki//PL",
         "X-WR-CALNAME:"+esc(name),"REFRESH-INTERVAL;VALUE=DURATION:PT6H"]
    for m in matches:
        start = datetime.fromisoformat(m["date"]+"T"+m["time"]).replace(tzinfo=ZoneInfo("Europe/Warsaw"))
        utc = lambda x: x.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        L += ["BEGIN:VEVENT", f"UID:mecz-{m['id']}@wozkosz", "DTSTAMP:"+utc(start)]
        if m["time"] == "00:00":
            L += [f"DTSTART;VALUE=DATE:{start:%Y%m%d}", f"DTEND;VALUE=DATE:{start+timedelta(1):%Y%m%d}"]
            title = "(godzina nieustalona) "
        else:
            L += ["DTSTART:"+utc(start), "DTEND:"+utc(start+timedelta(minutes=90))]
            title = ""
        L += ["SUMMARY:"+esc(f"{title}{m['home']} - {m['away']}"),
              "DESCRIPTION:"+esc((f"Mapa: {m['maps']}\n" if "maps" in m else "")+"Szczegóły: "+m["url"])]
        if "hall" in m: L.append("LOCATION:"+esc(m["hall"]))
        L.append("END:VEVENT")
    return "\r\n".join(map(fold, L+["END:VCALENDAR"]))+"\r\n"

def main():
    old_file = DOCS/"data.json"
    old = json.loads(old_file.read_text("utf-8")) if old_file.exists() else {"teams":[]}
    had = {t["league"] for t in old["teams"]}
    aliases = json.loads((Path(__file__).parent/"aliases.json").read_text("utf-8"))
    teams = []
    for league, lid, section in LEAGUES:
        r = requests.get(f"{BASE}/centrum-meczow/liga?leagueId={lid}&tab=schedule&section={section}",
                         timeout=60, headers={"User-Agent":"kalendarz-rodzicow/1.0"})
        r.raise_for_status()
        matches = parse(r.text)
        print(league, len(matches))
        if not matches and league in had:
            sys.exit(f"BŁĄD: {league} nie ma meczów, a wcześniej miał. Nic nie zmieniam.")
        for name in sorted({m[s] for m in matches for s in ("home","away")}):
            suf = SUFFIX.search(name)
            auto = {"klub":SUFFIX.sub("",name), "druzyna":suf[1] if suf else "podstawowa"}
            info = {**auto, **aliases.get(name,{})}
            mine = [m for m in matches if name in (m["home"],m["away"])]
            tid = f"{slug(league)}-{slug(name)}"
            teams.append({"id":tid,"league":league,"name":name,"club":info["klub"],"team":info["druzyna"],"matches":mine})
        time.sleep(1)
    if not teams: sys.exit("BŁĄD: nie odczytano żadnego meczu.")
    add_venues(teams)
    (DOCS/"ics").mkdir(parents=True, exist_ok=True)
    for t in teams:
        (DOCS/"ics"/f"{t['id']}.ics").write_text(ics(f"{t['name']} {t['league']}", t["matches"]),"utf-8",newline="")
    old_file.write_text(json.dumps({"teams":teams},ensure_ascii=False),"utf-8")

if __name__ == "__main__": main()
