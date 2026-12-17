import json
import sqlite3
import hashlib
from pathlib import Path
from collections import defaultdict

BASE = Path("results/quran_map")
REGISTRY = BASE / "verse_registry.jsonl"
TOKENS = BASE / "token_occurrences.jsonl"
DB = BASE / "verse_relations.sqlite3"

if not REGISTRY.is_file() or not TOKENS.is_file():
    raise SystemExit("STOP: ملفات المصدر المطلوبة غير موجودة")

report = json.loads(
    (BASE / "coverage_report.json").read_text(encoding="utf-8")
)

con = sqlite3.connect(DB)
cur = con.cursor()

cur.executescript("""
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS verses (
    verse_index INTEGER PRIMARY KEY,
    surah_number INTEGER,
    ayah_number INTEGER,
    text TEXT
);

CREATE TABLE IF NOT EXISTS verse_terms (
    verse_index INTEGER NOT NULL,
    search_key TEXT NOT NULL,
    occurrence_count INTEGER NOT NULL,
    PRIMARY KEY (verse_index, search_key)
);

CREATE TABLE IF NOT EXISTS term_postings (
    search_key TEXT NOT NULL,
    verse_index INTEGER NOT NULL,
    occurrence_count INTEGER NOT NULL,
    PRIMARY KEY (search_key, verse_index)
);

CREATE TABLE IF NOT EXISTS verse_links (
    verse_a INTEGER NOT NULL,
    verse_b INTEGER NOT NULL,
    shared_term_count INTEGER NOT NULL,
    shared_terms TEXT NOT NULL,
    relation_type TEXT NOT NULL,
    review_status TEXT NOT NULL,
    PRIMARY KEY (verse_a, verse_b)
);

CREATE INDEX IF NOT EXISTS idx_terms_key
ON verse_terms(search_key);

CREATE INDEX IF NOT EXISTS idx_postings_verse
ON term_postings(verse_index);
""")

cur.execute("DELETE FROM verse_links")
cur.execute("DELETE FROM term_postings")
cur.execute("DELETE FROM verse_terms")
cur.execute("DELETE FROM verses")
con.commit()

verse_count = 0

with REGISTRY.open(encoding="utf-8") as f:
    for line in f:
        if not line.strip():
            continue
        v = json.loads(line)
        cur.execute(
            "INSERT INTO verses VALUES (?, ?, ?, ?)",
            (
                v["verse_index"],
                v.get("surah_number"),
                v.get("ayah_number"),
                v.get("text")
            )
        )
        verse_count += 1

con.commit()

counts = defaultdict(int)

with TOKENS.open(encoding="utf-8") as f:
    for line in f:
        if not line.strip():
            continue
        t = json.loads(line)
        counts[(t["verse_index"], t["search_key"])] += 1

cur.executemany(
    "INSERT INTO verse_terms VALUES (?, ?, ?)",
    [
        (verse, key, count)
        for (verse, key), count in counts.items()
    ]
)

cur.execute("""
INSERT INTO term_postings
SELECT search_key, verse_index, occurrence_count
FROM verse_terms
""")
con.commit()

# إنشاء علاقات مرشحة بين آيتين عند اشتراكهما
# في مفتاحي بحث مختلفين على الأقل.
cur.execute("""
INSERT INTO verse_links
SELECT
    a.verse_index,
    b.verse_index,
    COUNT(DISTINCT a.search_key),
    '',
    'LEXICAL_OVERLAP_CANDIDATE',
    'NOT_REVIEWED'
FROM verse_terms a
JOIN verse_terms b
  ON a.search_key = b.search_key
 AND a.verse_index < b.verse_index
GROUP BY a.verse_index, b.verse_index
HAVING COUNT(DISTINCT a.search_key) >= 2
""")
con.commit()

# إضافة المفاتيح المشتركة لكل علاقة.
links = cur.execute("""
SELECT verse_a, verse_b
FROM verse_links
ORDER BY verse_a, verse_b
""").fetchall()

for verse_a, verse_b in links:
    shared = [
        row[0] for row in cur.execute("""
            SELECT a.search_key
            FROM verse_terms a
            JOIN verse_terms b
              ON a.search_key = b.search_key
            WHERE a.verse_index = ?
              AND b.verse_index = ?
            ORDER BY a.search_key
        """, (verse_a, verse_b))
    ]

    cur.execute("""
        UPDATE verse_links
        SET shared_terms = ?
        WHERE verse_a = ? AND verse_b = ?
    """, (json.dumps(shared, ensure_ascii=False), verse_a, verse_b))

con.commit()

unique_terms = cur.execute(
    "SELECT COUNT(DISTINCT search_key) FROM verse_terms"
).fetchone()[0]

verse_term_rows = cur.execute(
    "SELECT COUNT(*) FROM verse_terms"
).fetchone()[0]

link_count = cur.execute(
    "SELECT COUNT(*) FROM verse_links"
).fetchone()[0]

report_out = {
    "source_sha256": report["source_sha256"],
    "verses_indexed": verse_count,
    "unique_verse_term_pairs": verse_term_rows,
    "unique_search_keys": unique_terms,
    "candidate_verse_links": link_count,
    "minimum_shared_distinct_terms": 2,
    "database": str(DB),
    "relation_type": "LEXICAL_OVERLAP_CANDIDATE",
    "review_status": "NOT_REVIEWED",
    "policy": (
        "Lexical overlap is not semantic or thematic proof. "
        "No automatic thematic approval."
    )
}

(BASE / "verse_relation_report.json").write_text(
    json.dumps(report_out, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

con.close()

print(json.dumps(report_out, ensure_ascii=False, indent=2))
