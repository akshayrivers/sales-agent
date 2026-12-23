"""FastAPI server and minimal web UI for the 99acres AI Sales Agent."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from src.acres_agent.agent import AcresSalesAgent
from src.acres_agent.models import AgentResponse, StructuredQuery

app = FastAPI(
    title="99acres AI Sales Agent",
    description="AI real estate sales agent with structured/unstructured support and strict guardrails.",
    version="0.2.0",
)

_agent = AcresSalesAgent(allow_live=True)
_UI_PATH = Path(__file__).parent / "static" / "index.html"


class ChatRequest(BaseModel):
    query: str | None = None
    structured: dict[str, Any] | None = None
    history: list[dict[str, str]] | None = None
    previous_query: StructuredQuery | None = None


@app.get("/", response_class=HTMLResponse)
def home() -> HTMLResponse:
    return HTMLResponse(_UI_PATH.read_text(encoding="utf-8"))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat", response_model=AgentResponse)
def chat(req: ChatRequest) -> AgentResponse:
    if req.structured is not None:
        return _agent.handle_structured(
            req.structured, history=req.history, previous_query=req.previous_query
        )
    if req.query is not None:
        return _agent.handle_unstructured(
            req.query, history=req.history, previous_query=req.previous_query
        )
    raise HTTPException(status_code=400, detail="Provide either 'query' or 'structured' in request body.")
