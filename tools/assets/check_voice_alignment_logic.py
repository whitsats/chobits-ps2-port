import json

with open("local/script/translation-inventory.jsonl", encoding="utf-8") as f:
    for idx, line in enumerate(f):
        if 750 <= idx <= 762:
            data = json.loads(line)
            print(f"Line {idx}: ID={data.get('id')}, JA={repr(data.get('ja'))}")



