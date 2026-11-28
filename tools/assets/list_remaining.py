import json
from pathlib import Path

m = json.load(open("local/assets/manifest.json", encoding="utf-8"))
p = json.load(open("local/assets/video_ai_progress.json", encoding="utf-8"))
all_src = [v["source"] for v in m["videos"]]
rem = [s for s in all_src if s not in p]
print(f"Remaining {len(rem)} videos:")
for s in rem:
    v_item = next(x for x in m["videos"] if x["source"] == s)
    dur = v_item.get("duration", 0)
    print(f"  {s:12} | duration: {dur:5.1f}s")
