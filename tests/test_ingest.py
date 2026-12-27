from src.ingest import load


def test_bad_rows_are_logged(tmp_path):
    files = {
        "patients": "Id,BIRTHDATE,DEATHDATE\np1,1980-01-01,\n",
        "conditions": "START,STOP,PATIENT\n2020-02-30,,p1\n",
        "medications": "START,STOP,PATIENT\n2020-01-01T00:00:00Z,,ghost\n",
        "observations": "DATE,PATIENT\n2020-01-01,p1\n2020-01-01,p1\n",
    }
    for name, text in files.items():
        (tmp_path / f"{name}.csv").write_text(text)

    con = load(tmp_path)

    reasons = {r[0] for r in con.execute("SELECT reason FROM rejects").fetchall()}
    assert reasons == {"missing or invalid START", "unknown patient", "exact duplicate"}
