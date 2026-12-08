#!/usr/bin/env bash
# Generate a batch of Shorts for one channel and put them in the review queue.
# Run from the repository root:
#   bash publisher/run_channel.sh elikin-it
# Uses <preset_dir>/tasks.jsonl and <preset_dir>/system_prompt.txt from publisher/channels.toml.
set -euo pipefail
CHANNEL="${1:?usage: run_channel.sh <channel-id>}"
read -r PRESET VOICE LANG_CODE < <(uv run python - "$CHANNEL" <<'PY'
import sys; sys.path.insert(0, ".")
from publisher.queue_lib import load_config
c = load_config()[sys.argv[1]]
lang = "it-IT" if c["language"] == "Italian" else "en-US"
print(c["preset_dir"], c["voice"], lang)
PY
)
PROMPT="$PRESET/system_prompt.txt"
[ -f "$PROMPT" ] || PROMPT="$(ls "$PRESET"/system_prompt*.txt | head -1)"
mkdir -p storage/batches
SUMMARY="storage/batches/${CHANNEL}-$(date +%Y%m%d-%H%M%S).json"

uv run python cli.py \
  --batch-file "$PRESET/tasks.jsonl" \
  --video-language "$LANG_CODE" \
  --custom-system-prompt "$(cat "$PROMPT")" \
  --paragraph-number 1 \
  --video-source pexels \
  --video-aspect 9:16 \
  --voice-name "$VOICE" \
  --voice-rate 1.05 \
  --subtitle-enabled \
  --subtitle-position bottom \
  > "$SUMMARY" || echo "some tasks failed, see $SUMMARY"

uv run python publisher/package.py --channel "$CHANNEL" --summary "$SUMMARY"
echo "Done. Review with: uv run streamlit run publisher/review_app.py"
