# Review-and-publish queue

Videos are generated, packaged and given a slot automatically. Colo only watches, fixes text if needed, and clicks Approve. Postiz then publishes on YouTube Shorts and Instagram Reels at the slot.

```
tasks.jsonl ─▶ MoneyPrinterTurbo (cli.py) ─▶ package.py ─▶ storage/queue/<channel>/ ─▶ review_app.py ─▶ publish.py ─▶ Postiz ─▶ YouTube + Instagram
 (topics)        video + subtitles + voice     title, desc,     status: review        Approve / edit /    schedule at      (published at
                                               tags, thumb,                           Reject              slot              the slot)
                                               slot
```

## Files

| File | What it does |
|---|---|
| `channels.toml` | One block per channel + language: voice, posting days and times, colours, tags, description footer, Postiz ids |
| `run_channel.sh <channel>` | Renders the channel's `tasks.jsonl` batch, then packages it into the queue |
| `package.py` | Writes YouTube title, description, tags and Instagram caption with the LLM from `config.toml`, draws a 1080x1920 cover, books the next free slot |
| `review_app.py` | Local review page: video, cover, editable text, Approve / Save / Reject |
| `publish.py` | Sends approved items to Postiz as scheduled posts (`--draft` for drafts, `--dry-run` to preview) |
| `queue_lib.py` | Queue folders, slots, `storage/queue/queue.csv` export for the dashboard |

## One-time setup (all free)

1. Copy this folder into the MoneyPrinterTurbo checkout as `publisher/`. Keep the channel presets in `channels/<id>/` (`tasks.jsonl` + `system_prompt*.txt`).
2. Self-host Postiz with Docker (https://docs.postiz.com). Connect each channel's YouTube and Instagram account in Postiz. Instagram needs a professional (Business or Creator) account.
3. In Postiz, create a Public API key. Then:
   `export POSTIZ_URL=http://localhost:5000/api/public/v1 POSTIZ_API_KEY=...`
4. `uv run python publisher/publish.py --list-integrations` and paste the ids into `channels.toml`.
5. YouTube: submit the free YouTube API audit form for your Google Cloud project on day one. Until it passes, videos uploaded through any API tool are locked as private, so keep `youtube_mode = "manual"`. The queue then writes a `YOUTUBE_UPLOAD.txt` sheet (title, description, tags, schedule time) next to each video for a 1-minute upload in YouTube Studio. Instagram works through Postiz from the start.

## Daily use

```bash
bash publisher/run_channel.sh elikin-it        # or a nightly cron / Task Scheduler entry per channel
uv run streamlit run publisher/review_app.py   # review and approve
uv run python publisher/publish.py             # send approved ones to Postiz
```

A new video never gets a slot sooner than `review_lead_hours` (20 h), so there is always time to review. If a slot passes before approval, `publish.py` moves the video to the next free slot.

## Notes

- Postiz's API allows 30 requests per hour; each video uses 2-3. Large backlogs go out over several runs.
- Shorts custom thumbnails opened to all creators in November 2026 in Studio; whether the API applies them to Shorts is not documented, so check the first few. Instagram uses the frame at `cover_frame_ms` as the Reel cover.
- Posting times in `channels.toml` are starting guesses. Tune them from analytics after 3-4 weeks.
