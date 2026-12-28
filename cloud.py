"""Hosted demo on made-up patients only. The real dataset is never uploaded."""
import os
import tempfile
from pathlib import Path

from src.ingest import load
from src.normalize import normalize
from src.privacy import export

OUT = "output/cloud"


def build():
    patients = ["Id,BIRTHDATE,DEATHDATE,GENDER"]
    conditions = ["START,STOP,PATIENT,CODE"]
    meds = ["START,STOP,PATIENT,CODE,DESCRIPTION"]
    labs = ["DATE,PATIENT,CODE,VALUE,UNITS,TYPE"]
    # 100 patients: 60 take metformin, and 57 of those have an HbA1c result.
    for i in range(100):
        patients.append(f"demo{i},1970-01-01,,F")
        conditions.append(f"2019-01-01,,demo{i},44054006")
        if i < 60:
            meds.append(f"2020-01-01,,demo{i},860975,Metformin 500 MG")
        if i < 57:
            labs.append(f"2020-02-01,demo{i},4548-4,6.1,%,numeric")

    with tempfile.TemporaryDirectory() as temp:
        for name, rows in [("patients", patients), ("conditions", conditions),
                           ("medications", meds), ("observations", labs)]:
            (Path(temp) / f"{name}.csv").write_text("\n".join(rows))
        con = load(temp)
        normalize(con)
        export(con, f"{OUT}/clean.duckdb", b"demo-key")
    Path(f"{OUT}/query_history.json").unlink(missing_ok=True)


build()
os.environ["CLINIQ_OUT"] = OUT
from api import app  # noqa: E402  (the data must exist before the API starts)
