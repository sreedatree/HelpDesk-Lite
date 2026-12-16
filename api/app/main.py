from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok"]


app = FastAPI(title="HelpDesk Lite API")


@app.get("/health", tags=["Service"], response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")
