"""Finds the newest video and Shorts for the front page.

YouTube often fails to answer, so this tries several times, in several ways,
and keeps what the live site already shows whenever something is missing.
It never stops the site from publishing.
"""
import json, os, re, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

HANDLE = "JW_Shields"
CHANNEL = "Gn9hXvVB-bTZU9Jop51E6w"  # channel ID without the leading "UC"
YT = os.environ.get("YT_BASE", "https://www.youtube.com")
SITE = os.environ.get("SITE_URL", "").rstrip("/")
ROUNDS = int(os.environ.get("ROUNDS", "8"))
WAIT = float(os.environ.get("WAIT", "12"))
MAX_SHORTS = 10
ID = r"([\w-]{11})(?![\w-])"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; jwshields-site)", "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "replace")


def feed(query):
    out = []
    for e in ET.fromstring(get(f"{YT}/feeds/videos.xml?{query}")).findall("a:entry", NS):
        vid, title, link = e.findtext("yt:videoId", "", NS), e.findtext("a:title", "", NS), e.find("a:link", NS)
        if vid and title:
            out.append({"id": vid, "title": title, "short": link is not None and "/shorts/" in link.get("href", "")})
    return out


def check(vid):
    """Title of a video if it is public and on JW's channel. '' if not. None if YouTube didn't answer."""
    try:
        d = json.loads(get(f"{YT}/oembed?format=json&url=" + urllib.parse.quote(f"https://www.youtube.com/watch?v={vid}", safe="")))
        return d["title"] if d.get("author_url", "").lower().endswith("/@" + HANDLE.lower()) else ""
    except urllib.error.HTTPError as e:
        return "" if e.code in (400, 401, 403, 404) else None
    except Exception:
        return None


def page(tab, pattern, want):
    ids = list(dict.fromkeys(re.findall(pattern, get(f"{YT}/@{HANDLE}/{tab}"))))
    out = []
    for vid in ids[: want + 8]:
        title = check(vid)
        if title:
            out.append({"id": vid, "title": title})
        if len(out) == want:
            break
    return out


VIDEO = [
    ("video list", lambda: feed("playlist_id=UULF" + CHANNEL)),
    ("videos page", lambda: page("videos", r'(?:/watch\?v=|"(?:videoId|contentId)":")' + ID, 1)),
]
SHORTS = [
    ("Shorts list", lambda: feed("playlist_id=UUSH" + CHANNEL)),
    ("Shorts page", lambda: page("shorts", r"/shorts/" + ID, MAX_SHORTS)),
    ("channel list", lambda: [v for v in feed("channel_id=UC" + CHANNEL) if v["short"]]),
]


def find(name, ways):
    for label, way in ways:
        try:
            found = way()
        except Exception as e:
            print(f"  {name}: {label} failed ({e})")
            continue
        if found:
            print(f"  {name}: {len(found)} from {label}")
            return [{"id": v["id"], "title": v["title"]} for v in found]
        print(f"  {name}: {label} was empty")
    return []


def by_hand():
    """Links pasted into scripts/by-hand.txt, one per line: link | title"""
    video, shorts = [], []
    try:
        for line in open("scripts/by-hand.txt", encoding="utf-8"):
            m = None if line.startswith("#") else re.search(r"(shorts/|v=|youtu\.be/|live/)" + ID, line)
            if m:
                title = line.split("|", 1)[1].strip() if "|" in line else (check(m[2]) or "Watch on YouTube")
                (shorts if m[1] == "shorts/" else video).append({"id": m[2], "title": title})
    except OSError:
        pass
    return {"video": video, "shorts": shorts}


def main():
    old = {"video": [], "shorts": []}
    try:
        old.update(json.loads(get(f"{SITE}/videos.json")))
        print(f"Already on the site: {len(old['video'])} video, {len(old['shorts'])} Shorts")
    except Exception as e:
        print(f"Nothing saved on the site yet ({e})")
    video, shorts = [], []
    for n in range(ROUNDS):
        print(f"Try {n + 1} of {ROUNDS}")
        video = video or find("Video", VIDEO)
        shorts = shorts or find("Shorts", SHORTS)
        if video and shorts:
            break
        if n + 1 < ROUNDS:
            time.sleep(WAIT)
    hand = by_hand()
    seen = {v["id"] for v in shorts}
    for v in old["shorts"] + hand["shorts"]:  # top up with ones we already knew, unless they were deleted
        if len(shorts) < MAX_SHORTS and v["id"] not in seen and check(v["id"]) != "":
            shorts.append(v)
            seen.add(v["id"])
    result = {"video": (video or old["video"] or hand["video"])[:1], "shorts": shorts[:MAX_SHORTS]}
    for path in ("data/videos.json", "static/videos.json"):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
    if os.environ.get("GITHUB_STEP_SUMMARY"):  # a readable report on the run's page
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(f"## Found {len(result['video'])} video and {len(result['shorts'])} Shorts\n\n")
            for kind in ("video", "shorts"):
                for v in result[kind]:
                    f.write(f"- {'Video' if kind == 'video' else 'Short'}: {v['title']} (https://youtu.be/{v['id']})\n")
    print(f"RESULT: {len(result['video'])} video, {len(result['shorts'])} Shorts")


main()
