"""Feed the pipeline bad inputs and two attack queries, on made-up data."""
import tempfile
from pathlib import Path

from src.ingest import load
from src.normalize import normalize
from src.privacy import export
from src.query import QueryService


def write(folder, name, rows):
    (folder / f"{name}.csv").write_text("\n".join(rows))


with tempfile.TemporaryDirectory() as temp:
    folder = Path(temp)
    patients = ["Id,BIRTHDATE,DEATHDATE,GENDER"]
    conditions = ["START,STOP,PATIENT,CODE"]
    meds = ["START,STOP,PATIENT,CODE,DESCRIPTION"]
    labs = ["DATE,PATIENT,CODE,VALUE,UNITS,TYPE"]

    # 30 ordinary patients on metformin; 3 of them also have a rare diagnosis.
    for i in range(30):
        patients.append(f"demo{i},1970-01-01,,F")
        meds.append(f"2020-01-01,,demo{i},860975,Metformin 500 MG")
        conditions.append(f"2019-01-01,,demo{i},{'rare' if i < 3 else 'common'}")

    labs.append("2020-02-01,demo0,4548-4,6.1,%,numeric")
    labs.append("2020-02-01,demo1,4548-4,43,mmol/mol,numeric")  # wrong unit
    conditions.append("2020-02-30,,demo2,common")               # impossible date
    meds.append("2020-01-01,,nobody,860975,Metformin 500 MG")   # unknown patient

    for name, rows in [("patients", patients), ("conditions", conditions),
                       ("medications", meds), ("observations", labs)]:
        write(folder, name, rows)

    con = load(folder)
    normalize(con)
    print("BAD ROWS CAUGHT")
    for row in con.execute("SELECT file, row_no, reason FROM rejects "
                           "ORDER BY ALL").fetchall():
        print("  ", *row, sep=" | ")

    export(con, folder / "clean.duckdb", b"demo-key")
    service = QueryService(folder / "clean.duckdb", folder / "history.json")

    print("\nSINGLE-OUT QUERY")
    print("   rare diagnosis:", service.count(diagnosis="rare"))

    print("\nDIFFERENCING ATTACK (30 minus 27 would expose 3 people)")
    print("   everyone on metformin:", service.count(drug="metformin"))
    print("   metformin + common diagnosis:",
          service.count(drug="metformin", diagnosis="common"))
