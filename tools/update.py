"""Merge checked stories into news.json. Usage: python3 tools/update.py changes.json
changes.json: {"stories": [...], "remove": ["id", ...], "markets": {...}}; every key is optional."""
import datetime, json, pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
CATS = "world gulf region business tech science sport health climate culture games life".split()
KW = datetime.timezone(datetime.timedelta(hours=3))
now = datetime.datetime.now(KW); today = now.date()
AR = re.compile(r"[\u0600-\u06FF]")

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
    if s["id"] in old: changed += old[s["id"]] != s
    else: added += 1
    old[s["id"]] = s
cut = (today - datetime.timedelta(days=14)).isoformat()
st = [s for s in old.values() if s["date"] >= cut]
st.sort(key=lambda s: s["rank"]); st.sort(key=lambda s: s["date"], reverse=True)
if len(st) < 5: sys.exit("REFUSED: fewer than 5 stories would remain")
if ch.get("markets"):
    if markets_ok(ch["markets"], data["markets"]): data["markets"] = ch["markets"]
    else: failed.append("markets: out of range or incomplete, old figures kept")
data["stories"] = st[:200]; data["at"] = now.isoformat(timespec="seconds")
(ROOT / "news.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
print(f"added {added}, updated {changed}, total {len(data['stories'])}")
for f in failed: print("REJECTED", f)
