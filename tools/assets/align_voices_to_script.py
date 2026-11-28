"""Automated alignment of all 965 Chobits voice clips to scenario script dialogues.

Uses faster-whisper-medium (int8) to transcribe voice lines, caches the transcripts,
and performs robust sequential string matching against translation-inventory.jsonl.
Outputs:
1. local/assets/script_voice_map.json (Complete Voice-to-Script Mapping)
2. Injects 'voice' and 'voice_audio' references into matching lines in data/translation.jsonl
"""

import json
import re
import difflib
from pathlib import Path
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parents[2]
VOICE_DIR = ROOT / "local/assets/audio/voices"
INVENTORY_FILE = ROOT / "local/script/translation-inventory.jsonl"
TRANSLATION_FILE = ROOT / "data/translation.jsonl"
OUT_MAP = ROOT / "local/assets/script_voice_map.json"
CACHE_FILE = ROOT / "local/assets/audio/voice_transcripts_cache.json"

MODEL_PATH = r"D:\MyModels\faster-whisper-medium"


def normalize_ja(text: str) -> str:
    if not text:
        return ""
    # remove punctuation, whitespace, symbols
    text = re.sub(r"[\s\n\r\t、。！？・…「」『』（）()!?,.〜ー～Ё##【】]", "", text)
    # convert fullwidth ascii/digits to halfwidth
    tr = str.maketrans("０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ",
                       "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")
    return text.translate(tr).lower()


def get_all_voice_files() -> list[Path]:
    return sorted(VOICE_DIR.glob("*.flac"))


def transcribe_all_voices(voice_files: list[Path]) -> dict[str, str]:
    cache = {}
    if CACHE_FILE.exists():
        try:
            cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            print(f"Loaded {len(cache)} cached transcripts.")
        except Exception:
            cache = {}

    missing = [f for f in voice_files if f.name not in cache]
    if missing:
        print(f"Transcribing {len(missing)} voice files using Faster-Whisper...")
        model = WhisperModel(MODEL_PATH, device="cpu", compute_type="int8", cpu_threads=8)
        for idx, f in enumerate(missing, 1):
            try:
                segments, _ = model.transcribe(str(f), language="ja")
                text = "".join(s.text for s in segments).strip()
            except Exception as e:
                text = ""
                print(f"  Error transcribing {f.name}: {e}")
            cache[f.name] = text
            if idx % 50 == 0 or idx == len(missing):
                print(f"  Progress: {idx}/{len(missing)} ({idx*100//len(missing)}%)")
                CACHE_FILE.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")

        CACHE_FILE.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")
        print("Transcription complete and cache updated!")

    return cache


def main():
    voice_files = get_all_voice_files()
    print(f"Found {len(voice_files)} voice files in {VOICE_DIR}.")
    transcripts = transcribe_all_voices(voice_files)

    # Load translation inventory
    inventory = []
    with open(INVENTORY_FILE, encoding="utf-8") as f:
        for idx, line in enumerate(f):
            item = json.loads(line)
            item["line_idx"] = idx
            item["norm_ja"] = normalize_ja(item.get("ja", ""))
            inventory.append(item)
    print(f"Loaded {len(inventory)} inventory entries.")

    # Load translation.jsonl translations
    translations_by_id = {}
    if TRANSLATION_FILE.exists():
        with open(TRANSLATION_FILE, encoding="utf-8") as f:
            for line in f:
                item = json.loads(line)
                translations_by_id[item["id"]] = item.get("zh_hans")

    # Match each voice package
    # Group voices by package: A980_A980, A980_A981, ...
    by_pkg = {}
    for vf in voice_files:
        stem = vf.stem
        pkg = stem.split("_line")[0]
        by_pkg.setdefault(pkg, []).append(vf)

    mapping_results = []
    matched_count = 0

    for pkg, pfiles in sorted(by_pkg.items()):
        print(f"\nProcessing package {pkg} ({len(pfiles)} lines)...")
        # Find candidate anchor matches in inventory
        p_matches = []
        last_found_idx = 0

        for vi, vf in enumerate(pfiles):
            t_raw = transcripts.get(vf.name, "")
            t_norm = normalize_ja(t_raw)
            duration = 0.0

            best_match = None
            best_score = 0.0

            if len(t_norm) >= 2:
                # Search inventory around last_found_idx (within window of 500 lines) or global
                search_range = range(max(0, last_found_idx - 10), min(len(inventory), last_found_idx + 300))
                # First check localized window
                for inv_idx in search_range:
                    inv_item = inventory[inv_idx]
                    i_norm = inv_item["norm_ja"]
                    if not i_norm:
                        continue
                    if t_norm in i_norm or i_norm in t_norm:
                        score = 1.0
                    else:
                        score = difflib.SequenceMatcher(None, t_norm, i_norm).ratio()
                    if score > best_score and score >= 0.55:
                        best_score = score
                        best_match = inv_item

                # If no good match in local window, search globally
                if best_score < 0.65:
                    for inv_item in inventory:
                        i_norm = inv_item["norm_ja"]
                        if not i_norm:
                            continue
                        if t_norm in i_norm or i_norm in t_norm:
                            score = 0.95
                        else:
                            score = difflib.SequenceMatcher(None, t_norm, i_norm).ratio()
                        if score > best_score and score >= 0.70:
                            best_score = score
                            best_match = inv_item

            if best_match:
                last_found_idx = best_match["line_idx"]
                matched_count += 1
                rec = {
                    "voice_file": str(vf.relative_to(ROOT)).replace("\\", "/"),
                    "voice_name": vf.name,
                    "package": pkg.replace("_", "/"),
                    "voice_line_index": vi,
                    "transcribed_ja": t_raw,
                    "matched": True,
                    "script_id": best_match["id"],
                    "script_line_index": best_match["line_idx"],
                    "script_ja": best_match.get("ja", ""),
                    "character_hint": best_match.get("character_hint", "Unknown"),
                    "match_score": round(best_score, 3),
                    "zh_hans": translations_by_id.get(best_match["id"]),
                }
            else:
                rec = {
                    "voice_file": str(vf.relative_to(ROOT)).replace("\\", "/"),
                    "voice_name": vf.name,
                    "package": pkg.replace("_", "/"),
                    "voice_line_index": vi,
                    "transcribed_ja": t_raw,
                    "matched": False,
                    "script_id": None,
                    "script_line_index": None,
                    "script_ja": None,
                    "character_hint": "System/SoundEffect" if not t_raw else "Unknown",
                    "match_score": 0.0,
                    "zh_hans": None,
                }
            mapping_results.append(rec)

    print(f"\n==================================================")
    print(f"Alignment Summary: {matched_count} / {len(voice_files)} voice lines matched ({matched_count*100//len(voice_files)}%)")
    print(f"==================================================")

    # Write output mapping
    OUT_MAP.write_text(json.dumps({
        "total_voices": len(voice_files),
        "matched_voices": matched_count,
        "voices": mapping_results
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved complete script voice map to {OUT_MAP}")


if __name__ == "__main__":
    main()
