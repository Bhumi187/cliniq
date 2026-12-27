"""Start with:  uvicorn api:app    then open http://127.0.0.1:8000/docs"""
from fastapi import FastAPI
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
service = QueryService("output/clean.duckdb", "output/query_history.json")


@app.post("/count")
def count(query: CountQuery):
    return service.count(**query.model_dump())
