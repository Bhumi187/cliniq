"""The research question, one rule per step."""

QUERY = """
WITH first_metformin AS (
    SELECT PATIENT, min(START) AS first_date
    FROM medications
    WHERE generic_name LIKE '%metformin%'
    GROUP BY PATIENT
),
cohort AS (
    SELECT m.PATIENT, m.first_date
    FROM first_metformin m
    JOIN patients p ON p.Id = m.PATIENT
    WHERE date_sub('year', p.BIRTHDATE, m.first_date) >= 18
      AND m.PATIENT IN (SELECT PATIENT FROM conditions WHERE CODE = '44054006')
)
SELECT count(DISTINCT c.PATIENT)
FROM cohort c
JOIN observations o ON o.PATIENT = c.PATIENT
WHERE o.CODE = '4548-4'
  AND TRY_CAST(o.VALUE AS DOUBLE) > 5.7
  AND o.DATE > c.first_date
"""


def count_patients(con):
    return con.execute(QUERY).fetchone()[0]
