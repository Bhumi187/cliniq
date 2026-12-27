import argparse

import duckdb

from src.ingest import TABLES, load
from src.normalize import normalize
from src.privacy import export, find_leaks, load_key
from src.research import count_patients

parser = argparse.ArgumentParser()
parser.add_argument("--data-dir", required=True)
parser.add_argument("--out", default="output/clean.duckdb")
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

export(con, args.out, load_key())
leaks = find_leaks(con, args.out)
if leaks:
    raise SystemExit(f"Identifiers found in output: {leaks}")
print(f"\nPrivate dataset written to {args.out}; leak scan passed")

# The answer comes from the private dataset, not the raw data.
answer = count_patients(duckdb.connect(args.out, read_only=True))
shown = answer if answer >= 10 else "suppressed (under 10)"
print(f"Research question answer: {shown}")
