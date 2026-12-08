"""Send approved queue items to Postiz, scheduled at their slot on YouTube and Instagram.

Needs a self-hosted Postiz (free, docker) and two environment variables:
    POSTIZ_URL      e.g. http://localhost:5000/api/public/v1
    POSTIZ_API_KEY  from Postiz > Settings > Public API

Run from the repository root:
    uv run python publisher/publish.py --list-integrations   # find ids for channels.toml
    uv run python publisher/publish.py                        # schedule every approved item
    uv run python publisher/publish.py --draft                # push as Postiz drafts instead
    uv run python publisher/publish.py --dry-run              # show what would be sent

Postiz's public API allows 30 requests an hour; each video uses 2-3, so big
backlogs are sent over several runs (the script stops politely at the limit).
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from publisher import queue_lib as q  # noqa: E402

REQUEST_BUDGET = 28


class Postiz:
    def __init__(self, dry_run: bool = False):
        self.base = os.environ.get("POSTIZ_URL", "http://localhost:5000/api/public/v1").rstrip("/")
        self.key = os.environ.get("POSTIZ_API_KEY", "")
        self.dry_run = dry_run
        self.used = 0
        if not self.key and not dry_run:
            sys.exit("POSTIZ_API_KEY is not set")

    def _call(self, method: str, path: str, **kw):
        if self.used >= REQUEST_BUDGET:
            raise RuntimeError("hourly Postiz request budget reached; run again in an hour")
        self.used += 1
        r = requests.request(method, f"{self.base}{path}", headers={"Authorization": self.key}, timeout=600, **kw)
        r.raise_for_status()
        return r.json()

    def integrations(self):
        return self._call("GET", "/integrations")

    def upload(self, path: Path) -> dict:
        if self.dry_run:
            return {"id": f"dry-{path.name}", "path": f"dry://{path.name}"}
        with open(path, "rb") as f:
            return self._call("POST", "/upload", files={"file": (path.name, f)})

    def create_post(self, body: dict) -> dict:
        if self.dry_run:
            import json
            print(json.dumps(body, ensure_ascii=False, indent=2)[:3000])
            return {"dry_run": True}
        return self._call("POST", "/posts", json=body)


def write_manual_youtube_sheet(item: Path, meta: dict) -> None:
    slot = datetime.fromisoformat(meta["slot"])
    yt = meta["youtube"]
    (item / "YOUTUBE_UPLOAD.txt").write_text(
        "Upload in YouTube Studio (Create > Upload) and set 'Schedule':\n\n"
        f"Video:      video.mp4\nThumbnail:  thumb.jpg\nSchedule:   {slot:%d/%m/%Y %H:%M} (Europe/Rome)\n\n"
        f"TITLE\n{yt['title']}\n\nDESCRIPTION\n{yt['description']}\n\nTAGS\n{', '.join(yt['tags'])}\n",
        encoding="utf-8",
    )


def publish_item(item: Path, cfg: dict, api: Postiz, as_draft: bool) -> None:
    meta = q.read_meta(item)
    slot = datetime.fromisoformat(meta["slot"])
    if slot <= datetime.now(slot.tzinfo):
        slot = q.next_free_slot(cfg, after=datetime.now(timezone.utc))
        print(f"{item.name}: slot already passed, moved to {slot:%a %d %b %H:%M}")
        meta["slot"] = slot.isoformat()

    posts = []
    video = api.upload(item / "video.mp4")
    media = [{"id": video["id"], "path": video["path"], "thumbnailTimestamp": meta.get("cover_frame_ms", 0)}]

    youtube_manual = cfg.get("youtube_mode") == "manual" or not cfg.get("youtube_integration")
    if youtube_manual:
        write_manual_youtube_sheet(item, meta)
    else:
        thumb = api.upload(item / "thumb.jpg")
        yt = meta["youtube"]
        posts.append({
            "integration": {"id": cfg["youtube_integration"]},
            "value": [{"content": yt["description"], "image": media}],
            "settings": {
                "__type": "youtube",
                "title": yt["title"],
                "type": "public",
                "selfDeclaredMadeForKids": cfg.get("made_for_kids", "no"),
                "thumbnail": {"id": thumb["id"], "path": thumb["path"]},
                "tags": [{"value": t, "label": t} for t in yt["tags"]],
            },
        })
    if cfg.get("instagram_integration"):
        posts.append({
            "integration": {"id": cfg["instagram_integration"]},
            "value": [{"content": meta["instagram"]["caption"], "image": media}],
            "settings": {"__type": "instagram", "post_type": "post"},  # a single video posts as a Reel
        })

    if posts:
        result = api.create_post({
            "type": "draft" if as_draft else "schedule",
            "date": slot.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "shortLink": False,
            "tags": [],
            "posts": posts,
        })
        meta["postiz"] = {"response": result, "sent": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if api.dry_run:
        return
    meta["status"] = "scheduled"
    meta["youtube_manual"] = youtube_manual
    q.write_meta(item, meta)
    where = ", ".join(["YouTube" if not youtube_manual else "YouTube (manual sheet)"]
                      + (["Instagram"] if cfg.get("instagram_integration") else []))
    print(f"{item.name}: {'draft' if as_draft else 'scheduled'} for {slot:%a %d %b %H:%M} on {where}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--channel", help="only this channel")
    ap.add_argument("--draft", action="store_true", help="create Postiz drafts instead of scheduled posts")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list-integrations", action="store_true")
    args = ap.parse_args()

    api = Postiz(dry_run=args.dry_run)
    if args.list_integrations:
        for i in api.integrations():
            print(f"{i['id']}\t{i.get('identifier')}\t{i.get('name')}")
        return 0

    channels = q.load_config()
    for item in q.items(args.channel):
        meta = q.read_meta(item)
        if meta.get("status") != "approved":
            continue
        try:
            publish_item(item, channels[meta["channel"]], api, args.draft)
        except RuntimeError as e:
            print(e)
            break
    q.export_csv(q.QUEUE_ROOT / "queue.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
