import json
import hashlib
from pathlib import Path
from collections import defaultdict

BASE = Path("results/quran_map")
REGISTRY = BASE / "verse_registry.jsonl"
OUTPUT = BASE / "verse_context_index.jsonl"

if not REGISTRY.is_file():
    raise SystemExit("STOP: سجل الآيات غير موجود")

coverage = json.loads(
    (BASE / "coverage_report.json").read_text(encoding="utf-8")
)

digest = hashlib.sha256(
    Path("data/source/quran_full.json").read_bytes()
).hexdigest()

if digest != coverage["source_sha256"]:
    raise SystemExit("STOP: بصمة المصدر تغيرت")

surahs = defaultdict(list)
total = 0

with REGISTRY.open(encoding="utf-8") as f:
    for line in f:
        if not line.strip():
            continue

        verse = json.loads(line)
        surah = verse.get("surah_number")
        ayah = verse.get("ayah_number")
        text = verse.get("text")

        if surah is None or ayah is None or not isinstance(text, str):
            raise SystemExit(
                f"STOP: بيانات ناقصة في السجل {verse.get('verse_index')}"
            )

        surahs[int(surah)].append({
            "verse_index": verse["verse_index"],
            "surah_number": int(surah),
            "ayah_number": int(ayah),
            "text": text
        })
        total += 1

# التحقق من عدم تكرار أرقام الآيات داخل السورة
for surah, verses in surahs.items():
    verses.sort(key=lambda x: x["ayah_number"])
    numbers = [v["ayah_number"] for v in verses]

    if len(numbers) != len(set(numbers)):
        raise SystemExit(f"STOP: أرقام آيات مكررة في السورة {surah}")

written = 0
boundary_starts = 0
boundary_ends = 0

with OUTPUT.open("w", encoding="utf-8") as out:
    for surah in sorted(surahs):
        verses = surahs[surah]

        for i, verse in enumerate(verses):
            previous = verses[max(0, i-2):i]
            following = verses[i+1:i+3]

            if i < 2:
                boundary_starts += 1

            if i >= len(verses) - 2:
                boundary_ends += 1

            record = {
                "verse_index": verse["verse_index"],
                "surah_number": surah,
                "ayah_number": verse["ayah_number"],
                "text": verse["text"],
                "context_before": [
                    {
                        "verse_index": x["verse_index"],
                        "ayah_number": x["ayah_number"],
                        "text": x["text"]
                    }
                    for x in previous
                ],
                "context_after": [
                    {
                        "verse_index": x["verse_index"],
                        "ayah_number": x["ayah_number"],
                        "text": x["text"]
                    }
                    for x in following
                ],
                "context_window": 2,
                "context_boundary": {
                    "surah_start": i == 0,
                    "surah_end": i == len(verses)-1
                },
                "context_review_status": "NOT_REVIEWED",
                "topic_status": "UNCLASSIFIED"
            }

            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            written += 1

report = {
    "source_sha256": digest,
    "verses_in_source": total,
    "context_records_created": written,
    "surahs_processed": len(surahs),
    "context_window_before": 2,
    "context_window_after": 2,
    "cross_surah_context": False,
    "records_at_surah_starts": boundary_starts,
    "records_at_surah_ends": boundary_ends,
    "output": str(OUTPUT),
    "policy": (
        "Context preservation only. No interpretation, "
        "thematic classification or automatic approval."
    )
}

(BASE / "context_index_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print(json.dumps(report, ensure_ascii=False, indent=2))
