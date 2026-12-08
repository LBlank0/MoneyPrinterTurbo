# Channel preset: Elikin (Italian, dogs and cats)

First channel of the youbot project. Free stack only.

| Piece | Choice | Cost |
|---|---|---|
| Script | Gemini free tier, Groq free tier, or Claude Code CLI with your subscription | free |
| Voice | Edge TTS `it-IT-IsabellaNeural` (alt: `it-IT-DiegoNeural`) | free |
| Footage | Pexels API | free |
| Format | 9:16 Shorts, 40-55 s, Italian subtitles | |

## One-time setup

1. Install `uv` and run `uv sync` in the repository root.
2. Copy `config.example.toml` to `config.toml` (never commit it) and set:
   - `llm_provider = "gemini"` and `gemini_api_key` (free key at https://aistudio.google.com/apikey).
     Use a Flash model in `gemini_model_name`; the default Pro model may not be on the free tier.
   - `pexels_api_keys = ["..."]` (free key at https://www.pexels.com/api/).
3. Review scripts first: `bash channels/elikin-it/run.sh script`
4. Then make the videos: `bash channels/elikin-it/run.sh`
   Output: `storage/tasks/<task-id>/final-1.mp4`.

## Files

- `system_prompt_it.txt`: hook → cause → 2-3 steps → vet warning → question. Replace it with the patterns found by the outlier research once it runs.
- `tasks.jsonl`: first 10 topics (placeholders until outlier research picks proven ones).
- `run.sh`: batch command with the Italian voice and Shorts settings.

Keep a human check before publishing: pet-health advice can be wrong.
