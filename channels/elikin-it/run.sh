#!/usr/bin/env bash
# Generate the Italian dogs-and-cats Shorts batch. Run from the repository root:
#   bash channels/elikin-it/run.sh            (full videos)
#   bash channels/elikin-it/run.sh script     (scripts only, to review first)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
STOP_AT="${1:-video}"
uv run python cli.py \
  --batch-file "$HERE/tasks.jsonl" \
  --video-language it-IT \
  --custom-system-prompt "$(cat "$HERE/system_prompt_it.txt")" \
  --paragraph-number 1 \
  --video-source pexels \
  --video-aspect 9:16 \
  --voice-name it-IT-IsabellaNeural-Female \
  --voice-rate 1.05 \
  --subtitle-enabled \
  --subtitle-position bottom \
  --stop-at "$STOP_AT"
