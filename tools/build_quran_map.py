import json, hashlib, re, sys
from pathlib import Path

src = Path("data/source/quran_full.json")
out = Path("results/quran_map")
out.mkdir(parents=True, exist_ok=True)

if not src.is_file():
    sys.exit("ERROR: ملف القرآن غير موجود")

raw = src.read_bytes()
digest = hashlib.sha256(raw).hexdigest()
root = json.loads(raw.decode("utf-8-sig"))

def key(k):
    return re.sub(r"[^a-z0-9]+", "_", str(k).lower()).strip("_")

def find_array(obj, path="$"):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if key(k) in ("verses", "ayas", "ayat", "quran_verses") and isinstance(v, list):
                return v, path + "." + k
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                found = find_array(v, path + "." + k)
                if found:
                    return found
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:5]):
            if isinstance(v, dict):
                found = find_array(v, path + f"[{i}]")
                if found:
                    return found
    return None

found = find_array(root)
if found:
    verses, source_path = found
elif isinstance(root, list):
    verses, source_path = root, "$"
else:
    sys.exit("ERROR: لم أستطع اكتشاف مصفوفة الآيات. المصدر لم يتغير.")

def get_field(record, names):
    if not isinstance(record, dict):
        return None
    fields = {key(k): v for k, v in record.items()}
    for name in names:
        if name in fields:
            return fields[name]
    return None

text_names = [
    "text", "aya_text", "verse_text", "uthmani",
    "uthmani_text", "content", "text_uthmani", "arabic"
]
surah_names = ["surah", "surah_number", "sura", "chapter", "chapter_number"]
ayah_names = ["ayah", "ayah_number", "aya", "verse", "verse_number", "number"]

registry = out / "verse_registry.jsonl"
queue = out / "classification_queue.jsonl"

text_found = 0
missing_text = []
surah_counts = {}

with registry.open("w", encoding="utf-8") as rf, \
     queue.open("w", encoding="utf-8") as qf:

    for i, record in enumerate(verses):
        text = get_field(record, text_names)
        if not isinstance(text, str):
            if isinstance(record, str):
                text = record
            elif isinstance(record, dict):
                candidates = [
                    v for v in record.values()
                    if isinstance(v, str) and re.search(r"[\u0600-\u06ff]", v)
                ]
                text = max(candidates, key=len) if candidates else None

        surah = get_field(record, surah_names)
        ayah = get_field(record, ayah_names)

        if text:
            text_found += 1
        else:
            missing_text.append(i)

        if surah is not None:
            surah_counts[str(surah)] = surah_counts.get(str(surah), 0) + 1

        row = {
            "verse_index": i,
            "source_pointer": f"{source_path}[{i}]",
            "surah_number": surah,
            "ayah_number": ayah,
            "text": text,
            "source_sha256": digest,
            "classification_status": "UNCLASSIFIED",
            "topic_links": [],
            "relationship_links": [],
            "review_status": "NOT_REVIEWED"
        }
        rf.write(json.dumps(row, ensure_ascii=False) + "\n")

        pending = {
            "verse_index": i,
            "status": "PENDING_HUMAN_CLASSIFICATION",
            "candidate_topics": [],
            "reviewer": None,
            "review_notes": None
        }
        qf.write(json.dumps(pending, ensure_ascii=False) + "\n")

report = {
    "source": str(src),
    "source_sha256": digest,
    "verse_array_path": source_path,
    "verse_count": len(verses),
    "records_with_text": text_found,
    "records_without_text": len(missing_text),
    "missing_text_indices": missing_text[:100],
    "surah_distribution": surah_counts,
    "inventory_status": "BUILT_CLASSIFICATION_PENDING",
    "policy": "No automatic thematic links or final approvals"
}

(out / "coverage_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print(json.dumps(report, ensure_ascii=False, indent=2))
