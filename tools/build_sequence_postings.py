import json
import sqlite3
from pathlib import Path
from collections import defaultdict
from itertools import combinations

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "results/quran_map/token_occurrences.jsonl"
DB = ROOT / "results/quran_map/verse_relations.sqlite3"
REPORT = ROOT / "results/quran_map/sequence_postings_report.json"

MAX_PAIR_VERSES = 100
NGRAM_SIZES = (2, 3, 4)

if not SOURCE.exists():
    raise SystemExit(f"Missing source: {SOURCE}")

# 1) Read every token occurrence and group by verse and position.
verses = defaultdict(list)

with SOURCE.open(encoding="utf-8") as f:
    for line_no, line in enumerate(f, 1):
        if not line.strip():
            continue
        r = json.loads(line)
        verses[int(r["verse_index"])].append(
            (int(r["token_position"]), str(r["search_key"]))
        )

for verse_index in verses:
    verses[verse_index].sort(key=lambda x: x[0])

# sequence -> verse -> all start positions
postings = defaultdict(lambda: defaultdict(list))

for verse_index, tokens in verses.items():
    for n in NGRAM_SIZES:
        for i in range(len(tokens) - n + 1):
            window = tokens[i:i+n]
            positions = [x[0] for x in window]

            # Only truly adjacent token positions form a sequence.
            if any(positions[j+1] != positions[j] + 1 for j in range(n-1)):
                continue

            sequence = tuple(x[1] for x in window)
            postings[sequence][verse_index].append(positions[0])

print("Verses read:", len(verses))
print("Unique sequences:", len(postings))

con = sqlite3.connect(DB)
con.execute("PRAGMA journal_mode=WAL")
con.execute("PRAGMA synchronous=NORMAL")

con.executescript("""
CREATE TABLE IF NOT EXISTS sequence_postings (
    sequence_key TEXT NOT NULL,
    token_count INTEGER NOT NULL,
    verse_index INTEGER NOT NULL,
    occurrence_count INTEGER NOT NULL,
    start_positions TEXT NOT NULL,
    PRIMARY KEY (sequence_key, verse_index)
);

CREATE TABLE IF NOT EXISTS sequence_groups (
    sequence_key TEXT PRIMARY KEY,
    token_count INTEGER NOT NULL,
    unique_verses INTEGER NOT NULL,
    total_occurrences INTEGER NOT NULL,
    pair_generation_status TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sequence_postings_verse
ON sequence_postings(verse_index);

CREATE INDEX IF NOT EXISTS idx_sequence_groups_size
ON sequence_groups(token_count, unique_verses);
""")

report = {
    "verses_read": len(verses),
    "unique_sequences": len(postings),
    "ngram_sizes": list(NGRAM_SIZES),
    "postings_records": 0,
    "total_sequence_occurrences": 0,
    "pair_evidence_records": 0,
    "deferred_sequence_groups": 0,
    "deferred_pair_estimate": 0,
    "max_pair_verses": MAX_PAIR_VERSES,
    "sequence_sizes": {},
    "policy": (
        "Complete occurrence postings are retained. Pairwise sequence evidence "
        "is expanded only for groups within the configured verse threshold. "
        "High-distribution sequences remain fully searchable in sequence_postings "
        "and sequence_groups. No thematic meaning is inferred or approved."
    )
}

try:
    with con:
        con.execute("DELETE FROM sequence_postings")
        con.execute("DELETE FROM sequence_groups")
        con.execute("""
            DELETE FROM relation_evidence
            WHERE evidence_type = 'LEXICAL_SEQUENCE_SHARED'
        """)

        for sequence, verse_map in postings.items():
            sequence_key = json.dumps(
                sequence, ensure_ascii=False, separators=(",", ":")
            )
            verse_ids = sorted(verse_map)
            total = sum(len(verse_map[v]) for v in verse_ids)
            n = len(sequence)

            con.executemany("""
                INSERT INTO sequence_postings
                (sequence_key, token_count, verse_index,
                 occurrence_count, start_positions)
                VALUES (?, ?, ?, ?, ?)
            """, [
                (
                    sequence_key,
                    n,
                    v,
                    len(verse_map[v]),
                    json.dumps(verse_map[v], separators=(",", ":"))
                )
                for v in verse_ids
            ])

            status = (
                "PAIR_EVIDENCE_EXPANDED"
                if len(verse_ids) <= MAX_PAIR_VERSES
                else "POSTINGS_ONLY_HIGH_DISTRIBUTION"
            )

            con.execute("""
                INSERT INTO sequence_groups
                (sequence_key, token_count, unique_verses,
                 total_occurrences, pair_generation_status)
                VALUES (?, ?, ?, ?, ?)
            """, (sequence_key, n, len(verse_ids), total, status))

            report["postings_records"] += len(verse_ids)
            report["total_sequence_occurrences"] += total
            report["sequence_sizes"][str(n)] = (
                report["sequence_sizes"].get(str(n), 0) + 1
            )

            if len(verse_ids) <= MAX_PAIR_VERSES:
                rows = []
                for a, b in combinations(verse_ids, 2):
                    rows.append((
                        a, b,
                        "LEXICAL_SEQUENCE_SHARED",
                        f"{n}:{sequence_key}",
                        "NOT_REVIEWED"
                    ))

                if rows:
                    con.executemany("""
                        INSERT OR IGNORE INTO relation_evidence
                        (verse_a, verse_b, evidence_type,
                         evidence_key, evidence_status)
                        VALUES (?, ?, ?, ?, ?)
                    """, rows)
                    report["pair_evidence_records"] += len(rows)
            else:
                report["deferred_sequence_groups"] += 1
                report["deferred_pair_estimate"] += (
                    len(verse_ids) * (len(verse_ids) - 1) // 2
                )

    con.execute("PRAGMA optimize")

finally:
    con.close()

REPORT.write_text(
    json.dumps(report, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print(json.dumps(report, ensure_ascii=False, indent=2))
print("\nREPORT:", REPORT)
print("DATABASE:", DB)
