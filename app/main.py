"""FastAPI service: POST /map proposes how a new source's columns map onto DPD columns."""

import logging
from typing import Callable

from fastapi import Depends, FastAPI, HTTPException

from app.catalog import load_catalog
from app.llm_mapper import LLM_ENV, LLM_USER, MODEL, MappingError, call_claude
from app.mapper import map_source
from app.schemas import MapRequest, MapResponse

log = logging.getLogger(__name__)

app = FastAPI(title="DPD source mapper", version="0.2.0")


def get_llm() -> Callable[[MapRequest], dict]:
    """The function that asks the model. Tests override this dependency."""
    return call_claude


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "dpd_columns": len(load_catalog()["columns"]),
        "model": MODEL,
        "llm_env": LLM_ENV,
        "llm_user": LLM_USER,
    }


@app.get("/dpd-columns")
def dpd_columns() -> dict:
    return load_catalog()


@app.post("/map", response_model=MapResponse)
def map_endpoint(request: MapRequest, llm: Callable = Depends(get_llm)) -> MapResponse:
    try:
        return map_source(request, llm)
    except MappingError as e:
        raise HTTPException(status_code=502, detail=str(e))
    except ImportError as e:
        raise HTTPException(
            status_code=500,
            detail=f"draup_packages[llm_manager] is not installed: {e}. See requirements.txt",
        )
    except Exception as e:  # DraupLLMManager / litellm / boto3 errors
        log.exception("LLM call failed")
        raise HTTPException(
            status_code=502,
            detail=f"LLM call failed ({type(e).__name__}): {e}. "
                   "Check the AWS credentials in .env (SSM access) and the gateway tunnel.",
        )
