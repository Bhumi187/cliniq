"""Write a research copy with made-up IDs, shifted dates and no identifiers."""
import hashlib
import hmac
import os
import re
import secrets
from datetime import date, timedelta
from pathlib import Path

import duckdb

# Allowlist: only these columns leave the pipeline. Anything new stays behind.
KEEP = {
    "patients": ["Id", "BIRTHDATE", "DEATHDATE", "GENDER"],
    "conditions": ["START", "STOP", "PATIENT", "CODE"],
    "medications": ["START", "STOP", "PATIENT", "CODE", "generic_name"],
    "observations": ["DATE", "PATIENT", "CODE", "VALUE", "UNITS", "TYPE"],
    "rejects": ["file", "row_no", "reason"],
}
DATES = {"BIRTHDATE", "DEATHDATE", "START", "STOP", "DATE"}
IDENTIFIERS = ["Id", "SSN", "DRIVERS", "PASSPORT", "FIRST", "LAST", "MAIDEN", "ADDRESS"]


def load_key():
    """Secret from CLINIQ_KEY, else a random one kept outside the repository."""
    if os.environ.get("CLINIQ_KEY"):
        return os.environ["CLINIQ_KEY"].encode()
    path = Path.home() / ".cliniq_key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip().encode()


def digest(key, text):
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def age(birth, day):
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))


def shift_days(key, patient, birth, metformin):
    """A stable offset per patient that never flips the adult/child answer.

    Leap years can move someone across their 18th birthday, so such an
    offset is skipped and the next one is tried.
    """
    for attempt in range(1000):
        days = int(digest(key, f"shift:{patient}:{attempt}"), 16) % 365 + 1
        offset = timedelta(days=-days)
        if metformin is None or (
            (age(birth, metformin) >= 18)
            == (age(birth + offset, metformin + offset) >= 18)
        ):
            return -days
    raise ValueError("no safe date shift found")


def export(con, out_path, key):
    patients = con.execute(
        "SELECT p.Id, p.BIRTHDATE, (SELECT min(START) FROM medications m "
        "WHERE m.PATIENT = p.Id AND m.generic_name LIKE '%metformin%') FROM patients p"
    ).fetchall()
    rows = [
        (pid, "P-" + digest(key, f"id:{pid}")[:16], shift_days(key, pid, birth, met))
        for pid, birth, met in patients
    ]
    con.execute("CREATE OR REPLACE TEMP TABLE ids (old VARCHAR, new VARCHAR, days INTEGER)")
    con.executemany("INSERT INTO ids VALUES (?, ?, ?)", rows)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.unlink(missing_ok=True)
    con.execute(f"ATTACH '{out_path.as_posix().replace(chr(39), chr(39) * 2)}' AS clean")

    for table, columns in KEEP.items():
        select = []
        for col in columns:
            if table != "rejects" and col in ("Id", "PATIENT"):
                select.append(f"ids.new AS {col}")
            elif col in DATES:
                select.append(f"t.{col} + ids.days AS {col}")
            elif col == "VALUE":
                # Text answers are kept only if 10 or more patients share them.
                select.append(
                    "CASE WHEN t.TYPE = 'numeric' OR (t.CODE, t.VALUE) IN ("
                    "SELECT (CODE, VALUE) FROM observations GROUP BY CODE, VALUE "
                    "HAVING count(DISTINCT PATIENT) >= 10) THEN t.VALUE END AS VALUE"
                )
            else:
                select.append(f"t.{col}")
        join = ""
        if table != "rejects":
            join = f"JOIN ids ON ids.old = t.{'Id' if table == 'patients' else 'PATIENT'}"
        con.execute(
            f"CREATE TABLE clean.{table} AS "
            f"SELECT {', '.join(select)} FROM {table} t {join}"
        )
    con.execute("DETACH clean")


def find_leaks(raw, out_path):
    """Search every text value in the exported file for an original identifier."""
    words, addresses = set(), set()
    for col in IDENTIFIERS:
        for (value,) in raw.execute(f"SELECT DISTINCT {col} FROM patients").fetchall():
            if value and len(value) >= 4:
                (addresses if col == "ADDRESS" else words).add(value.lower())

    leaks = []
    clean = duckdb.connect(str(out_path), read_only=True)
    columns = clean.execute(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE data_type = 'VARCHAR'"
    ).fetchall()
    for table, column in columns:
        values = clean.execute(
            f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL"
        ).fetchall()
        for (value,) in values:
            text = value.lower()
            tokens = set(re.findall(r"[a-z0-9-]+", text))
            if tokens & words or any(address in text for address in addresses):
                leaks.append((table, column))
                break
    clean.close()
    return leaks
