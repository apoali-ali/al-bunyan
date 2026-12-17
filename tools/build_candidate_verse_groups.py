import json
import sqlite3
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "results/quran_map/verse_relations.sqlite3"
REPORT = ROOT / "results/quran_map/candidate_groups_report.json"

MIN_VERSES = 2
MAX_VERSES = 50

def make_id(kind, key):
    raw = (kind + "|" + key).encode("utf-8")
    return kind[:3] + ":" + hashlib.sha256(raw).hexdigest()[:24]

con = sqlite3.connect(DB)
con.execute("PRAGMA journal_mode=WAL")
con.execute("PRAGMA synchronous=NORMAL")
con.row_factory = sqlite3.Row

try:
    tables = {
        r["name"] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    required = {
        "term_postings", "term_statistics",
        "sequence_postings", "sequence_groups", "verses"
    }
    missing = required - tables
    if missing:
        raise RuntimeError("Missing tables: " + ", ".join(sorted(missing)))

    with con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS candidate_verse_groups (
            group_id TEXT PRIMARY KEY,
            group_type TEXT NOT NULL,
            seed_key TEXT NOT NULL,
            verse_count INTEGER NOT NULL,
            occurrence_count INTEGER NOT NULL,
            distribution_ratio REAL,
            discovery_reason TEXT NOT NULL,
            review_status TEXT NOT NULL DEFAULT 'NOT_REVIEWED',
            semantic_status TEXT NOT NULL DEFAULT 'NOT_ASSESSED'
        );

        CREATE TABLE IF NOT EXISTS candidate_verse_group_members (
            group_id TEXT NOT NULL,
            verse_index INTEGER NOT NULL,
            occurrence_count INTEGER NOT NULL,
            PRIMARY KEY(group_id, verse_index),
            FOREIGN KEY(group_id)
                REFERENCES candidate_verse_groups(group_id)
        );

        CREATE TABLE IF NOT EXISTS broad_distribution_signals (
            signal_id TEXT PRIMARY KEY,
            signal_type TEXT NOT NULL,
            seed_key TEXT NOT NULL,
            verse_count INTEGER NOT NULL,
            occurrence_count INTEGER NOT NULL,
            reason TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_candidate_group_type
        ON candidate_verse_groups(group_type);

        CREATE INDEX IF NOT EXISTS idx_candidate_member_verse
        ON candidate_verse_group_members(verse_index);

        CREATE INDEX IF NOT EXISTS idx_candidate_group_seed
        ON candidate_verse_groups(seed_key);
        """)

        con.execute("DELETE FROM candidate_verse_group_members")
        con.execute("DELETE FROM candidate_verse_groups")
        con.execute("DELETE FROM broad_distribution_signals")

        report = {
            "minimum_verses": MIN_VERSES,
            "maximum_verses": MAX_VERSES,
            "lexical_groups": 0,
            "sequence_groups": 0,
            "group_memberships": 0,
            "broad_lexical_signals": 0,
            "broad_sequence_signals": 0,
            "single_verse_seeds": 0,
            "total_candidate_groups": 0,
            "automatic_topic_creation": 0,
            "automatic_thematic_approval": 0
        }

        # Lexical groups
        lexical = con.execute("""
            SELECT p.search_key,
                   COUNT(*) AS verse_count,
                   SUM(p.occurrence_count) AS occurrences,
                   s.distribution_ratio
            FROM term_postings p
            LEFT JOIN term_statistics s
              ON s.search_key = p.search_key
            GROUP BY p.search_key
            ORDER BY p.search_key
        """).fetchall()

        for item in lexical:
            key = item["search_key"]
            count = int(item["verse_count"])
            occurrences = int(item["occurrences"])
            gid = make_id("LEXICAL", key)

            if count == 1:
                report["single_verse_seeds"] += 1
                continue

            if count > MAX_VERSES:
                con.execute("""
                    INSERT INTO broad_distribution_signals
                    VALUES (?, 'LEXICAL', ?, ?, ?, ?)
                """, (
                    gid, key, count, occurrences,
                    "WIDE_LEXICAL_DISTRIBUTION_NOT_EXPANDED"
                ))
                report["broad_lexical_signals"] += 1
                continue

            if count < MIN_VERSES:
                continue

            con.execute("""
                INSERT INTO candidate_verse_groups
                (group_id, group_type, seed_key, verse_count,
                 occurrence_count, distribution_ratio, discovery_reason)
                VALUES (?, 'LEXICAL_SHARED', ?, ?, ?, ?, ?)
            """, (
                gid, key, count, occurrences,
                item["distribution_ratio"],
                "Shared normalized lexical search key"
            ))

            members = con.execute("""
                SELECT verse_index, occurrence_count
                FROM term_postings
                WHERE search_key = ?
                ORDER BY verse_index
            """, (key,)).fetchall()

            con.executemany("""
                INSERT INTO candidate_verse_group_members
                VALUES (?, ?, ?)
            """, [
                (gid, r["verse_index"], r["occurrence_count"])
                for r in members
            ])

            report["lexical_groups"] += 1
            report["group_memberships"] += len(members)

        # Sequence groups
        sequences = con.execute("""
            SELECT sequence_key, token_count, unique_verses,
                   total_occurrences
            FROM sequence_groups
            ORDER BY sequence_key
        """).fetchall()

        for item in sequences:
            key = item["sequence_key"]
            count = int(item["unique_verses"])
            occurrences = int(item["total_occurrences"])
            gid = make_id("SEQUENCE", key)

            if count == 1:
                continue

            if count > MAX_VERSES:
                con.execute("""
                    INSERT INTO broad_distribution_signals
                    VALUES (?, 'SEQUENCE', ?, ?, ?, ?)
                """, (
                    gid, key, count, occurrences,
                    "WIDE_SEQUENCE_DISTRIBUTION_NOT_EXPANDED"
                ))
                report["broad_sequence_signals"] += 1
                continue

            if count < MIN_VERSES:
                continue

            con.execute("""
                INSERT INTO candidate_verse_groups
                (group_id, group_type, seed_key, verse_count,
                 occurrence_count, discovery_reason)
                VALUES (?, 'SEQUENCE_SHARED', ?, ?, ?, ?)
            """, (
                gid, key, count, occurrences,
                "Shared adjacent token sequence; lexical evidence only"
            ))

            members = con.execute("""
                SELECT verse_index, occurrence_count
                FROM sequence_postings
                WHERE sequence_key = ?
                ORDER BY verse_index
            """, (key,)).fetchall()

            con.executemany("""
                INSERT INTO candidate_verse_group_members
                VALUES (?, ?, ?)
            """, [
                (gid, r["verse_index"], r["occurrence_count"])
                for r in members
            ])

            report["sequence_groups"] += 1
            report["group_memberships"] += len(members)

        report["total_candidate_groups"] = (
            report["lexical_groups"] + report["sequence_groups"]
        )

        report["broad_distribution_signals"] = (
            report["broad_lexical_signals"]
            + report["broad_sequence_signals"]
        )

        report["distinct_verses_in_groups"] = con.execute("""
            SELECT COUNT(DISTINCT verse_index)
            FROM candidate_verse_group_members
        """).fetchone()[0]

        report["verses_without_group_membership"] = con.execute("""
            SELECT COUNT(*)
            FROM verses v
            WHERE NOT EXISTS (
                SELECT 1
                FROM candidate_verse_group_members m
                WHERE m.verse_index = v.verse_index
            )
        """).fetchone()[0]

        report["all_quran_verses_retained"] = (
            con.execute("SELECT COUNT(*) FROM verses").fetchone()[0]
        )

        report["policy"] = (
            "Groups are independent lexical or sequence-based candidate sets, "
            "not semantic clusters or Quranic topics. Broad-distribution "
            "signals are retained without pairwise expansion. Group membership "
            "does not imply thematic relevance. Human review is required."
        )

    REPORT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("\nREPORT:", REPORT)
    print("DATABASE:", DB)

finally:
    con.close()
