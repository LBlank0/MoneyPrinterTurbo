"""Shared helpers for the per-channel review-and-publish queue.

Queue layout (inside the MoneyPrinterTurbo checkout, ignored by git):

    storage/queue/<channel>/<YYYY-MM-DD_HHMM>_<slug>/
        video.mp4      rendered Short (copied from storage/tasks/<task-id>/final-1.mp4)
        thumb.jpg      1080x1920 cover with the headline
        meta.json      title, descriptions, tags, slot, status, Postiz ids

Status flow:  review -> approved -> scheduled   (or rejected)
"""
from __future__ import annotations

import csv
import json
import re
import tomllib
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

PUBLISHER_DIR = Path(__file__).resolve().parent
REPO_ROOT = PUBLISHER_DIR.parent
QUEUE_ROOT = REPO_ROOT / "storage" / "queue"
TASKS_ROOT = REPO_ROOT / "storage" / "tasks"
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
STATUSES = ["review", "approved", "scheduled", "rejected"]


def load_config(path: Path | None = None) -> dict:
    with open(path or PUBLISHER_DIR / "channels.toml", "rb") as f:
        raw = tomllib.load(f)
    defaults = raw.get("defaults", {})
    channels = {}
    for key, values in raw.get("channels", {}).items():
        merged = dict(defaults)
        merged.update(values)
        merged["id"] = key
        channels[key] = merged
    return channels


def slugify(text: str, max_len: int = 40) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:max_len].rstrip("-") or "video"


def items(channel: str | None = None) -> list[Path]:
    """All queue item folders, sorted by slot."""
    roots = [QUEUE_ROOT / channel] if channel else sorted(QUEUE_ROOT.glob("*"))
    found = []
    for root in roots:
        if root.is_dir():
            found += [p for p in root.iterdir() if (p / "meta.json").is_file()]
    return sorted(found, key=lambda p: read_meta(p).get("slot", ""))


def read_meta(item: Path) -> dict:
    return json.loads((item / "meta.json").read_text(encoding="utf-8"))


def write_meta(item: Path, meta: dict) -> None:
    tmp = item / "meta.json.tmp"
    tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(item / "meta.json")


def taken_slots(channel: str) -> set[str]:
    return {
        read_meta(p)["slot"]
        for p in items(channel)
        if read_meta(p).get("status") != "rejected"
    }


def next_free_slot(cfg: dict, after: datetime | None = None) -> datetime:
    """First posting slot of the channel that is free and leaves time for review."""
    tz = ZoneInfo(cfg.get("timezone", "Europe/Rome"))
    earliest = (after or datetime.now(tz)).astimezone(tz) + timedelta(
        hours=float(cfg.get("review_lead_hours", 20))
    )
    taken = taken_slots(cfg["id"])
    days = {DAYS.index(d) for d in cfg["days"]}
    times = sorted(cfg["times"])
    day = earliest.date()
    for _ in range(400):
        if day.weekday() in days:
            for t in times:
                hh, mm = (int(x) for x in t.split(":"))
                slot = datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz)
                if slot >= earliest and slot.isoformat() not in taken:
                    return slot
        day += timedelta(days=1)
    raise RuntimeError(f"no free slot found for {cfg['id']}")


def export_csv(path: Path) -> None:
    """Flat queue list, e.g. for the dashboard's 'waiting for review' panel."""
    fields = ["channel", "slot", "status", "title", "task_id", "folder"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for item in items():
            m = read_meta(item)
            w.writerow({
                "channel": m["channel"],
                "slot": m["slot"],
                "status": m["status"],
                "title": m["youtube"]["title"],
                "task_id": m.get("task_id", ""),
                "folder": str(item.relative_to(REPO_ROOT)),
            })
