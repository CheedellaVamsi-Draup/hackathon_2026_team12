"""FastAPI service: proposes how a new source's columns map onto DPD columns.

POST /map       JSON body: source_name + sample_rows
POST /map/csv   upload a CSV file (header + rows)
"""

import logging
import os
from typing import Callable, Optional

import anthropic
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.catalog import load_catalog
from app.csv_input import request_from_csv_text
from app.llm_mapper import MODEL, MappingError, call_claude
from app.mapper import map_source
from app.schemas import MapRequest, MapResponse

log = logging.getLogger(__name__)

app = FastAPI(title="DPD source mapper", version="0.3.0")

# Browsers block a frontend on another origin (e.g. localhost:3000) from calling this API
# unless it allows that origin. CORS_ALLOW_ORIGINS in .env: comma-separated origins, or *.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.environ.get("CORS_ALLOW_ORIGINS", "*").split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def get_llm() -> Callable[[MapRequest], dict]:
    """The function that asks the model. Tests override this dependency."""
    return call_claude


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "dpd_columns": len(load_catalog()["columns"]), "model": MODEL}


@app.get("/dpd-columns")
def dpd_columns() -> dict:
    return load_catalog()


def _run(request: MapRequest, llm: Callable, csv_text: Optional[str] = None) -> MapResponse:
    try:
        return map_source(request, llm, csv_text)
    except MappingError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except anthropic.AuthenticationError:
        raise HTTPException(status_code=500, detail="The Anthropic key from SSM was rejected")
    except anthropic.RateLimitError as e:
        raise HTTPException(status_code=429, detail=f"Anthropic rate limit: {e}")
    except anthropic.APIStatusError as e:
        raise HTTPException(status_code=502, detail=f"Anthropic API error {e.status_code}: {e}")
    except anthropic.APIConnectionError as e:
        raise HTTPException(status_code=503, detail=f"Could not reach the Anthropic API: {e}")
    except Exception as e:  # boto3 / SSM: missing or expired AWS credentials
        log.exception("Mapping failed")
        raise HTTPException(
            status_code=500,
            detail=f"{type(e).__name__}: {str(e).rstrip('.')}. Check the AWS credentials in .env",
        )


@app.post("/map", response_model=MapResponse)
def map_endpoint(request: MapRequest, llm: Callable = Depends(get_llm)) -> MapResponse:
    return _run(request, llm)


@app.post("/map/csv", response_model=MapResponse)
async def map_csv_endpoint(
    file: UploadFile = File(..., description="Source CSV with a header row"),
    source_name: Optional[str] = Form(None, description="Defaults to the file name"),
    llm: Callable = Depends(get_llm),
) -> MapResponse:
    text = (await file.read()).decode("utf-8-sig")
    name = source_name or (file.filename or "source").rsplit(".", 1)[0]
    try:
        request = request_from_csv_text(text, name)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return _run(request, llm, csv_text=text)
