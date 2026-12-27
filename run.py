import argparse

from src.ingest import TABLES, load
from src.normalize import normalize
from src.research import count_patients

parser = argparse.ArgumentParser()
parser.add_argument("--data-dir", required=True)
args = parser.parse_args()

con = load(args.data_dir)
normalize(con)

for table in TABLES:
    count = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    print(f"{table}: {count} rows kept")

print("\nRemoved or changed rows:")
for row in con.execute(
    "SELECT file, reason, count(*) FROM rejects GROUP BY ALL ORDER BY ALL"
).fetchall():
    print(*row, sep=" | ")

answer = count_patients(con)
shown = answer if answer >= 10 else "suppressed (under 10)"
print(f"\nResearch question answer: {shown}")
