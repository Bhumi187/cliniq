from datetime import date

import duckdb

from src.ingest import load
from src.normalize import normalize
from src.privacy import export, find_leaks
from src.research import count_patients


def make_data(folder, value="5.8"):
    files = {
        "patients": "Id,BIRTHDATE,DEATHDATE,GENDER,SSN,DRIVERS,PASSPORT,FIRST,LAST,"
        "MAIDEN,ADDRESS\n"
        "abcd-1,2002-03-01,,F,999-11-2222,S9999,X1234X,Asha,Verma,,12 Lake Road\n",
        "conditions": "START,STOP,PATIENT,CODE\n2019-01-01,,abcd-1,44054006\n",
        # Metformin starts exactly on the 18th birthday.
        "medications": "START,STOP,PATIENT,CODE,DESCRIPTION\n"
        "2020-03-01T00:00:00Z,,abcd-1,860975,Metformin 500 MG\n",
        "observations": "DATE,PATIENT,CODE,VALUE,UNITS,TYPE\n"
        f"2020-03-02T00:00:00Z,abcd-1,4548-4,{value},%,numeric\n"
        "2020-03-02T00:00:00Z,abcd-1,note,Lives at 12 Lake Road,,text\n",
    }
    for name, text in files.items():
        (folder / f"{name}.csv").write_text(text)
    con = load(folder)
    normalize(con)
    return con


def test_no_identifiers_and_same_answer_after_shifting(tmp_path):
    con = make_data(tmp_path)
    out = tmp_path / "clean.duckdb"

    for number in range(20):  # many keys, so many different offsets
        export(con, out, f"key{number}".encode())
        assert find_leaks(con, out) == []
        clean = duckdb.connect(str(out), read_only=True)
        birth = clean.execute("SELECT BIRTHDATE FROM patients").fetchone()[0]
        assert birth != date(2002, 3, 1)
        assert count_patients(clean) == 1
        clean.close()


def test_scanner_catches_a_planted_leak(tmp_path):
    con = make_data(tmp_path)
    out = tmp_path / "clean.duckdb"
    export(con, out, b"key")

    clean = duckdb.connect(str(out))
    clean.execute("UPDATE observations SET UNITS = 'asha' WHERE CODE = '4548-4'")
    clean.close()

    assert find_leaks(con, out) == [("observations", "UNITS")]
