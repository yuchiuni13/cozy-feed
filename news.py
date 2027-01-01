"""RSSからニュースを集めて news.json に積み上げる(AIは使わない)"""
import json, re, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

OUT = "news.json"
JST = timezone(timedelta(hours=9))


def gnews(query):
    q = urllib.parse.quote(query + " when:2d")
    return f"https://news.google.com/rss/search?q={q}&hl=ja&gl=JP&ceid=JP:ja"


# (媒体名, 直接のRSS, 直接がダメなときの予備)
FEEDS = {
    "game": [
        ("AUTOMATON", "https://automaton-media.com/feed/", gnews("site:automaton-media.com")),
        ("電ファミニコゲーマー", "https://news.denfamicogamer.jp/feed", gnews("電ファミニコゲーマー")),
        ("電撃オンライン", None, gnews("site:dengekionline.com")),
        ("ファミ通", None, gnews("site:famitsu.com")),
        ("", None, gnews("ゲーム セール")),
        ("", None, gnews("インディーゲーム 新作")),
    ],
    "drama": [("", None, gnews(q)) for q in
              ["海外ドラマ 配信開始", "海外ドラマ 新シーズン", "海外ドラマ (ミステリー OR 刑事 OR SF)", "洋画 公開日"]],
    "local": [("", None, gnews(q)) for q in
              ["静岡市 イベント", "静岡市 オープン", "静岡県 天気", "静岡 (通行止め OR 運休)", "静岡 防災"]],
        "stationery": [("", None, gnews(q)) for q in
                   ["文房具 新商品", "文具 限定 発売", "手帳 新作"]],
}
ADULT = ["エロ", "R18", "R-18", "18禁", "成人向け", "アダルト"]
HEAVY = ["死亡", "死去", "死傷", "遺体", "逮捕", "事件", "事故", "殺", "容疑", "はねられ", "詐欺"]
BLOCK = {"game": ADULT, "drama": ADULT, "local": HEAVY, "stationery": ADULT}
TAGS = {"sale": ["セール", "値下げ", "割引", "OFF", "オフ", "最安", "無料配布"],
        "indie": ["インディー", "インディ", "個人開発"]}


def parse(url, name):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (cozy-feed)"})
    with urllib.request.urlopen(req, timeout=15) as res:
        root = ET.fromstring(res.read())
    items = []
    for el in root.iter():
        if el.tag.split("}")[-1] not in ("item", "entry"):
            continue
        f = {}
        for child in el:
            key = child.tag.split("}")[-1]
            f.setdefault(key, (child.text or "").strip() or child.get("href", ""))
        title, link = f.get("title", ""), f.get("link", "")
        date = f.get("pubDate") or f.get("date") or f.get("published") or f.get("updated")
        if not (title and link.startswith("http") and date):
            continue
        try:
            when = (parsedate_to_datetime(date) if "," in date
                    else datetime.fromisoformat(date.replace("Z", "+00:00")))
        except (ValueError, TypeError):
            continue
        source = f.get("source") or name
        if f.get("source"):  # Google Newsは見出しの末尾に媒体名が付く
            title = title.removesuffix(f" - {source}")
        items.append({"title": title, "url": link, "source": source,
                      "published_at": when.astimezone(JST).isoformat(timespec="seconds")})
    return items


def key(title):
    return re.sub(r"\W", "", title).lower()


def main():
    try:
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)["genres"]
    except FileNotFoundError:
        old = {}
    now = datetime.now(JST)
    genres, failed, counts = {}, [], {}
    for genre, feeds in FEEDS.items():
        found = []
        for name, direct, backup in feeds:
            got = []
            for url in (direct, backup):
                if not url or got:
                    continue
                try:
                    got = parse(url, name)
                except Exception as e:
                    print(f"{genre} {name or url}: 失敗 ({e})")
            if not got:
                failed.append(name or genre)
            counts[name or urllib.parse.unquote(backup.split('q=')[1].split('&')[0])] = len(got)
            found += got
        merged, seen = [], set()
        # 前回分を先に並べて、同じ記事は最初に取ったほうを残す
        for item in old.get(genre, []) + found:
            k = key(item["title"])
            age = now - datetime.fromisoformat(item["published_at"])
            if k in seen or age > timedelta(days=7) or any(w in item["title"] for w in BLOCK[genre]) \
                    or (genre == "drama" and item["source"] == "アットエス"):  # 地元紙の混入を除く
                continue
            seen.add(k)
            if genre == "game":
                item["tags"] = [t for t, words in TAGS.items() if any(w in item["title"] for w in words)]
            merged.append(item)
        merged.sort(key=lambda x: x["published_at"], reverse=True)
        genres[genre] = merged[:400]
    for label, n in counts.items():
        print(f"{label}: {n}件")
    if not any(genres.values()):
        raise SystemExit("1件も取れなかった")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"updated_at": now.isoformat(timespec="seconds"),
                   "failed": sorted(set(failed)), "genres": genres}, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
