import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "results/quran_map/verse_relations.sqlite3"
REPORT = ROOT / "results/quran_map/topic_foundation_report.json"

if not DB.exists():
    raise SystemExit("Quran relations database is missing.")

PATHS = [
    ("HUMAN", "الإنسان"),
    ("EDUCATION", "التربية والتأهيل"),
    ("FAMILY", "الأسرة"),
    ("SOCIETY", "المجتمع والتكافل"),
    ("ETHICS", "الأخلاق والسلوك"),
    ("ECONOMY", "الاقتصاد والتمويل"),
    ("PRODUCTION", "الإنتاج والعمران"),
    ("GOVERNANCE", "الحكم والإدارة"),
    ("JUSTICE", "القضاء والحقوق"),
    ("CIVIL_PROTECTION", "السلامة والحماية المدنية"),
    ("ENVIRONMENT", "البيئة والموارد"),
    ("KNOWLEDGE", "المعرفة والتقنية"),
]

con = sqlite3.connect(DB)
con.execute("PRAGMA journal_mode=WAL")
con.execute("PRAGMA synchronous=NORMAL")

try:
    with con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS topic_registry (
            topic_id TEXT PRIMARY KEY,
            parent_topic_id TEXT,
            topic_name TEXT NOT NULL,
            topic_definition TEXT,
            scope_inclusions TEXT,
            scope_exclusions TEXT,
            origin_type TEXT NOT NULL DEFAULT 'HUMAN_PROPOSED',
            review_status TEXT NOT NULL DEFAULT 'CANDIDATE',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(parent_topic_id) REFERENCES topic_registry(topic_id)
        );

        CREATE TABLE IF NOT EXISTS topic_aliases (
            alias_id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic_id TEXT NOT NULL,
            alias TEXT NOT NULL,
            alias_type TEXT DEFAULT 'ALTERNATIVE_NAME',
            FOREIGN KEY(topic_id) REFERENCES topic_registry(topic_id)
        );

        CREATE TABLE IF NOT EXISTS verse_topic_links (
            link_id INTEGER PRIMARY KEY AUTOINCREMENT,
            verse_index INTEGER NOT NULL,
            topic_id TEXT NOT NULL,
            relation_kind TEXT NOT NULL,
            evidence_description TEXT,
            connection_reason TEXT,
            source_reference TEXT,
            alternative_readings TEXT,
            objections TEXT,
            limitations TEXT,
            confidence_note TEXT,
            review_status TEXT NOT NULL DEFAULT 'CANDIDATE',
            reviewer TEXT,
            reviewed_at TEXT,
            FOREIGN KEY(topic_id) REFERENCES topic_registry(topic_id),
            UNIQUE(verse_index, topic_id, relation_kind)
        );

        CREATE TABLE IF NOT EXISTS topic_relations (
            relation_id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic_a TEXT NOT NULL,
            topic_b TEXT NOT NULL,
            relation_type TEXT NOT NULL,
            relation_reason TEXT,
            evidence_reference TEXT,
            review_status TEXT NOT NULL DEFAULT 'CANDIDATE',
            reviewer TEXT,
            FOREIGN KEY(topic_a) REFERENCES topic_registry(topic_id),
            FOREIGN KEY(topic_b) REFERENCES topic_registry(topic_id)
        );

        CREATE TABLE IF NOT EXISTS topic_review_log (
            review_id INTEGER PRIMARY KEY AUTOINCREMENT,
            object_type TEXT NOT NULL,
            object_id TEXT NOT NULL,
            decision TEXT NOT NULL,
            reviewer TEXT,
            reason TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS verse_topic_coverage (
            verse_index INTEGER PRIMARY KEY,
            coverage_status TEXT NOT NULL DEFAULT 'UNCLASSIFIED',
            review_priority TEXT NOT NULL DEFAULT 'PENDING',
            review_notes TEXT,
            last_reviewed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS application_paths (
            path_id TEXT PRIMARY KEY,
            path_name TEXT NOT NULL,
            path_status TEXT NOT NULL DEFAULT 'OPEN_APPLICATION_DOMAIN'
        );

        CREATE TABLE IF NOT EXISTS application_content (
            content_id TEXT PRIMARY KEY,
            path_id TEXT,
            content_type TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT,
            status TEXT NOT NULL DEFAULT 'DRAFT',
            FOREIGN KEY(path_id) REFERENCES application_paths(path_id)
        );

        CREATE TABLE IF NOT EXISTS application_quran_links (
            link_id INTEGER PRIMARY KEY AUTOINCREMENT,
            content_id TEXT NOT NULL,
            verse_index INTEGER NOT NULL,
            relation_kind TEXT NOT NULL,
            connection_reason TEXT,
            evidence_reference TEXT,
            limitations TEXT,
            review_status TEXT NOT NULL DEFAULT 'CANDIDATE',
            reviewer TEXT,
            FOREIGN KEY(content_id) REFERENCES application_content(content_id),
            UNIQUE(content_id, verse_index, relation_kind)
        );

        CREATE INDEX IF NOT EXISTS idx_verse_topic_verse
        ON verse_topic_links(verse_index);

        CREATE INDEX IF NOT EXISTS idx_verse_topic_topic
        ON verse_topic_links(topic_id);

        CREATE INDEX IF NOT EXISTS idx_topic_review_status
        ON topic_registry(review_status);

        CREATE INDEX IF NOT EXISTS idx_topic_relation_a
        ON topic_relations(topic_a);

        CREATE INDEX IF NOT EXISTS idx_application_quran_verse
        ON application_quran_links(verse_index);
        """)

        verses = con.execute("""
            SELECT verse_index FROM verses ORDER BY verse_index
        """).fetchall()

        if len(verses) != 6236:
            raise RuntimeError(
                f"Expected 6236 Quran verses, found {len(verses)}"
            )

        con.executemany("""
            INSERT OR IGNORE INTO verse_topic_coverage
            (verse_index, coverage_status, review_priority)
            VALUES (?, 'UNCLASSIFIED', 'PENDING')
        """, verses)

        con.executemany("""
            INSERT OR IGNORE INTO application_paths
            (path_id, path_name)
            VALUES (?, ?)
        """, PATHS)

    report = {
        "verses_in_database": len(verses),
        "coverage_records": con.execute(
            "SELECT COUNT(*) FROM verse_topic_coverage"
        ).fetchone()[0],
        "unclassified_verses": con.execute("""
            SELECT COUNT(*) FROM verse_topic_coverage
            WHERE coverage_status = 'UNCLASSIFIED'
        """).fetchone()[0],
        "topic_registry_records": con.execute(
            "SELECT COUNT(*) FROM topic_registry"
        ).fetchone()[0],
        "verse_topic_links": con.execute(
            "SELECT COUNT(*) FROM verse_topic_links"
        ).fetchone()[0],
        "topic_relations": con.execute(
            "SELECT COUNT(*) FROM topic_relations"
        ).fetchone()[0],
        "application_paths": con.execute(
            "SELECT COUNT(*) FROM application_paths"
        ).fetchone()[0],
        "application_content_records": con.execute(
            "SELECT COUNT(*) FROM application_content"
        ).fetchone()[0],
        "application_quran_links": con.execute(
            "SELECT COUNT(*) FROM application_quran_links"
        ).fetchone()[0],
        "review_status_policy": [
            "CANDIDATE",
            "EXPLORATORY",
            "SUPPORTED",
            "REJECTED",
            "INCONCLUSIVE",
            "INDEPENDENTLY_VALIDATED"
        ],
        "relation_kinds_policy": [
            "EXPLICIT_TEXTUAL",
            "CONTEXTUAL",
            "TOPICAL",
            "LEXICAL",
            "STRUCTURAL",
            "INFERENTIAL",
            "UNRESOLVED"
        ],
        "automatic_thematic_approvals": 0,
        "policy": (
            "Open-ended topic system. All Quran verses are retained in "
            "coverage tracking. No verse-topic relation or topic is "
            "automatically inferred or approved. Application paths are "
            "not an exhaustive taxonomy of Quranic topics."
        )
    }

    REPORT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("\nREPORT:", REPORT)
    print("DATABASE:", DB)

finally:
    con.close()
