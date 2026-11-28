import json
from pathlib import Path

p_path = Path("local/assets/video_ai_progress.json")
if not p_path.exists():
    print("No progress file yet.")
else:
    data = json.loads(p_path.read_text(encoding="utf-8"))
    print(f"Total processed in progress file: {len(data)}/67\n")
    for source, info in data.items():
        mp4 = info.get("mp4")
        dur = info.get("duration")
        proc = info.get("proc_seconds")
        st = info.get("status")
        print(f"[{st}] {source:12} | {dur:5.1f}s video | proc: {proc:5.1f}s | {mp4}")
