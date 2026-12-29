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
              "DESCRIPTION:"+esc("Szczegóły i hala: "+m["url"]), "END:VEVENT"]
    return "\r\n".join(map(fold, L+["END:VCALENDAR"]))+"\r\n"

def main():
    old_file = DOCS/"data.json"
    old = json.loads(old_file.read_text("utf-8")) if old_file.exists() else {"teams":[]}
    had = {t["league"] for t in old["teams"]}
    aliases = json.loads((Path(__file__).parent/"aliases.json").read_text("utf-8"))
    teams, files = [], {}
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
            files[tid] = ics(f"{name} {league}", mine)
        time.sleep(1)
    if not teams: sys.exit("BŁĄD: nie odczytano żadnego meczu.")
    (DOCS/"ics").mkdir(parents=True, exist_ok=True)
    for tid, body in files.items(): (DOCS/"ics"/f"{tid}.ics").write_text(body,"utf-8",newline="")
    old_file.write_text(json.dumps({"teams":teams},ensure_ascii=False),"utf-8")

if __name__ == "__main__": main()
