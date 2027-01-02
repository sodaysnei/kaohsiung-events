"""把 Google 試算表「活動收集表」（Gemini 查網站、Muse 查社群）整理成 data/events-sheet.json。
不合格的列跳過並列出原因；整份讀不到就維持原樣，讓排程顯示失敗。"""
import datetime as dt, json, os, re, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from source_rules import fix_source
from sync_south import PT_TOWNS

OUT = "data/events-sheet.json"
TABS = ("網站_Gemini", "社群_Muse")
CATS = {"市集", "音樂演唱", "展覽藝文", "節慶燈會", "親子", "運動賽事", "其他"}
AREAS = set("新興 前金 鹽埕 鼓山 苓雅 三民 左營 楠梓 前鎮 旗津 小港 鳳山 林園 大寮 大樹 大社 仁武 鳥松 岡山 橋頭 燕巢 田寮 阿蓮 路竹 湖內 茄萣 永安 彌陀 梓官 旗山 美濃 六龜 甲仙 杉林 內門 茂林 桃源 那瑪夏".split())
BOOL = {"是": True, "否": False}
now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)
today = now.date()


TN_AREAS = set("中西 東 南 北 安平 安南 永康 歸仁 新化 左鎮 玉井 楠西 南化 仁德 關廟 龍崎 官田 麻豆 佳里 西港 七股 將軍 學甲 北門 新營 後壁 白河 東山 六甲 下營 柳營 鹽水 善化 大內 山上 新市 安定".split())


def where(t):
    """行政區欄：高雄寫「左營」或「高雄市左營區」，台南、屏東要寫「台南市永康區」「屏東縣恆春鎮」。回傳（城市, 行政區）。"""
    t = t.replace("臺", "台").replace(" ", "")
    if t.startswith("台南"):
        a = re.sub(r"^台南市?|區$", "", t)
        return ("台南", a + "區") if a in TN_AREAS else None
    if t.startswith("屏東縣") or t == "屏東市":
        a = re.sub(r"^屏東縣", "", t).replace("霧台", "霧臺")
        return ("屏東", a) if a in PT_TOWNS else None
    a = re.sub(r"^高雄市?|區$", "", t)
    return ("高雄", a + "區") if a in AREAS else None


def stop(msg):
    print("::error::" + msg)
    sys.exit(1)


def day(v):
    m = re.match(r"^(20\d\d)[-/.](\d{1,2})[-/.](\d{1,2})$", v)
    return dt.date(*map(int, m.groups())) if m else None


def key(s):
    return re.sub(r"[^0-9a-z一-鿿]", "", s.lower())


def place(venue, known):
    """場地名稱和已知場地相同或互相包含時，沿用那個座標。"""
    v = key(venue)
    hit = known.get(v)
    if hit or len(v) < 4:
        return hit
    near = [k for k in known if len(k) >= 4 and (k in v or v in k)]
    return known[max(near, key=len)] if near else None


def grams(s):
    return {s[i:i + 2] for i in range(len(s) - 1)}


def overlap(a, b):
    x, y = grams(a), grams(b)
    return len(x & y) / min(len(x), len(y)) if x and y else 0


def nameless(e, others):
    """攤商貼文常只寫「某地市集」；同一天、同場地已有正式名稱的市集時就不重複列。"""
    v, name = key(e["v"]), re.sub("市集$", "", key(e["t"]))
    return (e["c"] == "市集" and overlap(name, v) >= 0.99 and
            any(o["c"] == "市集" and (o["s"], o["e"]) == (e["s"], e["e"]) and overlap(key(o["v"]), v) >= 0.4 for o in others))


def convert(r, known):
    g = lambda k: str(r.get(k) or "").strip()
    if not g("活動名稱") or not g("場地"):
        return None, "缺名稱或場地"
    try:
        s = day(g("開始日"))
        e = day(g("結束日")) if g("結束日") else s
    except ValueError:
        s = e = None
    if not s or not e or e < s:
        return None, "日期不對"
    if e < today:
        return None, None
    if s > today + dt.timedelta(days=400):
        return None, "日期太遠"
    at = where(g("行政區"))
    if not at:
        return None, "行政區不是高雄、台南、屏東"
    if not re.match(r"^https?://[^/\s]+/\S+", g("來源連結")):
        return None, "來源沒有連到活動頁"
    pos = place(g("場地"), known[at[0]])
    e = fix_source(dict(official=g("官方公告連結"), officialName=g("官方公告名稱"), t=g("活動名稱"), s=s.isoformat(), e=e.isoformat(), time=g("時間") or None, v=g("場地"), d=at[1],
                c=g("類別") if g("類別") in CATS else "其他", themes=[], stalls=BOOL.get(g("有攤位"), False) or bool(g("攤數")),
                stallN=g("攤數") or None, food=BOOL.get(g("有食物"), False), stage=BOOL.get(g("舞台表演"), False),
                free={"是": False, "否": True}.get(g("要門票")), price=g("票價") or None, sessions=None, ticket=None,
                hours=None, closed=None, type=None, desc=g("說明")[:160], src=g("來源連結"),
                srcName=g("來源名稱") or "活動來源", lat=pos and pos[0], lng=pos and pos[1], geo="approx"))
    if e and at[0] != "高雄":
        e["city"] = at[0]
    return (e, None) if e else (None, "只有彙整網站當來源，請在「官方公告連結」欄附主辦或官方公告")


def main(src):
    try:
        if src.startswith("https://"):
            with urllib.request.urlopen(src, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8"))
        else:
            data = json.load(open(src, encoding="utf-8"))
        if "tabs" not in data and "events" in data:
            print("::warning::Apps Script 還沒開放讀取活動收集表，這次略過")
            return
        tabs = data["tabs"]
        rows = [(t, dict(zip(tabs[t][0], x))) for t in TABS for x in tabs[t][1:] if any(str(c).strip() for c in x)]
    except Exception as ex:
        stop(f"讀不到活動收集表，網站維持原樣：{type(ex).__name__} {ex}")
    known, others = {"高雄": {}, "台南": {}, "屏東": {}}, []
    for f in ("data/events.json", "data/events-extra.json", "data/events-south.json"):
        for e in json.load(open(f, encoding="utf-8"))["events"]:
            others.append(e)
            if e.get("lat") is not None:
                known[e.get("city", "高雄")].setdefault(key(e["v"]), (e["lat"], e["lng"]))
    out, seen = [], set()
    for tab, r in rows:
        e, why = convert(r, known)
        if why:
            print(f"::warning::{tab}「{str(r.get('活動名稱'))[:30]}」跳過：{why}")
        if e and nameless(e, others + out):
            print(f"{tab}「{e['t']}」同場地已有正式名稱的市集，不重複列")
        elif e and (key(e["t"]), e["s"]) not in seen:
            seen.add((key(e["t"]), e["s"]))
            out.append(e)
    old = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {"events": []}
    live = sum(e["e"] >= today.isoformat() for e in old["events"])
    if live >= 10 and len(out) < live * 0.5:
        stop(f"活動收集表只剩 {len(out)} 筆（原本 {live} 筆），網站維持原樣")
    if out != old["events"]:
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump({"updated": now.strftime("%Y-%m-%d"), "events": out}, f, ensure_ascii=False, indent=1)
            f.write("\n")
    print(f"收集表 {len(rows)} 列，可用 {len(out)} 筆")


main(sys.argv[1] if len(sys.argv) > 1 else os.environ["EVENTS_URL"] + "?part=sheet")
