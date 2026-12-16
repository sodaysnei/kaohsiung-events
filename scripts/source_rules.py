"""來源規則（使用者 2026-12-16 指定）：別人做的活動彙整網站可以拿來發現活動，但不能當來源。
活動一定要有主辦單位或官方公告（場館、政府、主辦粉專、售票頁）的連結才能上架。網站 index.html 的 AGG 要同步改。"""
import urllib.parse

AGGREGATORS = ("jstmarket.tw", "wekengo.tw", "insidekaohsiung.com", "tainanoutlook.com",
               "twmarket.tw", "artemperor.tw", "artists.tw")


def is_aggregator(url):
    host = (urllib.parse.urlparse(url or "").hostname or "").lower()
    return any(host == a or host.endswith("." + a) for a in AGGREGATORS)


def fix_source(e):
    """有官方公告就把它當來源；只有彙整網站連結的活動回傳 None（不上架）。"""
    off = (e.get("official") or "").strip()
    name = e.pop("officialName", None)
    if off and not is_aggregator(off):
        e["official"] = off
        if is_aggregator(e.get("src")) or not e.get("src"):
            e["src"], e["srcName"] = off, name or "活動官方公告"
        return e
    e.pop("official", None)
    if is_aggregator(e.get("src")):
        return None
    return e
