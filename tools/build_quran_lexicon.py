import json
import hashlib
import unicodedata
from pathlib import Path
from collections import Counter, defaultdict

BASE = Path("results/quran_map")
SOURCE = Path("data/source/quran_full.json")
REGISTRY = BASE / "verse_registry.jsonl"

report = json.loads(
    (BASE / "coverage_report.json").read_text(encoding="utf-8")
)

digest = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
if digest != report["source_sha256"]:
    raise SystemExit("STOP: بصمة المصدر لا تطابق تقرير الجرد")

def is_arabic(c):
    n = ord(c)
    return (
        0x0600 <= n <= 0x06FF
        or 0x0750 <= n <= 0x077F
        or 0x08A0 <= n <= 0x08FF
    )

def tokenize(text):
    tokens = []
    current = []
    start = None

    for i, c in enumerate(text):
        category = unicodedata.category(c)

        if is_arabic(c) and category.startswith("L"):
            if not current:
                start = i
            current.append(c)

        elif is_arabic(c) and category.startswith("M") and current:
            current.append(c)

        else:
            if current:
                tokens.append({
                    "surface": "".join(current),
                    "char_start": start,
                    "char_end": i
                })
                current = []
                start = None

    if current:
        tokens.append({
            "surface": "".join(current),
            "char_start": start,
            "char_end": len(text)
        })

    return tokens

def search_key(word):
    word = unicodedata.normalize("NFC", word)
    result = []

    for c in word:
        if c == "ـ":
            continue

        if unicodedata.category(c).startswith("M"):
            continue

        if c in "أإآٱ":
            c = "ا"

        result.append(c)

    return "".join(result)

occurrence_path = BASE / "token_occurrences.jsonl"
lexicon_path = BASE / "lexeme_index.jsonl"
verse_stats_path = BASE / "verse_lexical_stats.jsonl"

lexemes = defaultdict(lambda: {
    "occurrence_count": 0,
    "surface_forms": Counter(),
    "locations": []
})

total_tokens = 0
verses_processed = 0
verses_without_tokens = 0

with REGISTRY.open(encoding="utf-8") as source, \
     occurrence_path.open("w", encoding="utf-8") as occurrences, \
     verse_stats_path.open("w", encoding="utf-8") as verse_stats:

    for line in source:
        if not line.strip():
            continue

        verse = json.loads(line)
        text = verse.get("text")

        if not isinstance(text, str):
            raise SystemExit(
                f"STOP: نص مفقود في الآية ذات الفهرس {verse.get('verse_index')}"
            )

        index = verse["verse_index"]
        tokens = tokenize(text)
        verses_processed += 1

        if not tokens:
            verses_without_tokens += 1

        verse_stats.write(json.dumps({
            "verse_index": index,
            "surah_number": verse.get("surah_number"),
            "ayah_number": verse.get("ayah_number"),
            "token_count": len(tokens)
        }, ensure_ascii=False) + "\n")

        for position, token in enumerate(tokens, 1):
            surface = token["surface"]
            key = search_key(surface)

            if not key:
                continue

            total_tokens += 1

            location = {
                "verse_index": index,
                "surah_number": verse.get("surah_number"),
                "ayah_number": verse.get("ayah_number"),
                "token_position": position,
                "char_start": token["char_start"],
                "char_end": token["char_end"]
            }

            row = {
                "search_key": key,
                "surface_form": surface,
                **location
            }

            occurrences.write(
                json.dumps(row, ensure_ascii=False) + "\n"
            )

            item = lexemes[key]
            item["occurrence_count"] += 1
            item["surface_forms"][surface] += 1
            item["locations"].append(location)

with lexicon_path.open("w", encoding="utf-8") as output:
    for key in sorted(lexemes):
        item = lexemes[key]

        row = {
            "search_key": key,
            "occurrence_count": item["occurrence_count"],
            "surface_forms": [
                {"form": form, "count": count}
                for form, count in item["surface_forms"].most_common()
            ],
            "locations": item["locations"],
            "classification": "NOT_CLASSIFIED",
            "root_analysis": "NOT_PERFORMED",
            "semantic_approval": "NOT_APPROVED"
        }

        output.write(json.dumps(row, ensure_ascii=False) + "\n")

result = {
    "source_sha256": digest,
    "verses_processed": verses_processed,
    "verses_without_tokens": verses_without_tokens,
    "total_token_occurrences": total_tokens,
    "unique_search_keys": len(lexemes),
    "files": {
        "token_occurrences": str(occurrence_path),
        "lexeme_index": str(lexicon_path),
        "verse_lexical_stats": str(verse_stats_path)
    },
    "policy": "Lexical indexing only; no roots, meanings or thematic approvals inferred"
}

(BASE / "lexicon_report.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print(json.dumps(result, ensure_ascii=False, indent=2))
