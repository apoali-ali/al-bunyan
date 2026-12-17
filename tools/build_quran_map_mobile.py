import json
import sqlite3
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "results/quran_map/verse_relations.sqlite3"
OUT = ROOT / "www/data/quran-map-index.json"

if not DB.exists():
    raise SystemExit("ERROR: SQLite database not found")

con = sqlite3.connect(f"file:{DB.resolve()}?mode=ro", uri=True)
con.row_factory = sqlite3.Row

def columns(table):
    return {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}

required = {
    "term_statistics": {"search_key", "total_occurrences", "verse_frequency",
                        "distribution_ratio", "frequency_class"},
    "term_postings": {"search_key", "verse_index", "occurrence_count"},
    "verse_links": {"verse_a", "verse_b", "shared_term_count",
                    "shared_terms", "relation_type", "review_status"},
    "verse_topic_coverage": {"verse_index", "coverage_status"},
}
for table, expected in required.items():
    actual = columns(table)
    if not expected.issubset(actual):
        raise SystemExit(f"ERROR: Unexpected schema in {table}: {actual}")

verse_count = con.execute("SELECT COUNT(*) FROM verses").fetchone()[0]
if verse_count != 6236:
    raise SystemExit(f"ERROR: Expected 6236 verses, found {verse_count}")

print("Building lexical postings...")
postings = defaultdict(list)
for r in con.execute("""
    SELECT search_key, verse_index, occurrence_count
    FROM term_postings
    ORDER BY search_key, verse_index
"""):
    postings[r["search_key"]].append([r["verse_index"], r["occurrence_count"]])

terms = []
for r in con.execute("""
    SELECT search_key, total_occurrences, verse_frequency,
           distribution_ratio, frequency_class
    FROM term_statistics
    ORDER BY search_key
"""):
    key = r["search_key"]
    terms.append({
        "k": key,
        "o": r["total_occurrences"],
        "v": r["verse_frequency"],
        "d": r["distribution_ratio"],
        "f": r["frequency_class"],
        "p": postings.get(key, [])
    })

del postings

print("Building bounded relation index...")
relations = defaultdict(list)

query = """
WITH edge_rows AS (
    SELECT verse_a AS src, verse_b AS dst, shared_term_count,
           shared_terms, relation_type, review_status
    FROM verse_links
    UNION ALL
    SELECT verse_b AS src, verse_a AS dst, shared_term_count,
           shared_terms, relation_type, review_status
    FROM verse_links
),
ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY src
               ORDER BY shared_term_count DESC, dst ASC
           ) AS rn
    FROM edge_rows
)
SELECT src, dst, shared_term_count, shared_terms,
       relation_type, review_status
FROM ranked
WHERE rn <= 8
ORDER BY src, rn
"""
for r in con.execute(query):
    try:
        shared = json.loads(r["shared_terms"] or "[]")
    except (TypeError, json.JSONDecodeError):
        shared = []

    relations[str(r["src"])].append({
        "i": r["dst"],
        "n": r["shared_term_count"],
        "w": shared,
        "t": r["relation_type"],
        "r": r["review_status"]
    })

print("Reading coverage...")
coverage = defaultdict(int)
for r in con.execute("""
    SELECT coverage_status, COUNT(*) AS n
    FROM verse_topic_coverage
    GROUP BY coverage_status
"""):
    coverage[r["coverage_status"]] = r["n"]

payload = {
    "schema_version": 1,
    "source_verse_count": verse_count,
    "term_count": len(terms),
    "relation_limit_per_verse": 8,
    "coverage": dict(coverage),
    "terms": terms,
    "relations": dict(relations)
}

tmp = OUT.with_suffix(".json.tmp")
with tmp.open("w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
tmp.replace(OUT)

con.close()

print("EXPORT_OK")
print("Terms:", len(terms))
print("Verses:", verse_count)
print("Verses with relation suggestions:", len(relations))
print("Relation suggestions:", sum(map(len, relations.values())))
print("Coverage:", dict(coverage))
print("Output:", OUT)
print("Size_MB:", round(OUT.stat().st_size / 1024 / 1024, 2))
