"""Fast sub-second script-to-voice alignment using character 3-gram inverted index.

Matches dialogue voices to scenario script lines, generates local/assets/script_voice_map.json,
and injects 'voice' fields into data/translation.jsonl.
"""

import json
import re
import difflib
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VOICE_DIR = ROOT / "local/assets/audio/voices"
INVENTORY_FILE = ROOT / "local/script/translation-inventory.jsonl"
TRANSLATION_FILE = ROOT / "data/translation.jsonl"
OUT_MAP = ROOT / "local/assets/script_voice_map.json"
CACHE_FILE = ROOT / "local/assets/audio/voice_transcripts_cache.json"

def normalize_ja(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"[\s\n\r\t、。！？・…「」『』（）()!?,.〜ー～Ё##【】]", "", text)
    tr = str.maketrans("０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ",
                       "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")
    return text.translate(tr).lower()

def build_index(inventory: list[dict]):
    """Builds a 3-gram inverted index over inventory normalized Japanese texts."""
    inv_index = defaultdict(set)
    for idx, item in enumerate(inventory):
        norm = item["norm_ja"]
        if len(norm) < 3:
            if norm:
                inv_index[norm].add(idx)
        else:
            for i in range(len(norm) - 2):
                inv_index[norm[i:i+3]].add(idx)
    return inv_index

def find_best_candidate(t_norm: str, inv_index: dict, inventory: list[dict], search_window: range = None) -> tuple[int, float]:
    if not t_norm or len(t_norm) < 2:
        return None, 0.0

    # Collect candidate indices from 3-grams
    candidates = set()
    if len(t_norm) < 3:
        candidates.update(inv_index.get(t_norm, set()))
    else:
        for i in range(len(t_norm) - 2):
            candidates.update(inv_index.get(t_norm[i:i+3], set()))

    if search_window is not None:
        window_set = set(search_window)
        candidates = candidates.intersection(window_set)
        if not candidates and len(t_norm) >= 2:
            candidates = window_set

    best_idx = None
    best_score = 0.0

    for c_idx in candidates:
        i_norm = inventory[c_idx]["norm_ja"]
        if not i_norm:
            continue
        if t_norm in i_norm or i_norm in t_norm:
            score = 0.98
        else:
            score = difflib.SequenceMatcher(None, t_norm, i_norm).ratio()
        if score > best_score:
            best_score = score
            best_idx = c_idx

    return best_idx, best_score

def main():
    if not CACHE_FILE.exists():
        print("Cache file does not exist!")
        return

    cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    voice_files = sorted(VOICE_DIR.glob("*.flac"))
    print(f"Total voice files: {len(voice_files)}, Transcripts cached: {len(cache)}")

    # Load inventory
    inventory = []
    with open(INVENTORY_FILE, encoding="utf-8") as f:
        for idx, line in enumerate(f):
            item = json.loads(line)
            item["line_idx"] = idx
            item["norm_ja"] = normalize_ja(item.get("ja", ""))
            inventory.append(item)
    print(f"Loaded {len(inventory)} script inventory lines. Building 3-gram index...")
    inv_index = build_index(inventory)
    print("3-gram inverted index built successfully.")

    # Load translations
    translations = []
    with open(TRANSLATION_FILE, encoding="utf-8") as f:
        for line in f:
            translations.append(json.loads(line))

    # Group voice files by package
    by_pkg = {}
    for vf in voice_files:
        pkg = vf.stem.split("_line")[0]
        by_pkg.setdefault(pkg, []).append(vf)

    mapping_results = []
    matched_count = 0
    voice_to_script_id = {}

    for pkg, pfiles in sorted(by_pkg.items()):
        # Step 1: Find high-confidence anchors in this package
        anchors = {} # voice_index -> (inv_idx, score)

        for vi, vf in enumerate(pfiles):
            t_raw = cache.get(vf.name, "")
            t_norm = normalize_ja(t_raw)
            if len(t_norm) < 4:
                continue

            best_idx, best_s = find_best_candidate(t_norm, inv_index, inventory)
            if best_idx is not None and best_s >= 0.65:
                anchors[vi] = (best_idx, best_s)

        # Step 2: Monotonic alignment with local search window
        last_found_idx = min((idx for idx, _ in anchors.values()), default=0)

        for vi, vf in enumerate(pfiles):
            t_raw = cache.get(vf.name, "")
            t_norm = normalize_ja(t_raw)

            best_match = None
            best_score = 0.0

            if vi in anchors:
                best_match = inventory[anchors[vi][0]]
                best_score = anchors[vi][1]
                last_found_idx = best_match["line_idx"]
            elif len(t_norm) >= 2:
                # Search within localized window [last_found_idx - 5, last_found_idx + 40]
                window = range(max(0, last_found_idx - 5), min(len(inventory), last_found_idx + 40))
                best_idx, best_score = find_best_candidate(t_norm, inv_index, inventory, search_window=window)
                if best_idx is not None and best_score >= 0.45:
                    best_match = inventory[best_idx]
                    last_found_idx = best_match["line_idx"]

            v_rel = str(vf.relative_to(ROOT)).replace("\\", "/")
            if best_match and best_score >= 0.45:
                matched_count += 1
                voice_to_script_id[best_match["id"]] = v_rel
                rec = {
                    "voice_file": v_rel,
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
                    "zh_hans": translations[best_match["line_idx"]].get("zh_hans"),
                }
            else:
                rec = {
                    "voice_file": v_rel,
                    "voice_name": vf.name,
                    "package": pkg.replace("_", "/"),
                    "voice_line_index": vi,
                    "transcribed_ja": t_raw,
                    "matched": False,
                    "script_id": None,
                    "script_line_index": None,
                    "script_ja": None,
                    "character_hint": "System/SoundEffect" if not t_raw else "Pending",
                    "match_score": 0.0,
                    "zh_hans": None,
                }
            mapping_results.append(rec)

    print(f"\n==================================================")
    print(f"Alignment Summary: {matched_count} / {len(voice_files)} voice lines matched ({matched_count*100//len(voice_files)}%)")
    print(f"==================================================")

    # Save mapping file
    OUT_MAP.write_text(json.dumps({
        "total_voices": len(voice_files),
        "matched_voices": matched_count,
        "transcripts_cached": len(cache),
        "voices": mapping_results
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved complete script voice map to {OUT_MAP}")

    # Inject into data/translation.jsonl
    injected_count = 0
    with open(TRANSLATION_FILE, "w", encoding="utf-8") as f:
        for item in translations:
            v_path = voice_to_script_id.get(item["id"])
            if v_path:
                item["voice"] = v_path
                injected_count += 1
            else:
                item.pop("voice", None)
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    print(f"Successfully injected 'voice' references into {injected_count} lines of {TRANSLATION_FILE}!")

if __name__ == "__main__":
    main()
