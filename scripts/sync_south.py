"""台南、屏東的活動：文化部開放資料、屏東縣政府活動行事曆、臺南文化中心，加上 data/south-manual.json（查證過主辦公告的），
整理成 data/events-south.json。某個來源讀不到就沿用它上次的資料；全部讀不到才算失敗。"""
import datetime as dt, html, json, os, re, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

OUT, MANUAL, PLACES = "data/events-south.json", "data/south-manual.json", "data/south-places.json"
MOC = "https://cloud.culture.tw/frontsite/trans/SearchShowAction.do?method=doFindTypeJ&category=%d"
PT = "https://calendar.pthg.gov.tw"
TMCC = "https://www.tmcc.gov.tw"
TN_CAL = {"1qbssflhbr0teujg0q8f8jn8ck": "其他", "hf9v5uidr9rkudl0klth8aoqr4": "展覽藝文", "ebmhvfutlf0sfn7h41lo652s94": "其他",
          "06iusr42rp6gt0gnofi70uulik": "節慶燈會", "5csnm0hu3kl0s6muk2hd1c7mqs": "其他", "lcer6ho5d0vrh9q6956jhe7dk4": "運動賽事"}
# 文化部類別：1 音樂 2 戲劇 3 舞蹈 4 親子 5 獨立音樂 6 展覽 8 電影 11 綜藝 17 演唱會（講座、研習、徵選不收）
KIND = {1: "音樂演唱", 2: "展覽藝文", 3: "展覽藝文", 4: "親子", 5: "音樂演唱", 6: "展覽藝文", 8: "其他", 11: "其他", 17: "音樂演唱"}
PT_TOWNS = "屏東市 潮州鎮 東港鎮 恆春鎮 萬丹鄉 長治鄉 麟洛鄉 九如鄉 里港鄉 鹽埔鄉 高樹鄉 萬巒鄉 內埔鄉 竹田鄉 新埤鄉 枋寮鄉 新園鄉 崁頂鄉 林邊鄉 南州鄉 佳冬鄉 琉球鄉 車城鄉 滿州鄉 枋山鄉 三地門鄉 霧臺鄉 瑪家鄉 泰武鄉 來義鄉 春日鄉 獅子鄉 牡丹鄉".split()
# 課程、講座、說故事、行政活動，和大活動底下的典禮都不收
SKIP = re.compile("課程|講座|工作坊|研習|說故事|繪本|培育台語|疫苗|考試|表揚|揭牌|捐贈|誓師|宣導|記者會|成果展|成果發表|畢業音樂會|年度公演|聯合運動會|開幕式|開幕儀式|開幕典禮|開幕活動|燈區巡禮|發紅包|早鳥票|導覽|無限卡|說明會|行動圖書館|閱書|徵件|招募|報名")
now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)
today = now.date().isoformat()
far = (now.date() + dt.timedelta(days=400)).isoformat()


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        return r.read().decode("utf-8-sig", "ignore")


def text(s):
    s = re.sub(r"<(script|style).*?</\1>", " ", s or "", flags=re.S)
    s = html.unescape(re.sub(r"<br\s*/?>|</p>|</div>|</li>", " ", s))
    return re.sub(r"\s+", " ", re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", html.unescape(re.sub(r"<[^>]+>", "", s)))).strip()


def brief(s, n=110):
    """取前面幾句，不切斷句子。"""
    s = text(s)
    if len(s) <= n:
        return s
    cut = max(s[:n].rfind(c) for c in "。！？")
    return s[:cut + 1] if cut > 20 else s[:n - 1] + "…"


def key(s):
    return re.sub(r"[^0-9a-z一-鿿]", "", s.lower().replace("臺", "台"))


def grams(s):
    return {s[i:i + 2] for i in range(len(s) - 1)}


def like(a, b, need=0.6):
    """兩個名稱是不是同一個活動；有《》的先比書名號裡的字。"""
    m, n = (re.search(r"《([^》]+)》", x) for x in (a, b))
    x, y = (key(m.group(1)), key(n.group(1))) if m and n else (key(a), key(b))
    p, q = grams(x), grams(y)
    return x == y or bool(p and q and len(p & q) / min(len(p), len(q)) >= need)


def same(a, b):
    if a["city"] != b["city"] or a["d"] != b["d"]:
        return False
    long = lambda e: (dt.date.fromisoformat(e["e"]) - dt.date.fromisoformat(e["s"])).days > 7
    if a["s"] == b["s"] or a["e"] == b["e"]:
        return like(a["t"], b["t"])
    return long(a) and long(b) and a["s"] <= b["e"] and b["s"] <= a["e"] and like(a["t"], b["t"], 0.8)


def event(**k):
    e = dict(t="", s="", e="", time=None, v="", d="", city="", c="其他", themes=[], stalls=False, stallN=None, food=False, stage=False,
             free=None, price=None, sessions=None, ticket=None, hours=None, closed=None, type=None, desc="", src="", srcName="",
             lat=None, lng=None, geo="approx")
    e.update(k)
    return e


def say(sessions):
    """[(日期, 起, 迄)] 寫成「1/30 19:30；1/31 14:30」，同一天只有一場就寫起訖。"""
    days = {}
    for d, a, b in sessions:
        days.setdefault(d, []).append((a, b))
    if len(days) == 1:
        x = next(iter(days.values()))
        return f"{x[0][0]}-{x[0][1]}" if len(x) == 1 and x[0][1] > x[0][0] else "、".join(a for a, _ in x)
    return "；".join(f"{int(d[5:7])}/{int(d[8:])} " + "、".join(a for a, _ in x) for d, x in days.items())


def moc():
    def one(n):
        return n, json.loads(get(MOC % n))
    with ThreadPoolExecutor(3) as ex:
        data = list(ex.map(one, KIND))
    if not any(l for _, l in data):
        raise ValueError("文化部回傳空資料")
    out = []
    for n, rows in data:
        for a in rows:
            src = next((u for u in (a.get("sourceWebPromote"), a.get("webSales")) if re.match(r"^https?://[^/\s]+/\S+", u or "")), None)
            if not src or SKIP.search(a["title"]):
                continue
            by = {}
            for s in a["showInfo"]:
                m = re.match(r"^(?:([臺台]南市)|屏東縣)\s*(\S{1,3}?[區鄉鎮市])", s.get("location") or "")
                if m and s.get("time") and (m.group(1) or m.group(2) in PT_TOWNS):
                    by.setdefault(("台南" if m.group(1) else "屏東", m.group(2), s["locationName"].strip()), []).append(s)
            for (city, d, v), ss in by.items():
                f = lambda x: (x[:10].replace("/", "-"), x[11:16])
                ss.sort(key=lambda s: s["time"])
                kind = "節慶燈會" if re.search("光節|燈節", a["title"]) else KIND[n]
                base = dict(t=text(a["title"]), v=v or ss[0]["location"], d=d, city=city, c=kind,
                            type="performance" if n in (2, 3) else None, free=False if ss[0].get("onSales") == "Y" or "opentix" in src else None,
                            desc=brief(a.get("descriptionFilterHtml")) or f"{text(a['title'])}，在{v}登場。", src=src,
                            srcName="OPENTIX兩廳院文化生活" if "opentix" in src else a.get("sourceWebName") or "活動官網",
                            lat=float(ss[0]["latitude"]) if ss[0].get("latitude") else None, lng=float(ss[0]["longitude"]) if ss[0].get("longitude") else None)
                if n == 6 or any(f(s["time"])[0] != f(s["endTime"])[0] and f(s["endTime"])[1] > "06:00" for s in ss):
                    h = f"{f(ss[0]['time'])[1]}-{f(ss[0]['endTime'])[1]}"
                    out.append(event(**base, s=f(ss[0]["time"])[0], e=max(f(s["endTime"])[0] for s in ss), time=h if h[:5] != h[6:] else None))
                    continue
                runs = []  # 場次隔超過兩天就分開列，才不會被當成長期活動
                for s in ss:
                    day, a1 = f(s["time"])
                    if runs and (dt.date.fromisoformat(day) - dt.date.fromisoformat(runs[-1][-1][0])).days <= 2:
                        runs[-1].append((day, a1, f(s["endTime"])[1]))
                    else:
                        runs.append([(day, a1, f(s["endTime"])[1])])
                for r in runs:
                    out.append(event(**base, s=r[0][0], e=r[-1][0], time=say(r)))
    return out


def pt_kind(t):
    for c, w in (("市集", "市集|餃朋友"), ("運動賽事", "錦標賽|鬥牛賽|盃|運動會|街舞祭"), ("親子", "紙風車|親子|兒童"),
                 ("音樂演唱", "音樂會|音樂饗宴|演唱會|獨奏|南國趴"), ("展覽藝文", "特展|美術館|故事展覽|掌中|戲劇|音樂劇|馬戲|木偶|紙影|相聲|文學展|藝術節"),
                 ("節慶燈會", "燈節|藝術季|溫泉季|尖炮|夜祭|曖曖|博覽會|聖誕|光旅|節|祭")):
        if re.search(w, t):
            return c
    return "其他"


def pingtung():
    j = json.loads(get(PT + "/Home/JSON"))
    rows = j if isinstance(j, list) else next(v for v in j.values() if isinstance(v, list))
    q = urllib.parse.urlencode({"start": today, "end": far})
    ids = {}
    for x in json.loads(get(f"{PT}/Api/Activity/QueryShowedByTime?{q}")):
        ids.setdefault((key(x["title"]), x["start"][:10].replace("/", "-")), x["extendedProps"]["id"])
        ids.setdefault(key(x["title"]), x["extendedProps"]["id"])
    out = []
    for x in rows:
        raw, d = text(x["title"]), (x.get("activeArea") or "").strip()
        if d not in PT_TOWNS or SKIP.search(raw):
            continue
        s, e = x["startDate"][:10].replace("/", "-"), x["endDate"][:10].replace("/", "-")
        a, b = x["startDate"][11:16], x["endDate"][11:16]
        i = ids.get((key(raw), s)) or ids.get(key(raw))
        if b < "06:00" and e > s:  # 跨夜活動算前一天
            e = (dt.date.fromisoformat(e) - dt.timedelta(days=1)).isoformat()
        t = re.sub(r"^【(?:OPENTIX)?(?:售票|免票入場)】\s*|行銷活動$|精彩展出中$|\s+$", "", raw)
        v = re.sub(r"^屏東縣" + d + "|^" + d + r"(?=" + d[:2] + ")|^" + d + r"(?=.{3,})", "", text(x.get("locationAddress")) or d).strip()
        body = text(x.get("content"))
        for w in (raw, t, r"(20\d\d/)?\d{1,2}/\d{1,2}\s*[(（].[)）]\s*\d{1,2}[:：]\d\d\S*"):  # 開頭重複的名稱和日期不用再寫一次
            body = re.sub(r"^" + (w if w[0] == "(" else re.escape(w)) + r"[\s，。：:～]*", "", body)
        out.append(event(t=t, s=s, e=e, time=f"{a}-{b}" if a != b else a, v=v if v != d else d + "（詳細地點看公告）", d=d, city="屏東", c=pt_kind(t), stalls="市集" in t,
                         free=False if "售票】" in raw else True if "免票" in raw or re.search("免費(入場|參觀|觀賞)", body) else None,
                         desc=brief(body) or t, src=f"{PT}/Home/Detail/{i}" if i else PT + "/", srcName="屏東縣政府活動行事曆"))
    return out


def tmcc():
    ids = dict(re.findall(r'href="(/Event/C000014/[\w-]{30,})".*?activity-badge[^>]*>([^<]*)<', get(TMCC + "/Event/C000014"), re.S))
    if not ids:
        raise ValueError("臺南文化中心沒有活動連結")
    with ThreadPoolExecutor(4) as ex:
        pages = list(ex.map(lambda i: get(TMCC + i), ids))
    out = []
    for i, p in zip(ids, pages):
        side = p[p.find("kf-SideContent"):]
        item = {text(k): text(v) for k, v in re.findall(r'<span class="kf-title fs-6">([^<]*)</span>(.*?)</div>', side, re.S)}
        t = next(iter(item), "")
        v, free = item.get("活動地點", ""), item.get("票價", "")
        ss = re.findall(r"(20\d\d)/(\d\d)/(\d\d)\([^)]*\)\s*(\d\d:\d\d)", item.get("活動場次", ""))
        if not t or not v or not ss or SKIP.search(t) or "講座" in ids[i]:
            continue
        d = next((d for k, d in (("歸仁", "歸仁區"), ("台江", "安南區"), ("新化", "新化區"), ("新營", "新營區"), ("臺南文化中心", "東區")) if k in v), None)
        if not d:
            continue
        ss = sorted((f"{y}-{m}-{x}", h, "") for y, m, x, h in ss)
        body = p[p.find("kf-det-content"):]
        show = "展覽" in ids[i]
        c = {"展覽": "展覽藝文", "戲劇": "展覽藝文", "舞蹈": "展覽藝文", "音樂": "音樂演唱", "親子": "親子"}.get(ids[i].strip()) or pt_kind(t)
        about = re.sub(r"^活動名稱\s*[》：:].*?(活動(內容|介紹|簡介)\s*[》：:]|$)", "", text(body[body.find(">") + 1:body.find("相關圖片")]))
        out.append(event(t=t, s=ss[0][0], e=ss[-1][0], time=ss[0][1] + " 起" if show else "；".join(f"{int(x[5:7])}/{int(x[8:])} {h}" for x, h, _ in ss) if len(ss) > 1 else ss[0][1],
                         v=v, d=d, city="台南", c=c,
                         free=True if "免費" in free else False if re.search(r"\d", free) else None, price=free if re.search(r"\d", free) else None,
                         desc=brief(about) or f"{t}，在{v}登場。", src=TMCC + i, srcName="臺南文化中心"))
    return out


def tainan():
    """臺南市政府活動行事曆：市府公開的 Google 日曆（文化、展覽、觀旅、農業、體育、市府）。"""
    def one(x):
        return x[1], get(f"https://calendar.google.com/calendar/ical/{x[0]}%40group.calendar.google.com/public/basic.ics")
    with ThreadPoolExecutor(6) as ex:
        data = list(ex.map(one, TN_CAL.items()))
    out = []
    for c, s in data:
        for x in re.sub(r"\r?\n[ \t]", "", s).split("BEGIN:VEVENT")[1:]:
            f = lambda k: re.sub(r"\\([,;\\])", r"\1", (re.search(rf"^{k}[^:\r\n]*:(.*)$", x, re.M) or ["", ""])[1].strip()).replace("\\n", " ")
            a, b, t = f("DTSTART"), f("DTEND"), re.sub(r"^【[^】]*活動】\s*", "", text(f("SUMMARY")))
            m = re.match(r"(.*?),?\s*\d{3,6}\S*?[臺台]南市(\S{1,2}區)", f("LOCATION"))
            if not a or not b or not m or "RRULE" in x or SKIP.search(t):
                continue
            when = lambda z: dt.datetime.strptime(z[:13], "%Y%m%dT%H%M") + dt.timedelta(hours=8 if z.endswith("Z") else 0) if "T" in z else dt.datetime.strptime(z, "%Y%m%d")
            p, q = when(a), when(b)
            if "T" not in b:
                q -= dt.timedelta(days=1)
            raw = f("DESCRIPTION")
            u = re.search(r"https?://[^\s\"'<>]+/[^\s\"'<>]+", html.unescape(raw))
            k = pt_kind(t)
            out.append(event(t=t, s=p.date().isoformat(), e=q.date().isoformat(), time=f"{p:%H:%M}-{q:%H:%M}" if "T" in a else None, v=m.group(1).strip() or m.group(2),
                             d=m.group(2), city="台南", c=k if k != "其他" else c, stalls="市集" in t, free=True if "免費" in raw and "票價" not in raw else None,
                             desc=brief(re.sub(r"^活動(說明|內容|流程)[：:]?\s*", "", text(raw))) or t,
                             src=u.group(0) if u and "goo.gl" not in u.group(0) else "https://www.tainan.gov.tw/cp.aspx?n=14848", srcName="臺南市政府活動行事曆"))
    return out


def manual():
    return [event(**e) for e in json.load(open(MANUAL, encoding="utf-8"))["events"]] if os.path.exists(MANUAL) else []


def place(e, known):
    """沒有座標的，用場地名稱對照 data/south-places.json 或同城市同名場地；對不到就不放圖釘。"""
    for k, (la, ln) in known.items():
        if key(k) in key(e["v"]):
            e["lat"], e["lng"] = la, ln
            return


def main():
    old = json.load(open(OUT, encoding="utf-8"))["events"] if os.path.exists(OUT) else []
    picked, ok = manual(), 0
    for e in picked:
        e["by"] = "manual"
    for name, f in (("moc", moc), ("pt", pingtung), ("tn", tainan), ("tmcc", tmcc)):
        last = [e for e in old if e.get("by") == name and e["e"] >= today]
        try:
            new = [e for e in f() if today <= e["e"] and e["s"] <= far and e["e"] >= e["s"]]
            if len(last) >= 10 and len(new) < len(last) * 0.4:
                raise ValueError(f"只剩 {len(new)} 筆（原本 {len(last)} 筆）")
            ok += 1
        except Exception as ex:
            print(f"::warning::{name} 這次讀不到，沿用上次的 {len(last)} 筆：{type(ex).__name__} {ex}")
            new = last
        for e in new:
            e["by"] = name
        print(f"{name}：{len(new)} 筆")
        picked += new
    if not ok:
        print("::error::台南、屏東的來源全部讀不到，網站維持原樣")
        sys.exit(1)
    known, out = json.load(open(PLACES, encoding="utf-8")), []
    for e in picked:
        if e["e"] < today:
            continue
        m = next((x for x in out if same(x, e)), None)
        if not m:
            if e["lat"] is None:
                place(e, known)
            out.append(e)
            continue
        for k in ("lat", "lng", "price"):
            m[k] = e[k] if m[k] is None else m[k]
        if m["free"] is None:
            m["free"] = e["free"]
        if m["desc"].endswith("登場。") and not e["desc"].endswith("登場。"):  # 文化部常沒有介紹，改用縣市政府寫的
            m["desc"] = e["desc"]
    out.sort(key=lambda e: (e["s"], e["city"], e["t"], e["v"]))
    if out != old:
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump({"updated": today, "events": out}, f, ensure_ascii=False, indent=1)
            f.write("\n")
    print("台南 %d 筆、屏東 %d 筆" % tuple(sum(e["city"] == c for e in out) for c in ("台南", "屏東")))


if __name__ == "__main__":
    main()
