"""Load the four CSVs into DuckDB and log every row we remove or change."""
from pathlib import Path
import duckdb

# table -> (required date columns, optional date columns)
TABLES = {
    "patients": (["BIRTHDATE"], ["DEATHDATE"]),  # must stay first
    "conditions": (["START"], ["STOP"]),
    "medications": (["START"], ["STOP"]),
    "observations": (["DATE"], []),
}


def bad_date(col, required):
    """SQL that is true when a date is unusable. Only the written day is read."""
    invalid = f'TRY_CAST(left("{col}", 10) AS DATE) IS NULL'
    if required:
        return f'("{col}" IS NULL OR {invalid})'
    return f'("{col}" IS NOT NULL AND {invalid})'


def reject(con, table, condition, reason):
    """Log matching rows (file and row number only, no identifiers), then delete."""
    con.execute(
        f"INSERT INTO rejects SELECT '{table}.csv', row_no, '{reason}' "
        f"FROM {table} WHERE {condition}"
    )
    con.execute(f"DELETE FROM {table} WHERE {condition}")


def blank(con, table, condition, col, reason):
    """Keep the row, clear only the unusable optional value, and log it."""
    con.execute(
        f"INSERT INTO rejects SELECT '{table}.csv', row_no, '{reason}' "
        f"FROM {table} WHERE {condition}"
    )
    con.execute(f'UPDATE {table} SET "{col}" = NULL WHERE {condition}')


def load(data_dir):
    # In-memory on purpose: raw names and IDs are never written to disk.
    con = duckdb.connect()
    con.execute("CREATE TABLE rejects (file VARCHAR, row_no BIGINT, reason VARCHAR)")

    for table, (required, optional) in TABLES.items():
        path = (Path(data_dir) / f"{table}.csv").as_posix()
        # Everything as text so nothing is silently converted.
        # row_no counts data rows; the header is not counted.
        con.execute(
            f"CREATE TABLE {table} AS SELECT row_number() OVER () AS row_no, * "
            "FROM read_csv(?, header=true, all_varchar=true)",
            [path],
        )

        columns = [r[0] for r in con.execute(f"DESCRIBE {table}").fetchall()]
        same = ", ".join(f'"{c}"' for c in columns if c != "row_no")
        reject(
            con,
            table,
            f"row_no NOT IN (SELECT min(row_no) FROM {table} GROUP BY {same})",
            "exact duplicate",
        )

        for col in required:
            reject(con, table, bad_date(col, True), f"missing or invalid {col}")
        for col in optional:
            blank(con, table, bad_date(col, False), col, f"invalid {col} blanked")
        if "STOP" in optional:
            blank(
                con,
                table,
                "left(STOP, 10) < left(START, 10)",
                "STOP",
                "STOP before START blanked",
            )

        if table == "patients":
            reject(con, table, "Id IS NULL", "missing patient Id")
            reject(
                con,
                table,
                "row_no NOT IN (SELECT min(row_no) FROM patients GROUP BY Id)",
                "repeated patient Id",
            )
        else:
            reject(
                con,
                table,
                "PATIENT IS NULL OR PATIENT NOT IN (SELECT Id FROM patients)",
                "unknown patient",
            )
    return con
