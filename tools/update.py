"""Merge checked stories into news.json. Usage: python3 tools/update.py changes.json
changes.json: {"stories": [...], "remove": ["id", ...], "markets": {...}}; every key is optional."""
import datetime, json, pathlib, re, subprocess, sys
from urllib.parse import urlparse
ROOT = pathlib.Path(__file__).resolve().parent.parent
CATS = "world gulf region business tech science sport health climate culture games life".split()
KW = datetime.timezone(datetime.timedelta(hours=3))
now = datetime.datetime.now(KW); today = now.date()
AR = re.compile(r"[\u0600-\u06FF]")

# Only these outlets and official bodies may be used as sources. Naser asked for reliable sources only (1 Jan 2027).
OFFICIAL = """kuna.net.kw gov.kw boursakuwait.com.kw spa.gov.sa un.org who.int wmo.int worldbank.org imf.org nasa.gov esa.int noaa.gov
 europa.eu gov.uk gov opec.org iea.org fifa.com olympics.com""".split()
TRUSTED = OFFICIAL + """reuters.com apnews.com afp.com bbc.com bbc.co.uk aljazeera.com aljazeera.net cnn.com cnbc.com npr.org pbs.org cbsnews.com
 nbcnews.com abcnews.com abcnews.go.com usnews.com nytimes.com washingtonpost.com wsj.com bloomberg.com ft.com economist.com theguardian.com
 independent.co.uk news.sky.com france24.com dw.com euronews.com rte.ie cbc.ca abc.net.au nhk.or.jp scmp.com straitstimes.com channelnewsasia.com
 thenationalnews.com gulfnews.com arabnews.com aawsat.com alarabiya.net aa.com.tr finance.yahoo.com marketwatch.com kitco.com
 kuwaittimes.com timeskuwait.com arabtimesonline.com alanba.com.kw alraimedia.com alqabas.com aljarida.com aljarida.com.kw
 skysports.com espn.com espncricinfo.com beinsports.com uefa.com premierleague.com nba.com formula1.com
 nature.com science.org sciencedaily.com space.com scientificamerican.com nationalgeographic.com earthsky.org
 techcrunch.com theverge.com arstechnica.com wired.com variety.com hollywoodreporter.com billboard.com ign.com eurogamer.net gamespot.com
 news.xbox.com blog.playstation.com nintendo.com""".split()

def site(u):
    return re.sub(r"^www\.", "", (urlparse(str(u)).hostname or "").lower())
def on(h, names): return any(h == n or h.endswith("." + n) for n in names)
def source_problems(s):
    hosts = {site(x["url"]) for x in s["sources"]}
    weak = sorted(h for h in hosts if not on(h, TRUSTED))
    if weak: return ["source not on the trusted list in tools/update.py (use a trusted outlet or leave the story out): " + ", ".join(weak)]
    kuwait = s.get("cat") == "gulf" or "kuwait" in str(s.get("title_en", "")).lower()
    if s.get("cat") in ("world", "region", "business") and not kuwait and len({next(n for n in TRUSTED if on(h, [n])) for h in hosts}) < 2 and not any(on(h, OFFICIAL) for h in hosts):
        return ["needs two different trusted outlets, or one official source"]
    return []

def check(s):
    bad = []
    if not re.fullmatch(r"\d{8}-[a-z0-9-]{3,50}", str(s.get("id", ""))): bad.append("id")
    if s.get("cat") not in CATS: bad.append("cat")
    try:
        d = datetime.date.fromisoformat(s["date"])
        if not today - datetime.timedelta(days=14) <= d <= today: bad.append("date outside the last 14 days")
    except Exception: bad.append("date")
    if not (type(s.get("rank")) is int and 1 <= s["rank"] <= 99): bad.append("rank")
    for l in ("en", "ar"):
        t, m, p = s.get("title_" + l), s.get("sum_" + l), s.get("points_" + l)
        if not (isinstance(t, str) and 10 <= len(t) <= 110): bad.append("title_" + l)
        if not (isinstance(m, str) and 20 <= len(m) <= 420): bad.append("sum_" + l)
        if not (isinstance(p, list) and 2 <= len(p) <= 4 and all(isinstance(x, str) and 5 <= len(x) <= 260 for x in p)): bad.append("points_" + l)
        if l == "ar" and not (AR.search(str(t)) and AR.search(str(m))): bad.append("Arabic text missing")
    u = s.get("sources")
    if not (isinstance(u, list) and u and all(isinstance(x, dict) and x.get("name") and re.match(r"https://[^\s/]+/.+", str(x.get("url", ""))) for x in u)): bad.append("sources")
    else: bad += source_problems(s)
    if "time" in s and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(s["time"])): bad.append("time must be HH:MM, Kuwait time, or left out")
    elif "time" in s and isinstance(s.get("date"), str) and f'{s["date"]} {s["time"]}' > now.strftime("%Y-%m-%d %H:%M"): bad.append("time is in the future (use Kuwait time, UTC+3)")
    if not (isinstance(s.get("photo"), str) and re.fullmatch(r"[^|<>\[\]{}#]{2,90}", s["photo"])): bad.append("photo (title of an English Wikipedia article about the place or thing in the story)")
    if re.search(r"<[a-z/!]", json.dumps(s), re.I): bad.append("markup")
    return bad

def markets_ok(n, o):
    try:
        return (abs(n["gold"]["usd_oz"] / o["gold"]["usd_oz"] - 1) < .15 and abs(n["silver"]["usd_oz"] / o["silver"]["usd_oz"] - 1) < .3
                and .29 < n["usd_kwd"] < .33 and datetime.datetime.fromisoformat(n["at"].replace("Z", "+00:00"))
                and len(n["items"]) >= 3 and all({"name_en", "name_ar", "value", "note_en", "note_ar"} <= set(i) for i in n["items"]))
    except Exception: return False

data = json.loads((ROOT / "news.json").read_text("utf-8")); ch = json.loads(pathlib.Path(sys.argv[1]).read_text("utf-8"))
old = {s["id"]: s for s in data["stories"]}; added = changed = 0; failed = []
for i in ch.get("remove", []): old.pop(i, None)
for s in ch.get("stories", []):
    bad = check(s)
    if bad: failed.append(f"{s.get('id')}: {', '.join(bad)}"); continue
    s["added"] = old.get(s["id"], {}).get("added") or now.isoformat(timespec="seconds")
    if s["id"] in old: changed += old[s["id"]] != s
    else: added += 1
    old[s["id"]] = s
cut = (today - datetime.timedelta(days=14)).isoformat()
st = [s for s in old.values() if s["date"] >= cut]
st.sort(key=lambda s: s["rank"]); st.sort(key=lambda s: s["date"], reverse=True)
if len(st) < 5: sys.exit("REFUSED: fewer than 5 stories would remain")
if ch.get("markets"):
    weak = [i["name_en"] for i in ch["markets"].get("items", []) if i not in data["markets"]["items"] and not on(site(i.get("url", "")), TRUSTED)]
    if weak: failed.append("markets: link not on the trusted list for " + ", ".join(weak) + ", old figures kept")
    elif markets_ok(ch["markets"], data["markets"]): data["markets"] = ch["markets"]
    else: failed.append("markets: out of range or incomplete, old figures kept")
keepers = {s["id"] for s in st[:200]}; gone = [s for s in old.values() if s["id"] not in keepers]
if gone:  # old stories are kept in archive/YYYY-MM.json, not deleted
    box = ROOT / "archive"; box.mkdir(exist_ok=True)
    for m in sorted({s["date"][:7] for s in gone}):
        f = box / (m + ".json"); have = {s["id"]: s for s in (json.loads(f.read_text("utf-8")) if f.exists() else [])}
        have.update({s["id"]: s for s in gone if s["date"][:7] == m})
        f.write_text(json.dumps(sorted(have.values(), key=lambda s: (s["date"], -s["rank"]), reverse=True), ensure_ascii=False, indent=1), "utf-8")
    months = [{"month": f.stem, "count": len(json.loads(f.read_text("utf-8")))} for f in sorted(box.glob("????-??.json"), reverse=True)]
    (box / "index.json").write_text(json.dumps(months), "utf-8")
    subprocess.run(["git", "-C", str(ROOT), "add", "archive"], check=False)
data["stories"] = st[:200]; data["at"] = now.isoformat(timespec="seconds")
(ROOT / "news.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
print(f"added {added}, updated {changed}, total {len(data['stories'])}")
if gone: print(f"moved {len(gone)} old stories to archive/ (expected: commit the archive files together with news.json)")
for f in failed: print("REJECTED", f)
