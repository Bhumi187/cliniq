from src.ingest import load
from src.normalize import generic_name, normalize
from src.research import count_patients


def test_only_the_valid_patient_counts(tmp_path):
    # id: (birth date, diagnosis code, HbA1c date, HbA1c value)
    cases = {
        "counts": ("1980-01-01", "44054006", "2020-01-02", "5.8"),
        "same_day": ("1980-01-01", "44054006", "2020-01-01", "9.0"),
        "exactly_5_7": ("1980-01-01", "44054006", "2020-01-02", "5.7"),
        "under_18": ("2002-01-02", "44054006", "2020-01-02", "9.0"),
        "no_diabetes": ("1980-01-01", "15777000", "2020-01-02", "9.0"),
    }
    patients = ["Id,BIRTHDATE,DEATHDATE"]
    conditions = ["START,STOP,PATIENT,CODE"]
    meds = ["START,STOP,PATIENT,DESCRIPTION"]
    obs = ["DATE,PATIENT,CODE,VALUE,UNITS,TYPE"]
    for pid, (birth, code, day, value) in cases.items():
        patients.append(f"{pid},{birth},")
        conditions.append(f"2019-01-01,,{pid},{code}")
        meds.append(f"2020-01-01T23:00:00Z,,{pid},Metformin hydrochloride 500 MG")
        obs.append(f"{day}T01:00:00Z,{pid},4548-4,{value},%,numeric")

    for name, rows in [("patients", patients), ("conditions", conditions),
                       ("medications", meds), ("observations", obs)]:
        (tmp_path / f"{name}.csv").write_text("\n".join(rows))

    con = load(tmp_path)
    normalize(con)

    assert count_patients(con) == 1


def test_generic_names():
    long_form = "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet"
    assert generic_name(long_form) == "metformin"
    assert generic_name("Yaz 28 Day Pack") == "drospirenone / ethinyl estradiol"
    liquid = "1 ML Epinephrine 1 MG/ML Injection"
    assert generic_name(liquid) == "epinephrine"


def test_impossible_date_does_not_crash_the_pipeline(tmp_path):
    files = {
        "patients": "Id,BIRTHDATE,DEATHDATE\np1,1980-01-01,\n",
        "conditions": "START,STOP,PATIENT,CODE\n2020-02-30,,p1,x\n2020-01-01,,p1,x\n",
        "medications": "START,STOP,PATIENT,DESCRIPTION\n2020-01-01,,p1,Metformin\n",
        "observations": "DATE,PATIENT,CODE,VALUE,UNITS,TYPE\n"
        "2020-01-02,p1,4548-4,6,%,numeric\n",
    }
    for name, text in files.items():
        (tmp_path / f"{name}.csv").write_text(text)

    con = load(tmp_path)
    normalize(con)

    assert con.execute("SELECT count(*) FROM conditions").fetchone()[0] == 1
