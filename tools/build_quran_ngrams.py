import json
from pathlib import Path
from collections import defaultdict, Counter

BASE = Path("results/quran_map")
SOURCE = BASE / "token_occurrences.jsonl"

if not SOURCE.is_file():
    raise SystemExit("STOP: ملف الظهورات اللفظية غير موجود")

# المفتاح: عدد الكلمات + تسلسل مفاتيح البحث
index = defaultdict(lambda: {
    "count": 0,
    "forms": Counter(),
    "locations": []
})

total = Counter()
current_verse = None
tokens = []

def process_verse(verse_id, items):
    if verse_id is None:
        return

    items.sort(key=lambda x: x["token_position"])

    for n in (2, 3, 4):
        for i in range(len(items) - n + 1):
            group = items[i:i+n]

            positions = [x["token_position"] for x in group]
            if positions != list(range(positions[0], positions[0] + n)):
                continue

            keys = tuple(x["search_key"] for x in group)
            surfaces = [x["surface_form"] for x in group]
            phrase = " ".join(surfaces)

            item = index[(n, keys)]
            item["count"] += 1
            item["forms"][phrase] += 1

            if len(item["locations"]) < 25:
                item["locations"].append({
                    "verse_index": verse_id,
                    "surah_number": group[0]["surah_number"],
                    "ayah_number": group[0]["ayah_number"],
                    "start_token": positions[0],
                    "end_token": positions[-1]
                })

            total[n] += 1

with SOURCE.open(encoding="utf-8") as f:
    for line in f:
        if not line.strip():
            continue

        row = json.loads(line)
        verse_id = row["verse_index"]

        if current_verse is not None and verse_id != current_verse:
            process_verse(current_verse, tokens)
            tokens = []

        current_verse = verse_id
        tokens.append(row)

process_verse(current_verse, tokens)

output = BASE / "phrase_sequence_index.jsonl"

with output.open("w", encoding="utf-8") as f:
    for (n, keys), item in sorted(index.items()):
        f.write(json.dumps({
            "token_count": n,
            "search_key_sequence": list(keys),
            "occurrence_count": item["count"],
            "surface_forms": [
                {"form": form, "count": count}
                for form, count in item["forms"].most_common(10)
            ],
            "sample_locations": item["locations"],
            "location_sample_limit": 25,
            "classification": "LEXICAL_SEQUENCE_ONLY",
            "semantic_status": "NOT_ASSESSED",
            "review_status": "NOT_REVIEWED"
        }, ensure_ascii=False) + "\n")

report = {
    "unique_sequences": len(index),
    "sequence_occurrences": {
        str(n): total[n] for n in (2, 3, 4)
    },
    "source": str(SOURCE),
    "output": str(output),
    "method": "Consecutive token sequences within each verse; no cross-verse sequences",
    "policy": "No semantic, grammatical or thematic conclusions inferred"
}

(BASE / "phrase_sequence_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print(json.dumps(report, ensure_ascii=False, indent=2))
