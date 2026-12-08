"""Turn rendered MoneyPrinterTurbo tasks into review-ready queue items.

For each task it writes title, description, tags and hashtags for YouTube Shorts
and Instagram Reels (with the LLM configured in config.toml), draws a cover
thumbnail, and books the channel's next free posting slot.

Run from the repository root:
    uv run python publisher/package.py --channel elikin-it --summary storage/last_batch.json
    uv run python publisher/package.py --channel elikin-it --task-id <id> [--task-id <id> ...]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import textwrap
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from publisher import queue_lib as q  # noqa: E402

FONT = q.REPO_ROOT / "resource" / "fonts" / "BeVietnamPro-Bold.ttf"
W, H = 1080, 1920


def _ffmpeg() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def _duration(video: Path) -> float:
    import imageio_ffmpeg

    _, secs = imageio_ffmpeg.count_frames_and_secs(str(video))
    return float(secs)


def _headline(title: str, max_chars: int = 42) -> str:
    text = re.sub(r"#\S+", "", title)
    text = "".join(ch for ch in text if ch.isalnum() or ch in " '?!,.:-àèéìòù").strip()
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0]
    return text.upper()


def make_thumbnail(video: Path, out: Path, headline: str, cfg: dict) -> float:
    """Frame from the video + big headline in the channel colours. Returns the frame time (s)."""
    at = max(0.5, min(_duration(video) * 0.3, 8.0))
    frame = out.with_suffix(".frame.jpg")
    subprocess.run(
        [_ffmpeg(), "-y", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", str(video),
         "-frames:v", "1", "-q:v", "2", str(frame)],
        check=True,
    )
    img = Image.open(frame).convert("RGB")
    # cover-crop to 9:16
    scale = max(W / img.width, H / img.height)
    img = img.resize((round(img.width * scale), round(img.height * scale)))
    left, top = (img.width - W) // 2, (img.height - H) // 2
    img = img.crop((left, top, left + W, top + H))

    draw = ImageDraw.Draw(img, "RGBA")
    font = ImageFont.truetype(str(FONT), 96)
    lines = textwrap.wrap(headline, width=16)[:4]
    line_h = 118
    block_h = line_h * len(lines) + 80
    y0 = int(H * 0.36) - block_h // 2
    draw.rectangle([0, y0, W, y0 + block_h], fill=cfg["accent"] + "E6")
    y = y0 + 40
    for line in lines:
        w = draw.textlength(line, font=font)
        draw.text(((W - w) / 2, y), line, font=font, fill=cfg["text_color"])
        y += line_h
    badge = ImageFont.truetype(str(FONT), 44)
    draw.text((48, 64), cfg["display_name"].upper(), font=badge, fill="#FFFFFF",
              stroke_width=3, stroke_fill="#000000")
    img.save(out, "JPEG", quality=90)
    frame.unlink(missing_ok=True)
    return at


def build_metadata(subject: str, script: str, cfg: dict) -> dict:
    from app.services import llm

    yt = llm.generate_social_metadata(subject, script, cfg["language"], "youtube_shorts")
    ig = llm.generate_social_metadata(subject, script, cfg["language"], "instagram_reels")

    def merge_tags(*groups):
        seen, out = set(), []
        for g in groups:
            for t in g:
                if t.lower() not in seen:
                    seen.add(t.lower())
                    out.append(t)
        return out

    yt_hashtags = merge_tags(yt["hashtags"], cfg["hashtags"])[:5]
    ig_hashtags = [h for h in merge_tags(ig["hashtags"], cfg["hashtags"]) if h.lower() != "#shorts"][:8]
    tags = merge_tags([h.lstrip("#") for h in yt["hashtags"]], cfg["base_tags"])
    # YouTube allows 500 characters of tags in total
    while len(",".join(tags)) > 480:
        tags.pop()
    return {
        "youtube": {
            "title": yt["title"][:100],
            "description": f"{yt['caption']}\n\n{cfg['footer']}\n\n{' '.join(yt_hashtags)}",
            "tags": tags,
        },
        "instagram": {
            "caption": f"{ig['caption']}\n\n{cfg['footer']}\n\n{' '.join(ig_hashtags)}"[:2200],
        },
    }


def package_task(task_id: str, cfg: dict) -> Path | None:
    task = q.TASKS_ROOT / task_id
    video = task / "final-1.mp4"
    if not video.is_file():
        print(f"skip {task_id}: no final-1.mp4 (stopped before the video stage?)")
        return None
    for existing in q.items(cfg["id"]):
        if q.read_meta(existing).get("task_id") == task_id:
            print(f"skip {task_id}: already queued in {existing.name}")
            return existing

    data = json.loads((task / "script.json").read_text(encoding="utf-8"))
    params = data.get("params") or {}
    subject = params.get("video_subject") or ""
    script = data.get("script") or ""

    meta = build_metadata(subject, script, cfg)
    slot = q.next_free_slot(cfg)
    item = q.QUEUE_ROOT / cfg["id"] / f"{slot:%Y-%m-%d_%H%M}_{q.slugify(meta['youtube']['title'])}"
    item.mkdir(parents=True, exist_ok=True)
    shutil.copy2(video, item / "video.mp4")
    frame_at = make_thumbnail(item / "video.mp4", item / "thumb.jpg",
                              _headline(meta["youtube"]["title"]), cfg)
    meta.update({
        "channel": cfg["id"],
        "task_id": task_id,
        "subject": subject,
        "script": script,
        "slot": slot.isoformat(),
        "cover_frame_ms": int(frame_at * 1000),
        "status": "review",
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "postiz": {},
        "notes": "",
    })
    q.write_meta(item, meta)
    print(f"queued {task_id} -> {item.relative_to(q.REPO_ROOT)} for {slot:%a %d %b %H:%M}")
    return item


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--channel", required=True)
    ap.add_argument("--summary", help="JSON summary printed by cli.py --batch-file")
    ap.add_argument("--task-id", action="append", default=[])
    args = ap.parse_args()

    channels = q.load_config()
    if args.channel not in channels:
        ap.error(f"unknown channel {args.channel}; known: {', '.join(channels)}")
    cfg = channels[args.channel]

    task_ids = list(args.task_id)
    if args.summary:
        summary = json.loads(Path(args.summary).read_text(encoding="utf-8"))
        task_ids += [t["task_id"] for t in summary.get("tasks", []) if t.get("status") == "succeeded"]
    if not task_ids:
        ap.error("give --summary or --task-id")

    for tid in task_ids:
        package_task(tid, cfg)
    q.export_csv(q.QUEUE_ROOT / "queue.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
