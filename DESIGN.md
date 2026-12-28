# Design note

**Flow:** ingest (DuckDB, in memory) → normalise → private export → aggregate API.

**Rules** (row counts are printed by `run.py` and stored in `rejects`)
- Exact duplicate rows are removed (1,249 observations). Rows that merely share patient, time and code are kept.
- Missing or impossible required dates, unknown patients and future or pre-birth events are removed.
- A STOP before START is blanked, not the row (70), so no start date is lost.
- Blank STOP is kept and means ongoing (conditions 22,007; medications 11,819). Blank units (51,831 observations) are all text answers and are kept.
- Dates are the calendar day as written; no timezone conversion.
- `[iU]/L` becomes `U/L`. Globulin labelled g/L has g/dL-sized values, so only the label changes (12,773).
- Unindexed eGFR (mL/min) is kept as a separate test (14,640).
- Drug names are reduced to ingredients by text rules plus a small brand list.

**Privacy:** column allowlist, HMAC patient IDs, one date shift per patient (chosen so the adult/child
result at first metformin does not change), rare text answers blanked, leak scan on the output.

**Query protection:** counts under 10 are refused. Our own feature, the overlap guard, also refuses a
query whose patient set differs from everyone, or from an earlier answered set, by 1 to 9 people.
The idea came from the brief's question about several queries revealing one person.
Real example: metformin = 215, metformin with any HbA1c = 209; the second would expose 6.

**Several queries together:** the guard compares pairs only. Three or more combined queries can still
leak. Next steps would be a query budget per user, fixed query templates, or added noise (differential privacy).

**Limits and what was left out:** no authentication or dashboard; history is one local file; refusals
give a small hint; the guard blocks some harmless queries; the leak scan only knows identifiers from
`patients.csv`; rare codes and demographics could still identify someone; new brands need adding.

## AI log
AI assistants were used for planning (ChatGPT, Claude) and Claude wrote the code, tests and this draft.

| What AI got wrong | How it showed up | Change |
|---|---|---|
| First draft removed whole rows with a bad STOP | Review against the question's "earliest START" rule | Only STOP is blanked |
| Drug parser treated `mg/ml` as a drug combination | Reading the generated names | Split pattern fixed |
| A second export crashed on a temp table | Test | `CREATE OR REPLACE` |
| Impossible date crashed the pipeline even after rejection | Bad-input demo | Table rebuilt instead of `ALTER TYPE`; test added |

**My part:** I chose the problem, ran the pipeline and tests on my machine, checked the differencing attack in the live API, pushed the code and deployed the demo.
