import json
from pathlib import Path

BASE = Path("results/quran_map")

stats_file = BASE / "term_statistics.jsonl"
lexicon_file = BASE / "lexeme_index.jsonl"

for p in (stats_file, lexicon_file):
    if not p.is_file():
        raise SystemExit(f"STOP: الملف غير موجود: {p}")

stats = {}
with stats_file.open(encoding="utf-8") as f:
    for line in f:
        if line.strip():
            row = json.loads(line)
            stats[row["search_key"]] = row

queue_file = BASE / "topic_discovery_queue.jsonl"
count = 0

with lexicon_file.open(encoding="utf-8") as source, \
     queue_file.open("w", encoding="utf-8") as output:

    for line in source:
        if not line.strip():
            continue

        lexeme = json.loads(line)
        key = lexeme["search_key"]
        stat = stats.get(key)

        if stat is None:
            raise SystemExit(f"STOP: إحصاء مفقود للمفتاح {key}")

        candidate = {
            "candidate_id": f"LEX-{count+1:05d}",
            "search_key": key,
            "occurrence_count": lexeme["occurrence_count"],
            "verse_frequency": stat["verse_frequency"],
            "distribution_ratio": stat["distribution_ratio"],
            "idf": stat["idf"],
            "frequency_class": stat["frequency_class"],
            "surface_forms": lexeme["surface_forms"][:15],
            "sample_locations": lexeme["locations"][:20],
            "candidate_topics": [],
            "possible_topic_relations": [],
            "linguistic_analysis": "NOT_REVIEWED",
            "contextual_analysis": "NOT_REVIEWED",
            "topic_decision": "UNCLASSIFIED",
            "reviewer": None,
            "review_notes": None
        }

        output.write(json.dumps(candidate, ensure_ascii=False) + "\n")
        count += 1

paths = [
    "الإنسان",
    "التربية والتأهيل",
    "الأسرة",
    "المجتمع والتكافل",
    "الأخلاق والسلوك",
    "الاقتصاد والتمويل",
    "الإنتاج والعمران",
    "الحكم والإدارة",
    "القضاء والحقوق",
    "السلامة والحماية المدنية",
    "البيئة والموارد",
    "المعرفة والتقنية"
]

registry_file = BASE / "topic_registry.jsonl"

if not registry_file.exists():
    with registry_file.open("w", encoding="utf-8") as f:
        for i, name in enumerate(paths, 1):
            f.write(json.dumps({
                "topic_id": f"BUNYAN-PATH-{i:02d}",
                "name": name,
                "record_type": "APPLICATION_PATH",
                "scope": "INITIAL_AND_EXPANDABLE",
                "quranic_topic_status": "NOT_ESTABLISHED",
                "parent_topic_id": None,
                "child_topics": [],
                "verse_links": [],
                "review_status": "NOT_REVIEWED"
            }, ensure_ascii=False) + "\n")

report = {
    "lexical_candidates": count,
    "statistics_records": len(stats),
    "application_paths": len(paths),
    "queue": str(queue_file),
    "topic_registry": str(registry_file),
    "coverage": "ALL_LEXICAL_SEARCH_KEYS",
    "policy": (
        "The 12 application paths are not an exhaustive Quranic taxonomy. "
        "Topics remain open, expandable, multi-label and subject to review."
    )
}

(BASE / "topic_discovery_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print(json.dumps(report, ensure_ascii=False, indent=2))
