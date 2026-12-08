"""Review page: watch each queued Short, fix the text if needed, approve or reject.

Run from the repository root:
    uv run streamlit run publisher/review_app.py
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from publisher import queue_lib as q  # noqa: E402

st.set_page_config(page_title="Video review queue", layout="wide")
channels = q.load_config()

st.title("Video review queue")
c1, c2 = st.columns([2, 3])
channel = c1.selectbox("Channel", ["all"] + list(channels))
show = c2.multiselect("Status", q.STATUSES, default=["review", "approved"])

queue = [p for p in q.items(None if channel == "all" else channel) if q.read_meta(p)["status"] in show]
counts = {s: 0 for s in q.STATUSES}
for p in q.items(None if channel == "all" else channel):
    counts[q.read_meta(p)["status"]] += 1
st.caption(" · ".join(f"{s}: {n}" for s, n in counts.items()))

if not queue:
    st.info("Nothing here. New videos appear after publisher/run_channel.sh runs.")

for item in queue:
    meta = q.read_meta(item)
    cfg = channels[meta["channel"]]
    slot = datetime.fromisoformat(meta["slot"])
    with st.container(border=True):
        st.subheader(f"{cfg['display_name']} ({cfg['language']}) · {slot:%a %d %b %H:%M} · {meta['status']}")
        left, mid, right = st.columns([2, 1.3, 3])
        left.video(str(item / "video.mp4"))
        mid.image(str(item / "thumb.jpg"), caption="Cover / thumbnail")
        with right:
            key = item.name
            title = st.text_input("YouTube title", meta["youtube"]["title"], max_chars=100, key=f"t-{key}")
            desc = st.text_area("YouTube description", meta["youtube"]["description"], height=170, key=f"d-{key}")
            tags = st.text_input("Tags (comma separated)", ", ".join(meta["youtube"]["tags"]), key=f"g-{key}")
            cap = st.text_area("Instagram caption", meta["instagram"]["caption"], height=150, key=f"c-{key}")
            notes = st.text_input("Notes (e.g. why rejected)", meta.get("notes", ""), key=f"n-{key}")
            with st.expander("Script"):
                st.write(meta.get("script", ""))

            def save(status: str | None = None, _item=item, _meta=meta):
                _meta["youtube"].update({
                    "title": st.session_state[f"t-{_item.name}"],
                    "description": st.session_state[f"d-{_item.name}"],
                    "tags": [t.strip() for t in st.session_state[f"g-{_item.name}"].split(",") if t.strip()],
                })
                _meta["instagram"]["caption"] = st.session_state[f"c-{_item.name}"]
                _meta["notes"] = st.session_state[f"n-{_item.name}"]
                if status:
                    _meta["status"] = status
                q.write_meta(_item, _meta)
                q.export_csv(q.QUEUE_ROOT / "queue.csv")

            b1, b2, b3 = st.columns(3)
            locked = meta["status"] == "scheduled"
            b1.button("Approve", key=f"a-{key}", type="primary", disabled=locked, on_click=save, args=("approved",))
            b2.button("Save edits", key=f"s-{key}", disabled=locked, on_click=save)
            b3.button("Reject", key=f"r-{key}", disabled=locked, on_click=save, args=("rejected",))
            if locked:
                st.caption("Already sent to Postiz: change it there.")

st.divider()
st.caption("Approved videos are sent to Postiz by publisher/publish.py (run it by hand or on a timer).")
