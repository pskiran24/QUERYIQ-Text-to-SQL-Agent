
import os
import secrets
from collections import deque
from math import ceil
from threading import Lock
from time import monotonic
from typing import Any

from dotenv import load_dotenv
from fastapi import (
    Depends,
    FastAPI,
    Header,
    HTTPException,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

load_dotenv()

from backend.agent.query_agent import run_query
from backend.database.connection import engine


# ============================================================
# CONFIGURATION
# ============================================================

QUERYIQ_API_KEY = os.getenv("QUERYIQ_API_KEY", "").strip()

RATE_LIMIT_REQUESTS = 20
RATE_LIMIT_WINDOW_SECONDS = 60

request_timestamps = deque()
rate_limit_lock = Lock()


# ============================================================
# AUTHENTICATION
# ============================================================

def verify_api_key(
    x_api_key: str | None = Header(
        default=None,
        alias="X-API-Key",
    ),
):
    """Validate the API key supplied by the frontend."""

    if not QUERYIQ_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API authentication is not configured.",
        )

    if not x_api_key or not secrets.compare_digest(
        x_api_key,
        QUERYIQ_API_KEY,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    return True


# ============================================================
# RATE LIMITING
# ============================================================

def enforce_rate_limit():
    """
    Allow at most 20 authenticated query requests
    during a rolling 60-second window.

    This limit is shared across the backend process.
    """

    current_time = monotonic()

    with rate_limit_lock:

        # Remove requests outside the rolling time window.
        while (
            request_timestamps
            and current_time - request_timestamps[0]
            >= RATE_LIMIT_WINDOW_SECONDS
        ):
            request_timestamps.popleft()

        # Reject requests when the limit is reached.
        if len(request_timestamps) >= RATE_LIMIT_REQUESTS:

            retry_after = ceil(
                RATE_LIMIT_WINDOW_SECONDS
                - (current_time - request_timestamps[0])
            )

            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    "Rate limit exceeded. "
                    "Maximum 20 queries per minute. "
                    "Please try again later."
                ),
                headers={
                    "Retry-After": str(max(1, retry_after)),
                },
            )

        # Record this accepted request.
        request_timestamps.append(current_time)


# ============================================================
# APPLICATION
# ============================================================

app = FastAPI(
    title="Text-to-SQL Analytics Agent",
    description=(
        "Natural-language analytics API powered by "
        "Gemini/Ollama, SQL validation and SQL Server."
    ),
    version="1.2.0",
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8501",
        "http://127.0.0.1:8501",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)


# ============================================================
# REQUEST / RESPONSE MODELS
# ============================================================

class QueryRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=3,
        max_length=1000,
        description="Natural-language analytical question.",
    )

    max_rows: int = Field(
        default=1000,
        ge=1,
        le=5000,
    )

    timeout_seconds: int = Field(
        default=30,
        ge=1,
        le=300,
    )


class QueryResponse(BaseModel):
    success: bool
    question: str
    sql: str | None = None
    results: dict[str, Any] | None = None
    execution: dict[str, Any] | None = None
    generation: dict[str, Any] | None = None
    error: str | None = None


# ============================================================
# HEALTH CHECK - PUBLIC
# ============================================================

@app.get("/api/health")
def health_check():

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "success": True,
            "status": "healthy",
            "database": "connected",
            "service": "Text-to-SQL Analytics Agent",
        }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "status": "unhealthy",
                "database": "disconnected",
            },
        )


# ============================================================
# QUERY ENDPOINT - AUTHENTICATED + RATE LIMITED
# ============================================================

@app.post(
    "/api/query",
    response_model=QueryResponse,
    dependencies=[
        Depends(verify_api_key),
        Depends(enforce_rate_limit),
    ],
)
def execute_analytics_query(request: QueryRequest):

    question = request.question.strip()

    if not question:
        raise HTTPException(
            status_code=422,
            detail="Question cannot be empty.",
        )

    try:
        response = run_query(
            question=question,
            max_rows=request.max_rows,
            timeout_seconds=request.timeout_seconds,
        )

        if not response["success"]:
            return {
                "success": False,
                "question": question,
                "sql": response.get("sql"),
                "results": None,
                "execution": response.get("execution"),
                "generation": response.get("generation"),
                "error": response.get("error"),
            }

        return {
            "success": True,
            "question": question,
            "sql": response["sql"],
            "results": response["results"],
            "execution": response["execution"],
            "generation": {
                "attempts": response["generation"]["attempts"],
                "validation": response["generation"]["validation"],
            },
            "error": None,
        }

    except Exception:
        raise HTTPException(
            status_code=500,
            detail=(
                "An unexpected error occurred "
                "while processing the query."
            ),
        )


# ============================================================
# ROOT ENDPOINT - PUBLIC
# ============================================================

@app.get("/")
def root():

    return {
        "message": "Text-to-SQL Analytics Agent API",
        "version": "1.2.0",
        "docs": "/docs",
        "health": "/api/health",
    }
