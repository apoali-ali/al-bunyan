import json
import sqlite3
from pathlib import Path

BASE = Path("results/quran_map")
DB = BASE / "verse_relations.sqlite3"
REPORT = BASE / "relation_evidence_report.json"

if not DB.is_file():
    raise SystemExit("STOP: قاعدة العلاقات غير موجودة")

con = sqlite3.connect(DB)
cur = con.cursor()

cur.executescript("""
CREATE TABLE IF NOT EXISTS relation_evidence (
    verse_a INTEGER NOT NULL,
    verse_b INTEGER NOT NULL,
    evidence_type TEXT NOT NULL,
    evidence_key TEXT NOT NULL,
    evidence_status TEXT NOT NULL,
    PRIMARY KEY (
        verse_a, verse_b, evidence_type, evidence_key
    )
);

CREATE TABLE IF NOT EXISTS relation_review_log (
    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
    verse_a INTEGER NOT NULL,
    verse_b INTEGER NOT NULL,
    relation_type TEXT NOT NULL,
    decision TEXT NOT NULL,
    reviewer TEXT,
    reason TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_evidence_pair
ON relation_evidence(verse_a, verse_b);

CREATE INDEX IF NOT EXISTS idx_evidence_type
ON relation_evidence(evidence_type);

CREATE INDEX IF NOT EXISTS idx_evidence_key
ON relation_evidence(evidence_key);
""")

# إعادة بناء أدلة الاشتراك اللفظي بصورة قابلة للتكرار.
cur.execute("""
DELETE FROM relation_evidence
WHERE evidence_type = 'LEXICAL_SHARED_TERM'
""")
con.commit()

cur.execute("""
INSERT INTO relation_evidence (
    verse_a,
    verse_b,
    evidence_type,
    evidence_key,
    evidence_status
)
SELECT
    a.verse_index,
    b.verse_index,
    'LEXICAL_SHARED_TERM',
    a.search_key,
    'COMPUTED_NOT_SEMANTICALLY_REVIEWED'
FROM verse_terms a
JOIN verse_terms b
  ON a.search_key = b.search_key
 AND a.verse_index < b.verse_index
JOIN verse_links l
  ON l.verse_a = a.verse_index
 AND l.verse_b = b.verse_index
""")
con.commit()

lexical_evidence = cur.execute("""
SELECT COUNT(*)
FROM relation_evidence
WHERE evidence_type = 'LEXICAL_SHARED_TERM'
""").fetchone()[0]

# توثيق التجاور بين الآيات المتتابعة في السورة نفسها.
cur.execute("""
DELETE FROM relation_evidence
WHERE evidence_type = 'CONSECUTIVE_VERSE_CONTEXT'
""")
con.commit()

cur.execute("""
INSERT INTO relation_evidence (
    verse_a,
    verse_b,
    evidence_type,
    evidence_key,
    evidence_status
)
SELECT
    a.verse_index,
    b.verse_index,
    'CONSECUTIVE_VERSE_CONTEXT',
    CAST(a.surah_number AS TEXT) || ':' ||
    CAST(a.ayah_number AS TEXT) || '>' ||
    CAST(b.ayah_number AS TEXT),
    'STRUCTURAL_ADJACENCY_NOT_THEMATIC_PROOF'
FROM verses a
JOIN verses b
  ON a.surah_number = b.surah_number
 AND b.ayah_number = a.ayah_number + 1
""")
con.commit()

context_evidence = cur.execute("""
SELECT COUNT(*)
FROM relation_evidence
WHERE evidence_type = 'CONSECUTIVE_VERSE_CONTEXT'
""").fetchone()[0]

candidate_links = cur.execute("""
SELECT COUNT(*) FROM verse_links
""").fetchone()[0]

verse_count = cur.execute("""
SELECT COUNT(*) FROM verses
""").fetchone()[0]

evidence_types = {
    row[0]: row[1]
    for row in cur.execute("""
        SELECT evidence_type, COUNT(*)
        FROM relation_evidence
        GROUP BY evidence_type
    """)
}

report = {
    "verses": verse_count,
    "candidate_verse_links": candidate_links,
    "lexical_evidence_records": lexical_evidence,
    "consecutive_context_records": context_evidence,
    "evidence_types": evidence_types,
    "database": str(DB),
    "review_log_table": "relation_review_log",
    "thematic_relations_automatically_approved": 0,
    "policy": (
        "Evidence is recorded separately from interpretation. "
        "Lexical overlap and adjacency do not establish thematic meaning. "
        "Human review is required for semantic and thematic decisions."
    )
}

REPORT.write_text(
    json.dumps(report, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

con.close()
print(json.dumps(report, ensure_ascii=False, indent=2))
