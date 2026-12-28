"""Start with:  uvicorn api:app    then open http://127.0.0.1:8000/docs"""
import os

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.query import QueryService


class CountQuery(BaseModel):
    # A misspelt filter must fail loudly, not silently widen the query.
    model_config = ConfigDict(extra="forbid")

    diagnosis: str | None = Field(None, examples=["44054006"])
    drug: str | None = Field(None, examples=["metformin"], min_length=4)
    lab: str | None = Field(None, examples=["4548-4"])
    above: float | None = Field(None, allow_inf_nan=False)

    @model_validator(mode="after")
    def above_needs_lab(self):
        if self.above is not None and not self.lab:
            raise ValueError("'above' needs a 'lab' code")
        return self


app = FastAPI(title="ClinIQ aggregate query API")
OUT = os.environ.get("CLINIQ_OUT", "output")
service = QueryService(f"{OUT}/clean.duckdb", f"{OUT}/query_history.json")


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/docs")


@app.post("/count")
def count(query: CountQuery):
    return service.count(**query.model_dump())
