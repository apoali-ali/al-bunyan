import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "results/quran_map/verse_relations.sqlite3"
REPORT = ROOT / "results/quran_map/discovery_engine_report.json"

con = sqlite3.connect(DB)
con.execute("PRAGMA journal_mode=WAL")
con.execute("PRAGMA synchronous=NORMAL")
con.row_factory = sqlite3.Row

try:
    required = {
        r["name"] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    for name in ("verses", "term_postings", "term_statistics"):
        if name not in required:
            raise RuntimeError(f"Missing required table: {name}")

    with con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS discovery_candidates (
            candidate_id TEXT PRIMARY KEY,
            candidate_type TEXT NOT NULL,
            seed_key TEXT NOT NULL,
            occurrence_count INTEGER NOT NULL,
            verse_frequency INTEGER NOT NULL,
            distribution_ratio REAL,
            frequency_class TEXT,
            discovery_status TEXT NOT NULL DEFAULT 'EXPLORATORY',
            semantic_status TEXT NOT NULL DEFAULT 'NOT_ASSESSED',
            review_status TEXT NOT NULL DEFAULT 'NOT_REVIEWED',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS discovery_candidate_verses (
            candidate_id TEXT NOT NULL,
            verse_index INTEGER NOT NULL,
            occurrence_count INTEGER NOT NULL,
            verse_text TEXT,
            surah_number INTEGER,
            ayah_number INTEGER,
            PRIMARY KEY(candidate_id, verse_index)
        );

        CREATE TABLE IF NOT EXISTS discovery_candidate_context (
            candidate_id TEXT NOT NULL,
            verse_index INTEGER NOT NULL,
            context_verse_index INTEGER NOT NULL,
            context_position INTEGER NOT NULL,
            context_text TEXT,
            PRIMARY KEY(candidate_id, verse_index, context_verse_index)
        );

        CREATE INDEX IF NOT EXISTS idx_discovery_seed
        ON discovery_candidates(seed_key);

        CREATE INDEX IF NOT EXISTS idx_discovery_verse
        ON discovery_candidate_verses(verse_index);

        CREATE INDEX IF NOT EXISTS idx_discovery_status
        ON discovery_candidates(review_status);
        """)

        con.execute("DELETE FROM discovery_candidate_context")
        con.execute("DELETE FROM discovery_candidate_verses")
        con.execute("DELETE FROM discovery_candidates")

        stats = {
            r["search_key"]: r
            for r in con.execute("""
                SELECT search_key, total_occurrences, verse_frequency,
                       distribution_ratio, frequency_class
                FROM term_statistics
            """)
        }

        candidates = 0
        memberships = 0
        contexts = 0

        terms = con.execute("""
            SELECT search_key,
                   COUNT(*) AS verse_frequency,
                   SUM(occurrence_count) AS total_occurrences
            FROM term_postings
            GROUP BY search_key
            ORDER BY search_key
        """).fetchall()

        for term in terms:
            key = term["search_key"]
            candidate_id = "LEX:" + key
            s = stats.get(key)

            con.execute("""
                INSERT INTO discovery_candidates
                (candidate_id, candidate_type, seed_key,
                 occurrence_count, verse_frequency,
                 distribution_ratio, frequency_class)
                VALUES (?, 'LEXICAL_SEED', ?, ?, ?, ?, ?)
            """, (
                candidate_id,
                key,
                int(term["total_occurrences"]),
                int(term["verse_frequency"]),
                s["distribution_ratio"] if s else None,
                s["frequency_class"] if s else "UNCLASSIFIED"
            ))
            candidates += 1

            rows = con.execute("""
                SELECT p.verse_index, p.occurrence_count,
                       v.text, v.surah_number, v.ayah_number
                FROM term_postings p
                JOIN verses v ON v.verse_index = p.verse_index
                WHERE p.search_key = ?
                ORDER BY p.verse_index
            """, (key,)).fetchall()

            con.executemany("""
                INSERT INTO discovery_candidate_verses
                (candidate_id, verse_index, occurrence_count,
                 verse_text, surah_number, ayah_number)
                VALUES (?, ?, ?, ?, ?, ?)
            """, [
                (
                    candidate_id, r["verse_index"],
                    r["occurrence_count"], r["text"],
                    r["surah_number"], r["ayah_number"]
                )
                for r in rows
            ])
            memberships += len(rows)

            # Preserve context within the same surah only.
            for r in rows:
                vi = r["verse_index"]
                sn = r["surah_number"]

                ctx = con.execute("""
                    SELECT verse_index, text
                    FROM verses
                    WHERE surah_number = ?
                      AND verse_index BETWEEN ? AND ?
                      AND verse_index != ?
                    ORDER BY verse_index
                """, (sn, vi - 2, vi + 2, vi)).fetchall()

                con.executemany("""
                    INSERT INTO discovery_candidate_context
                    (candidate_id, verse_index, context_verse_index,
                     context_position, context_text)
                    VALUES (?, ?, ?, ?, ?)
                """, [
                    (
                        candidate_id, vi,
                        c["verse_index"],
                        c["verse_index"] - vi,
                        c["text"]
                    )
                    for c in ctx
                ])
                contexts += len(ctx)

    report = {
        "lexical_candidates": candidates,
        "candidate_verse_memberships": memberships,
        "context_records": contexts,
        "unclassified_quran_verses": con.execute("""
            SELECT COUNT(*) FROM verse_topic_coverage
            WHERE coverage_status = 'UNCLASSIFIED'
        """).fetchone()[0],
        "topic_records_created": 0,
        "verse_topic_links_created": 0,
        "automatic_thematic_approvals": 0,
        "candidate_type": "LEXICAL_SEED",
        "context_window": 2,
        "cross_surah_context": False,
        "policy": (
            "Lexical seeds are discovery entry points, not topics. "
            "All linked verse texts and same-surah contexts are retained. "
            "No semantic or thematic interpretation is inferred. "
            "Human review is required for topic creation and approval."
        )
    }

    REPORT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("\nREPORT:", REPORT)

finally:
    con.close()
