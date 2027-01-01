"""YouTubeの配信状況を集めて streams.json に保存する"""
import json, os, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

HANDLES = ["@sanninshow", "@p-pchannel", "@norunine",
           "@anijyagame", "@LayerQ", "@dkomusubi"]
OUT = "streams.json"
JST = timezone(timedelta(hours=9))


def api(path, **params):
    url = f"https://www.googleapis.com/youtube/v3/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"X-goog-api-key": os.environ["YOUTUBE_API_KEY"]})
    with urllib.request.urlopen(req, timeout=15) as res:
        return json.load(res)


def jst(value):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(JST).isoformat(timespec="seconds")


def collect(handle, old):
    found = api("channels", part="snippet,contentDetails", forHandle=handle).get("items")
    if not found:
        raise ValueError("チャンネルが見つからない")
    ch = found[0]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    items = api("playlistItems", part="contentDetails", playlistId=uploads, maxResults=30)["items"]
    ids = [i["contentDetails"]["videoId"] for i in items]
    # 前回の配信予定・配信中は、一覧から外れても確認し続ける
    keep = old.get("upcoming", []) + ([old["live"]] if old.get("live") else [])
    ids += [v["url"].split("v=")[-1] for v in keep]
    ids = list(dict.fromkeys(ids))[:50]
    videos = api("videos", part="snippet,liveStreamingDetails", id=",".join(ids))["items"] if ids else []

    live, upcoming, done = None, [], []
    limit = datetime.now(JST) - timedelta(hours=12)
    for v in videos:
        sn, det = v["snippet"], v.get("liveStreamingDetails", {})
        url = f"https://www.youtube.com/watch?v={v['id']}"
        state = sn.get("liveBroadcastContent")
        if state == "live":
            live = {"status": "live", "title": sn["title"], "url": url,
                    "started_at": jst(det.get("actualStartTime"))}
        elif state == "upcoming":
            start = jst(det.get("scheduledStartTime"))
            if start and datetime.fromisoformat(start) > limit:
                upcoming.append({"title": sn["title"], "url": url, "starts_at": start})
        else:
            done.append({"video_id": v["id"], "title": sn["title"], "url": url,
                         "published_at": jst(sn["publishedAt"]),
                         "kind": "archive" if det.get("actualStartTime") else "video"})
    upcoming.sort(key=lambda x: x["starts_at"])
    done.sort(key=lambda x: x["published_at"], reverse=True)
    return {"channel_id": ch["id"], "handle": handle, "name": ch["snippet"]["title"],
            "live": live, "upcoming": upcoming, "videos": done[:6]}


def main():
    try:
        with open(OUT, encoding="utf-8") as f:
            previous = {c["handle"]: c for c in json.load(f)["channels"]}
    except FileNotFoundError:
        previous = {}
    channels, failed = [], []
    for handle in HANDLES:
        old = previous.get(handle, {})
        try:
            channels.append(collect(handle, old))
        except Exception as e:  # 1件失敗しても他は続ける
            print(f"{handle}: 取得失敗 ({e})")
            failed.append(handle)
            if old:
                channels.append(old)
    if len(failed) == len(HANDLES):
        raise SystemExit("全チャンネルの取得に失敗。APIキーを確認してね")
    for c in channels:  # サムネ画像のURLを付ける
        for v in c["videos"] + c["upcoming"] + ([c["live"]] if c["live"] else []):
            vid = v["url"].split("v=")[-1]
            v["thumbnail_url"] = f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg"
    data = {"updated_at": datetime.now(JST).isoformat(timespec="seconds"),
            "failed": failed, "channels": channels}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
