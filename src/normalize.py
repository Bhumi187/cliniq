"""One date format, generic drug names, one unit per lab test."""
import re

from src.ingest import blank, reject

# Brand-only names that no text rule can turn into ingredients.
BRANDS = {
    "camila": "norethindrone",
    "errin": "norethindrone",
    "jolivette": "norethindrone",
    "estrostep": "ethinyl estradiol / norethindrone",
    "levora": "ethinyl estradiol / levonorgestrel",
    "seasonique": "ethinyl estradiol / levonorgestrel",
    "natazia": "dienogest / estradiol valerate",
    "norinyl": "mestranol / norethindrone",
    "ortho tri-cyclen": "ethinyl estradiol / norgestimate",
    "trinessa": "ethinyl estradiol / norgestimate",
    "yaz ": "drospirenone / ethinyl estradiol",
    "nuvaring": "ethinyl estradiol / etonogestrel",
    "mirena": "levonorgestrel",
    "kyleena": "levonorgestrel",
    "liletta": "levonorgestrel",
    "verzenio": "abemaciclib",
    "pulmozyme": "dornase alfa",
}
STRENGTH = r"\s[\d.]+\s*(mg|ml|unt)\b.*"
FORMS = r"\s(transdermal patch|injection|oral tablet)$"


def generic_name(description):
    text = " ".join(description.lower().split())
    for brand, ingredients in BRANDS.items():
        if text.startswith(brand):
            return ingredients
    text = re.sub(r"\[.*?\]", "", text)
    # Leading packaging: "nda020503", "24 hr", "10 ml", "200 actuat".
    text = re.sub(r"^(abuse-deterrent |nda\d+ |[\d.]+ ?(hr|ml|actuat) )+", "", text)
    parts = []
    # Split combinations ("a / b", "a/b") but not units such as "mg/ml".
    for part in re.split(r"\s+/\s+|(?<=[a-z]{4})/(?=[a-z]{4})", text):
        part = re.sub(STRENGTH, "", part)
        part = re.sub(FORMS, "", part)
        parts.append(part.replace(" hydrochloride", "").strip())
    return " / ".join(sorted(set(parts)))


def normalize(con):
    # 1. Impossible dates: in the future, or an event before the patient's birth.
    for table, col in [("conditions", "START"), ("medications", "START"),
                       ("observations", "DATE")]:
        reject(con, table, f"left({col}, 10)::DATE > current_date", "date in future")
        reject(
            con,
            table,
            f"left({col}, 10) < (SELECT BIRTHDATE FROM patients p "
            f"WHERE p.Id = {table}.PATIENT)",
            "date before birth",
        )
    blank(con, "patients", "DEATHDATE < BIRTHDATE", "DEATHDATE",
          "death before birth blanked")

    # 2. One date format: the calendar day exactly as written, no timezone maths.
    for table, col in [("patients", "BIRTHDATE"), ("patients", "DEATHDATE"),
                       ("conditions", "START"), ("conditions", "STOP"),
                       ("medications", "START"), ("medications", "STOP"),
                       ("observations", "DATE")]:
        # Rebuild instead of ALTER TYPE: ALTER also tries to cast rows that
        # were already rejected and deleted, and crashes on an impossible date.
        con.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * REPLACE "
                    f"(left({col}, 10)::DATE AS {col}) FROM {table}")

    # 3. Generic drug names. The original description is kept.
    con.execute("ALTER TABLE medications ADD COLUMN generic_name VARCHAR")
    names = con.execute("SELECT DISTINCT DESCRIPTION FROM medications "
                        "WHERE DESCRIPTION IS NOT NULL").fetchall()
    for (name,) in names:
        con.execute("UPDATE medications SET generic_name = ? WHERE DESCRIPTION = ?",
                    [generic_name(name), name])

    normalize_units(con)


def change(con, condition, assignment, reason):
    """Log the matching observations, then edit them."""
    con.execute("INSERT INTO rejects SELECT 'observations.csv', row_no, ? "
                f"FROM observations WHERE {condition}", [reason])
    con.execute(f"UPDATE observations SET {assignment} WHERE {condition}")


def normalize_units(con):
    reject(con, "observations",
           "TYPE = 'numeric' AND TRY_CAST(VALUE AS DOUBLE) IS NULL",
           "non-numeric value")

    # Same unit, two spellings.
    change(con, "UNITS = '[iU]/L'", "UNITS = 'U/L'", "[iU]/L renamed to U/L")

    # Globulin: values of 2 to 4 are g/dL whatever the label says.
    globulin = "CODE = '10834-0' AND UNITS = 'g/L' AND TRY_CAST(VALUE AS DOUBLE)"
    change(con, f"{globulin} >= 10",
           "VALUE = (VALUE::DOUBLE / 10)::VARCHAR, UNITS = 'g/dL'",
           "globulin converted from g/L to g/dL")
    change(con, f"{globulin} < 10", "UNITS = 'g/dL'",
           "globulin label corrected to g/dL, value unchanged")

    # eGFR with and without body-surface indexing are different measurements.
    change(con, "CODE = '33914-3' AND UNITS = 'mL/min'", "CODE = '33914-3-unindexed'",
           "unindexed eGFR kept as a separate test")

    # HbA1c must be in %. Other tests: the most common unit wins.
    reject(con, "observations", "CODE = '4548-4' AND UNITS IS DISTINCT FROM '%'",
           "HbA1c not in %")
    reject(
        con,
        "observations",
        "UNITS IS NOT NULL AND UNITS <> (SELECT mode(o.UNITS) FROM observations o "
        "WHERE o.CODE = observations.CODE)",
        "unexpected unit for this test",
    )
