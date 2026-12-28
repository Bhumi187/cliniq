# ClinIQ: mini clinical data platform

**Live demo:** https://cliniq-rdkw.onrender.com/ (made-up patients only; the challenge dataset is not uploaded).
The demo shares one query history, so earlier queries can cause later ones to be refused until it restarts.

Turns four raw CSV files into one private dataset that can be queried only as counts.

## Setup (Python 3.10+)
    python -m venv .venv
    .venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
    pip install -r requirements.txt

## Run the pipeline (one command)
    python run.py --data-dir <folder with the four CSVs>

It prints every removed or changed row count, writes `output/clean.duckdb`,
runs a leak scan and answers the research question (66 on the supplied data).

## Query API (after run.py)
    python -m uvicorn api:app       # then open http://127.0.0.1:8000/docs

`POST /count` with any of `diagnosis`, `drug`, `lab`, `above` (strictly greater, needs `lab`).
Delete `output/query_history.json` to reset the overlap guard for a demo.

## Bad inputs and tests
    python demo.py
    python -m pytest -q

The secret key for made-up IDs is read from `CLINIQ_KEY`, or created in `~/.cliniq_key`.
Data: Coherent Data Set, MITRE, CC BY 4.0. No data is included in this repository.
