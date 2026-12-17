import json
import sqlite3
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "results/quran_map/verse_relations.sqlite3"
REPORT = ROOT / "results/quran_map/group_intersections_report.json"

MIN_SHARED_VERSES = 2

con = sqlite3.connect(DB)
con.execute("PRAGMA journal_mode=WAL")
con.execute("PRAGMA synchronous=NORMAL")
con.row_factory = sqlite3.Row

try:
    with con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS candidate_group_intersections (
            intersection_id TEXT PRIMARY KEY,
            lexical_group_id TEXT NOT NULL,
            sequence_group_id TEXT NOT NULL,
            shared_verse_count INTEGER NOT NULL,
            review_status TEXT NOT NULL DEFAULT 'NOT_REVIEWED',
            semantic_status TEXT NOT NULL DEFAULT 'NOT_ASSESSED',
            UNIQUE(lexical_group_id, sequence_group_id)
        );

        CREATE TABLE IF NOT EXISTS candidate_intersection_verses (
            intersection_id TEXT NOT NULL,
            verse_index INTEGER NOT NULL,
            PRIMARY KEY(intersection_id, verse_index),
            FOREIGN KEY(intersection_id)
                REFERENCES candidate_group_intersections(intersection_id)
        );

        CREATE INDEX IF NOT EXISTS idx_intersection_lexical
        ON candidate_group_intersections(lexical_group_id);

        CREATE INDEX IF NOT EXISTS idx_intersection_sequence
        ON candidate_group_intersections(sequence_group_id);

        CREATE INDEX IF NOT EXISTS idx_intersection_verse
        ON candidate_intersection_verses(verse_index);

        CREATE INDEX IF NOT EXISTS idx_group_member_group
        ON candidate_verse_group_members(group_id, verse_index);
        """)

        con.execute("DELETE FROM candidate_intersection_verses")
        con.execute("DELETE FROM candidate_group_intersections")

        # Only cross-type intersections:
        # one lexical group + one sequence group.
        con.execute("""
        INSERT INTO candidate_group_intersections (
            intersection_id,
            lexical_group_id,
            sequence_group_id,
            shared_verse_count
        )
        SELECT
            'INT:' || length(l.group_id) || ':' ||
                l.group_id || ':' || s.group_id,
            l.group_id,
            s.group_id,
            COUNT(DISTINCT lm.verse_index)
        FROM candidate_verse_groups l
        JOIN candidate_verse_group_members lm
          ON lm.group_id = l.group_id
        JOIN candidate_verse_group_members sm
          ON sm.verse_index = lm.verse_index
        JOIN candidate_verse_groups s
          ON s.group_id = sm.group_id
        WHERE l.group_type = 'LEXICAL_SHARED'
          AND s.group_type = 'SEQUENCE_SHARED'
        GROUP BY l.group_id, s.group_id
        HAVING COUNT(DISTINCT lm.verse_index) >= ?
        """, (MIN_SHARED_VERSES,))

        # Preserve every shared verse for each intersection.
        con.execute("""
        INSERT INTO candidate_intersection_verses
        (intersection_id, verse_index)
        SELECT i.intersection_id, lm.verse_index
        FROM candidate_group_intersections i
        JOIN candidate_verse_group_members lm
          ON lm.group_id = i.lexical_group_id
        JOIN candidate_verse_group_members sm
          ON sm.group_id = i.sequence_group_id
         AND sm.verse_index = lm.verse_index
        """)

    report = {
        "minimum_shared_verses": MIN_SHARED_VERSES,
        "lexical_sequence_intersections": con.execute(
            "SELECT COUNT(*) FROM candidate_group_intersections"
        ).fetchone()[0],
        "intersection_verse_memberships": con.execute(
            "SELECT COUNT(*) FROM candidate_intersection_verses"
        ).fetchone()[0],
        "distinct_verses_in_intersections": con.execute("""
            SELECT COUNT(DISTINCT verse_index)
            FROM candidate_intersection_verses
        """).fetchone()[0],
        "intersections_with_3_or_more_verses": con.execute("""
            SELECT COUNT(*) FROM candidate_group_intersections
            WHERE shared_verse_count >= 3
        """).fetchone()[0],
        "maximum_intersection_size": con.execute("""
            SELECT COALESCE(MAX(shared_verse_count), 0)
            FROM candidate_group_intersections
        """).fetchone()[0],
        "review_status": "NOT_REVIEWED",
        "semantic_status": "NOT_ASSESSED",
        "automatic_topic_creation": 0,
        "automatic_thematic_approval": 0,
        "policy": (
            "Intersections represent shared verse membership between "
            "lexical and sequence candidate groups. They are multi-evidence "
            "discovery signals, not semantic or thematic conclusions. "
            "All shared verse memberships are retained for human inspection."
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
