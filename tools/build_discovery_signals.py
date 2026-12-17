import json
import math
import sqlite3
from pathlib import Path
from collections import defaultdict

BASE = Path("results/quran_map")
DB = BASE / "verse_relations.sqlite3"

if not DB.exists():
    raise SystemExit("STOP: قاعدة العلاقات غير موجودة")

con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
cur = con.cursor()

total_verses = cur.execute(
    "SELECT COUNT(*) FROM verses"
).fetchone()[0]

if total_verses != 6236:
    raise SystemExit(f"STOP: عدد الآيات غير متوقع: {total_verses}")

cur.execute("""
CREATE TABLE IF NOT EXISTS term_statistics (
    search_key TEXT PRIMARY KEY,
    total_occurrences INTEGER NOT NULL,
    verse_frequency INTEGER NOT NULL,
    distribution_ratio REAL NOT NULL,
    idf REAL NOT NULL,
    frequency_class TEXT NOT NULL
)
""")

cur.execute("DELETE FROM term_statistics")

rows = cur.execute("""
SELECT
    search_key,
    SUM(occurrence_count) AS total_occurrences,
    COUNT(*) AS verse_frequency
FROM verse_terms
GROUP BY search_key
ORDER BY search_key
""").fetchall()

for row in rows:
    frequency = row["verse_frequency"]
    ratio = frequency / total_verses
    idf = math.log((1 + total_verses) / (1 + frequency)) + 1

    if ratio >= 0.25:
        cls = "WIDE_DISTRIBUTION"
    elif ratio >= 0.05:
        cls = "MEDIUM_DISTRIBUTION"
    else:
        cls = "LIMITED_DISTRIBUTION"

    cur.execute("""
        INSERT INTO term_statistics VALUES (?, ?, ?, ?, ?, ?)
    """, (
        row["search_key"],
        row["total_occurrences"],
        frequency,
        ratio,
        idf,
        cls
    ))

con.commit()

stats_path = BASE / "term_statistics.jsonl"

with stats_path.open("w", encoding="utf-8") as f:
    for row in cur.execute("""
        SELECT * FROM term_statistics
        ORDER BY verse_frequency DESC, search_key
    """):
        f.write(json.dumps(dict(row), ensure_ascii=False) + "\n")

# استخراج مجموعات المفردات المشتركة في الآيات
# مع الاحتفاظ بها كإشارات استكشافية فقط.
clusters = defaultdict(list)

for row in cur.execute("""
    SELECT search_key, verse_frequency, frequency_class
    FROM term_statistics
    WHERE frequency_class != 'WIDE_DISTRIBUTION'
    ORDER BY verse_frequency, search_key
"""):
    clusters[row["frequency_class"]].append({
        "search_key": row["search_key"],
        "verse_frequency": row["verse_frequency"]
    })

# إحصاءات عامة
class_counts = {
    row["frequency_class"]: row["n"]
    for row in cur.execute("""
        SELECT frequency_class, COUNT(*) AS n
        FROM term_statistics
        GROUP BY frequency_class
    """)
}

report = {
    "verses": total_verses,
    "unique_terms": len(rows),
    "frequency_classes": class_counts,
    "term_statistics_file": str(stats_path),
    "discovery_policy": (
        "Statistical signals only; frequency is not meaning, "
        "topic, root, or semantic evidence."
    )
}

(BASE / "discovery_signals_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

con.close()
print(json.dumps(report, ensure_ascii=False, indent=2))
