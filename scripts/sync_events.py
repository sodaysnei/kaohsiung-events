"""把 Muse 每天整理的活動資料同步到 data/events.json。資料不正常就不更新，並讓排程顯示失敗。"""
import datetime as dt, json, os, re, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from source_rules import fix_source

OUT = "data/events.json"
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def stop(msg):
    print("::error::" + msg)
    sys.exit(1)


def load(src):
    if src.startswith("https://"):
        with urllib.request.urlopen(src, timeout=60) as r:
            return r.read().decode("utf-8")
    with open(src, encoding="utf-8") as f:
        return f.read()


def good(e):
    try:
        return (all(isinstance(e[k], str) and e[k].strip() for k in ("t", "s", "e", "v", "d", "c"))
                and DATE.match(e["s"]) and DATE.match(e["e"])
                and dt.date.fromisoformat(e["s"]) <= dt.date.fromisoformat(e["e"]))
    except (KeyError, TypeError, ValueError):
        return False


def main(src):
    try:
        data = json.loads(load(src))
        events, updated = data["events"], data["updated"]
        when = dt.datetime.fromisoformat(updated.replace("Z", "+00:00"))
        if not isinstance(events, list):
            raise ValueError("events 不是清單")
    except Exception as ex:
        stop(f"讀不到 Muse 的活動資料，網站維持原樣：{type(ex).__name__} {ex}")
    old = json.load(open(OUT, encoding="utf-8"))
    kept = [e for e in events if good(e)]
    shaped = len(kept)
    kept = [x for x in (fix_source(e) for e in kept) if x]
    if shaped > len(kept):
        print(f"::notice::{shaped - len(kept)} 筆只有彙整網站當來源、沒有官方公告，不上架")
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=8)).date().isoformat()
    live = lambda xs: sum(e["e"] >= today for e in xs)
    if shaped < len(events) * 0.9:
        stop(f"{len(events) - shaped} 筆格式不對，網站維持原樣")
    if live(kept) < 30 or live(kept) < live(old["events"]) * 0.5:
        stop(f"進行中的活動只剩 {live(kept)} 筆（原本 {live(old['events'])} 筆），網站維持原樣")
    age = (dt.datetime.now(dt.timezone.utc) - when).total_seconds() / 3600
    if age > 30:
        stop(f"Muse 已經 {age:.0f} 小時沒有更新，請到 Muse 看每日排程")
    if updated <= old.get("updated", ""):
        print("沒有新資料")
        return
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"updated": updated, "events": kept}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"更新為 {len(kept)} 筆")


main(sys.argv[1] if len(sys.argv) > 1 else os.environ["EVENTS_URL"])
