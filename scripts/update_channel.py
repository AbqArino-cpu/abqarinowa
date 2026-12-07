#!/usr/bin/env python3
"""
تحديث بيانات القناة على الموقع تلقائيًا.

بيقرأ فيد RSS المجاني بتاع يوتيوب (مفيش API Key خالص) وبيحدّث:
  - آخر الفيديوهات
  - عدد المشتركين والمشاهدات وعدد الفيديوهات

وبيكتب النتيجة في data/channel.json، والموقع بيقرأ الملف ده.
بيشتغل من GitHub Actions كل 6 ساعات.
"""

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

CHANNEL_ID = "UCiBtQO7lmTP-RcJ3hW_Iocw"
CHANNEL_HANDLE = "abdo_alnajjar11"
FEED_URL = "https://www.youtube.com/feeds/videos.xml?channel_id=" + CHANNEL_ID
ABOUT_URL = "https://www.youtube.com/@" + CHANNEL_HANDLE + "/about?hl=en&gl=US"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(ROOT, "data", "channel.json")

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
HEADERS = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()


def parse_number(text):
    """'222,801 views' -> 222801 ; '1.2K' -> 1200 ; returns None when unknown."""
    if not text:
        return None
    cleaned = text.replace(",", "").replace("\u066c", "").replace("\u060c", "")
    match = re.search(r"(\d+(?:\.\d+)?)\s*([KMB])?", cleaned, re.I)
    if not match:
        return None
    value = float(match.group(1))
    suffix = (match.group(2) or "").upper()
    value *= {"": 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[suffix]
    return int(round(value))


def parse_feed(raw):
    root = ET.fromstring(raw)
    videos = []
    for entry in root.findall("atom:entry", NS):
        video_id = entry.findtext("yt:videoId", default="", namespaces=NS)
        if not video_id:
            continue
        title = entry.findtext("atom:title", default="", namespaces=NS).strip()
        published = entry.findtext("atom:published", default="", namespaces=NS)
        views = None
        stats = entry.find("media:group/media:community/media:statistics", NS)
        if stats is not None:
            try:
                views = int(stats.get("views"))
            except (TypeError, ValueError):
                views = None
        videos.append(
            {
                "id": video_id,
                "title": title,
                "published": published,
                "views": views,
            }
        )
    return videos


def parse_channel_stats(raw):
    """عدد المشتركين والمشاهدات والفيديوهات من صفحة القناة العامة."""
    html = raw.decode("utf-8", "replace")
    stats = {}

    patterns = {
        "subscribersText": r'"subscriberCountText":"([^"]+)"',
        "viewsText": r'"viewCountText":"([^"]+)"',
        "videosText": r'"videoCountText":"([^"]+)"',
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, html)
        if match:
            stats[key] = match.group(1).strip()

    # لو الصفحة رجعت بلغة تانية، بنحاول بالشكل العربي
    if "subscribersText" not in stats:
        match = re.search(r'"content":"([\d.,\u0660-\u0669]+)\s*مشترك', html)
        if match:
            stats["subscribersText"] = match.group(1) + " subscribers"
    if "viewsText" not in stats:
        match = re.search(r'"content":"([\d.,\u0660-\u0669]+)\s*مشاهد', html)
        if match:
            stats["viewsText"] = match.group(1) + " views"

    return {
        "subscribers": parse_number(stats.get("subscribersText")),
        "views": parse_number(stats.get("viewsText")),
        "videoCount": parse_number(stats.get("videosText")),
    }


def load_existing():
    try:
        with open(DATA_PATH, encoding="utf-8") as handle:
            data = json.load(handle)
            if isinstance(data, dict) and isinstance(data.get("videos"), list):
                return data
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return {"channel": {}, "videos": []}


def merge(existing, fresh):
    """أحدث الفيديوهات في الأول، وأي فيديو قديم بيفضل في الأرشيف."""
    fresh_by_id = {video["id"]: video for video in fresh}
    merged = []
    for video in fresh:
        merged.append(video)
    for video in existing.get("videos", []):
        if video.get("id") and video["id"] not in fresh_by_id:
            merged.append(video)
    # تنظيف الحقول الفاضية
    cleaned = []
    for video in merged:
        item = {"id": video["id"], "title": video.get("title", "")}
        if video.get("published"):
            item["published"] = video["published"]
        if video.get("views") is not None:
            item["views"] = video["views"]
        cleaned.append(item)
    return cleaned


def main():
    existing = load_existing()

    try:
        fresh = parse_feed(fetch(FEED_URL))
    except Exception as error:  # noqa: BLE001
        print("تعذر قراءة فيد RSS: %s" % error, file=sys.stderr)
        fresh = []

    stats = {}
    try:
        stats = parse_channel_stats(fetch(ABOUT_URL))
    except Exception as error:  # noqa: BLE001
        print("تعذر قراءة إحصاءات القناة: %s" % error, file=sys.stderr)

    channel = dict(existing.get("channel", {}))
    channel.setdefault("id", CHANNEL_ID)
    channel.setdefault("handle", "@" + CHANNEL_HANDLE)
    channel.setdefault("url", "https://youtube.com/@" + CHANNEL_HANDLE)
    for key, value in stats.items():
        if value is not None:
            channel[key] = value

    videos = merge(existing, fresh) if fresh else existing.get("videos", [])

    data = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "channel": channel,
        "videos": videos,
    }

    os.makedirs(os.path.dirname(DATA_PATH), exist_ok=True)
    with open(DATA_PATH, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
        handle.write("\n")

    print(
        "تم التحديث: %s فيديو | مشتركين: %s | مشاهدات: %s"
        % (len(videos), channel.get("subscribers"), channel.get("views"))
    )


if __name__ == "__main__":
    main()
