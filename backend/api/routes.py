from fastapi import APIRouter, HTTPException, UploadFile, File
from models.response import HealthResponse, APIResponse
from services.pdf_extractor import extract_text, extract_pages, extract_tables
from utils.logger import app_logger
import os, shutil, tempfile

router = APIRouter()

# ── existing route (unchanged) ──────────────────────────────────────────────
@router.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check():
    app_logger.info("Health check called")
    return HealthResponse(
        status="ok",
        version="0.1.0",
        environment=os.getenv("ENVIRONMENT", "development"),
    )

# ── new PDF extraction routes ────────────────────────────────────────────────
def _save_upload(file: UploadFile) -> str:
    """Save an UploadFile to a temp path and return the path."""
    suffix = os.path.splitext(file.filename)[-1] or ".pdf"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    shutil.copyfileobj(file.file, tmp)
    tmp.close()
    return tmp.name


@router.post("/extract/text", response_model=APIResponse, tags=["Extraction"])
async def api_extract_text(file: UploadFile = File(...)):
    """Upload a PDF and return its full extracted text."""
    tmp_path = _save_upload(file)
    try:
        result = extract_text(tmp_path)
        return APIResponse(success=True, message="Text extracted", data=result)
    except Exception as e:
        app_logger.error(f"api_extract_text | {e}")
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        os.unlink(tmp_path)


@router.post("/extract/pages", response_model=APIResponse, tags=["Extraction"])
async def api_extract_pages(file: UploadFile = File(...)):
    """Upload a PDF and return page-wise text and metadata."""
    tmp_path = _save_upload(file)
    try:
        result = extract_pages(tmp_path)
        return APIResponse(success=True, message="Pages extracted", data=result)
    except Exception as e:
        app_logger.error(f"api_extract_pages | {e}")
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        os.unlink(tmp_path)


@router.post("/extract/tables", response_model=APIResponse, tags=["Extraction"])
async def api_extract_tables(file: UploadFile = File(...)):
    """Upload a PDF and return all extracted tables."""
    tmp_path = _save_upload(file)
    try:
        result = extract_tables(tmp_path)
        return APIResponse(success=True, message="Tables extracted", data=result)
    except Exception as e:
        app_logger.error(f"api_extract_tables | {e}")
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        os.unlink(tmp_path)
from fastapi import APIRouter, HTTPException, UploadFile, File
from pydantic import BaseModel
from models.response import HealthResponse, APIResponse
from services.pdf_extractor import extract_text, extract_pages, extract_tables
from services.esg_extractor import extract_esg_attributes
from utils.logger import app_logger
import os, shutil, tempfile

router = APIRouter()


# ── existing routes (unchanged) ─────────────────────────────────────────────

@router.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check():
    app_logger.info("Health check called")
    return HealthResponse(
        status="ok",
        version="0.1.0",
        environment=os.getenv("ENVIRONMENT", "development"),
    )


def _save_upload(file: UploadFile) -> str:
    suffix = os.path.splitext(file.filename)[-1] or ".pdf"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    shutil.copyfileobj(file.file, tmp)
    tmp.close()
    return tmp.name


@router.post("/extract/text", response_model=APIResponse, tags=["Extraction"])
async def api_extract_text(file: UploadFile = File(...)):
    tmp_path = _save_upload(file)
    try:
        result = extract_text(tmp_path)
        return APIResponse(success=True, message="Text extracted", data=result)
    except Exception as e:
        app_logger.error(f"api_extract_text | {e}")
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        os.unlink(tmp_path)


@router.post("/extract/pages", response_model=APIResponse, tags=["Extraction"])
async def api_extract_pages(file: UploadFile = File(...)):
    tmp_path = _save_upload(file)
    try:
        result = extract_pages(tmp_path)
        return APIResponse(success=True, message="Pages extracted", data=result)
    except Exception as e:
        app_logger.error(f"api_extract_pages | {e}")
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        os.unlink(tmp_path)


@router.post("/extract/tables", response_model=APIResponse, tags=["Extraction"])
async def api_extract_tables(file: UploadFile = File(...)):
    tmp_path = _save_upload(file)
    try:
        result = extract_tables(tmp_path)
        return APIResponse(success=True, message="Tables extracted", data=result)
    except Exception as e:
        app_logger.error(f"api_extract_tables | {e}")
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        os.unlink(tmp_path)


# ── NEW: ESG attribute extraction ────────────────────────────────────────────

class ESGTextRequest(BaseModel):
    """Request body for the /extract/esg endpoint."""
    text: str


@router.post("/extract/esg", response_model=APIResponse, tags=["ESG Extraction"])
async def api_extract_esg_from_text(body: ESGTextRequest):
    """
    Accept raw text (e.g. from /extract/text) and return structured ESG attributes.

    Intended pipeline:
        POST /extract/text  → get full_text
        POST /extract/esg   → get structured ESG fields
    """
    try:
        result = extract_esg_attributes(body.text)
        found = result["extraction_summary"]["found"]
        total = result["extraction_summary"]["total_fields"]
        return APIResponse(
            success=True,
            message=f"ESG attributes extracted: {found}/{total} fields found",
            data=result,
        )
    except Exception as e:
        app_logger.error(f"api_extract_esg | {e}")
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/extract/esg/pdf", response_model=APIResponse, tags=["ESG Extraction"])
async def api_extract_esg_from_pdf(file: UploadFile = File(...)):
    """
    Convenience endpoint: upload a PDF and get ESG attributes in one call.
    Internally runs extract_text() → extract_esg_attributes() in sequence.
    """
    tmp_path = _save_upload(file)
    try:
        raw = extract_text(tmp_path)
        result = extract_esg_attributes(raw["full_text"])
        found = result["extraction_summary"]["found"]
        total = result["extraction_summary"]["total_fields"]
        return APIResponse(
            success=True,
            message=f"ESG attributes extracted from PDF: {found}/{total} fields found",
            data=result,
        )
    except Exception as e:
        app_logger.error(f"api_extract_esg_pdf | {e}")
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        os.unlink(tmp_path)

from services.data_cleaner import clean_esg_data, normalize_units, normalize_currency

class ESGCleanRequest(BaseModel):
    """Request body: pass the full output of /extract/esg directly."""
    extracted: dict


@router.post("/clean/esg", response_model=APIResponse, tags=["ESG Cleaning"])
async def api_clean_esg(body: ESGCleanRequest):
    """
    Clean and normalize an ESG attribute dict.
    Pass the full response data from POST /extract/esg as the request body.

    Pipeline: normalize_units() → normalize_currency()
    Raw values are preserved. Cleaned values appear under each field's
    'normalized' key.
    """
    try:
        result = clean_esg_data(body.extracted)
        summary = result.get("cleaning_summary", {})
        return APIResponse(
            success=True,
            message=(
                f"Cleaning complete — "
                f"absolute: {summary.get('absolute_fields', 0)}, "
                f"percentage: {summary.get('percentage_fields', 0)}, "
                f"missing: {summary.get('missing_fields', 0)}"
            ),
            data=result,
        )
    except Exception as e:
        app_logger.error(f"api_clean_esg | {e}")
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/clean/esg/pdf", response_model=APIResponse, tags=["ESG Cleaning"])
async def api_clean_esg_from_pdf(file: UploadFile = File(...)):
    """
    Convenience endpoint: PDF → extract → clean in one call.
    Returns fully cleaned ESG data with normalized values.
    """
    tmp_path = _save_upload(file)
    try:
        raw        = extract_text(tmp_path)
        extracted  = extract_esg_attributes(raw["full_text"])
        cleaned    = clean_esg_data(extracted)
        summary    = cleaned.get("cleaning_summary", {})
        return APIResponse(
            success=True,
            message=(
                f"PDF cleaned — "
                f"absolute: {summary.get('absolute_fields', 0)}, "
                f"percentage: {summary.get('percentage_fields', 0)}, "
                f"missing: {summary.get('missing_fields', 0)}"
            ),
            data=cleaned,
        )
    except Exception as e:
        app_logger.error(f"api_clean_esg_pdf | {e}")
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        os.unlink(tmp_path)
from services.proxy_handler import handle_missing_data


class ProxyRequest(BaseModel):
    """Pass the full response.data from POST /clean/esg as the body."""
    cleaned: dict


@router.post("/proxy/esg", response_model=APIResponse, tags=["ESG Proxy"])
async def api_proxy_esg(body: ProxyRequest):
    """
    Handle missing ESG fields using proxy inference.
    Send the full data object from POST /clean/esg as request body.

    Adds a 'proxy' block to each field and a 'non_disclosure_risks' list.
    Original and normalized values are never overwritten.
    """
    try:
        result  = handle_missing_data(body.cleaned)
        summary = result.get("proxy_summary", {})
        risks   = result.get("non_disclosure_risks", [])
        return APIResponse(
            success=True,
            message=(
                f"Proxy complete — "
                f"missing: {summary.get('originally_missing', 0)}, "
                f"proxies applied: {summary.get('proxies_applied', 0)}, "
                f"with value: {summary.get('proxies_with_value', 0)}, "
                f"critical risks: {summary.get('critical_risks', 0)}"
            ),
            data=result,
        )
    except Exception as e:
        app_logger.error(f"api_proxy_esg | {e}")
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/proxy/esg/pdf", response_model=APIResponse, tags=["ESG Proxy"])
async def api_proxy_esg_from_pdf(file: UploadFile = File(...)):
    """
    Full pipeline: PDF → extract → clean → proxy, in one call.
    Returns ESG data with original values, normalized values,
    proxy inferences, and non-disclosure risk signals.
    """
    tmp_path = _save_upload(file)
    try:
        raw     = extract_text(tmp_path)
        esg     = extract_esg_attributes(raw["full_text"])
        cleaned = clean_esg_data(esg)
        proxied = handle_missing_data(cleaned)
        summary = proxied.get("proxy_summary", {})
        return APIResponse(
            success=True,
            message=(
                f"Full pipeline complete — "
                f"proxies: {summary.get('proxies_applied', 0)}, "
                f"critical risks: {summary.get('critical_risks', 0)}"
            ),
            data=proxied,
        )
    except Exception as e:
        app_logger.error(f"api_proxy_esg_pdf | {e}")
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        os.unlink(tmp_path)


from services.metrics import (
    fraud_score,
    carbon_consistency,
    financial_alignment,
    sentiment_correlation,
    greenwashing_score,
    cross_verification,
)


class MetricsRequest(BaseModel):
    """Pass the full response.data from POST /proxy/esg as the body."""
    data: dict


@router.post("/metrics/fraud", response_model=APIResponse, tags=["ESG Metrics"])
async def api_fraud_score(body: MetricsRequest):
    """Master ESG fraud score — aggregates all six analytical engines."""
    try:
        result = fraud_score(body.data)
        return APIResponse(
            success=True,
            message=f"Fraud score: {result['score']:.4f} Grade: {result['grade']}",
            data=result,
        )
    except Exception as e:
        app_logger.error(f"api_fraud_score | {e}")
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/metrics/carbon", response_model=APIResponse, tags=["ESG Metrics"])
async def api_carbon_consistency(body: MetricsRequest):
    """Carbon consistency check — internal emission arithmetic verification."""
    try:
        result = carbon_consistency(body.data)
        return APIResponse(success=True,
            message=f"Carbon consistency: {result['score']:.4f} Grade: {result['grade']}",
            data=result)
    except Exception as e:
        app_logger.error(f"api_carbon_consistency | {e}")
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/metrics/financial", response_model=APIResponse, tags=["ESG Metrics"])
async def api_financial_alignment(body: MetricsRequest):
    """Financial alignment — ESG investment vs financial reality."""
    try:
        result = financial_alignment(body.data)
        return APIResponse(success=True,
            message=f"Financial alignment: {result['score']:.4f} Grade: {result['grade']}",
            data=result)
    except Exception as e:
        app_logger.error(f"api_financial_alignment | {e}")
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/metrics/sentiment", response_model=APIResponse, tags=["ESG Metrics"])
async def api_sentiment_correlation(body: MetricsRequest):
    """Sentiment correlation — ESG language vs quantitative performance."""
    try:
        result = sentiment_correlation(body.data)
        return APIResponse(success=True,
            message=f"Sentiment score: {result['score']:.4f} Grade: {result['grade']}",
            data=result)
    except Exception as e:
        app_logger.error(f"api_sentiment_correlation | {e}")
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/metrics/greenwashing", response_model=APIResponse, tags=["ESG Metrics"])
async def api_greenwashing_score(body: MetricsRequest):
    """Greenwashing detector — marketing narrative vs measurable performance."""
    try:
        result = greenwashing_score(body.data)
        return APIResponse(success=True,
            message=f"Greenwashing score: {result['score']:.4f} Grade: {result['grade']}",
            data=result)
    except Exception as e:
        app_logger.error(f"api_greenwashing_score | {e}")
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/metrics/cross", response_model=APIResponse, tags=["ESG Metrics"])
async def api_cross_verification(body: MetricsRequest):
    """Cross-verification — internal data contradiction detection."""
    try:
        result = cross_verification(body.data)
        return APIResponse(success=True,
            message=f"Cross-verification: {result['score']:.4f} Grade: {result['grade']}",
            data=result)
    except Exception as e:
        app_logger.error(f"api_cross_verification | {e}")
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/metrics/full/pdf", response_model=APIResponse, tags=["ESG Metrics"])
async def api_full_pipeline_pdf(file: UploadFile = File(...)):
    """
    Complete end-to-end pipeline:
    PDF → extract → clean → proxy → all six metrics → fraud score.
    """
    tmp_path = _save_upload(file)
    try:
        raw      = extract_text(tmp_path)
        esg      = extract_esg_attributes(raw["full_text"])
        cleaned  = clean_esg_data(esg)
        proxied  = handle_missing_data(cleaned)
        scores   = fraud_score(proxied)
        return APIResponse(
            success=True,
            message=(
                f"Full pipeline complete — "
                f"Fraud score: {scores['score']:.4f} Grade: {scores['grade']}"
            ),
            data={
                "fraud_score":        scores,
                "carbon_consistency": carbon_consistency(proxied),
                "financial_alignment": financial_alignment(proxied),
                "sentiment_correlation": sentiment_correlation(proxied),
                "greenwashing_score": greenwashing_score(proxied),
                "cross_verification": cross_verification(proxied),
            },
        )
    except Exception as e:
        app_logger.error(f"api_full_pipeline_pdf | {e}")
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        os.unlink(tmp_path)
from pipeline.pipeline import process_report
from services.aggregator import aggregate_results


# ── /analyze — full pipeline endpoint ────────────────────────────────────────

import asyncio
from concurrent.futures import ThreadPoolExecutor
 
# Single shared executor — reused across requests, not recreated each time
_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pipeline")
 
 
@router.post("/analyze", response_model=APIResponse, tags=["Analysis"])
async def api_analyze(file: UploadFile = File(...)):
    """
    Full ESG fraud detection pipeline.
 
    Runs process_report() in a thread pool so the FastAPI event loop
    is never blocked — this is the fix for the 90% hang.
    """
    tmp_path = _save_upload(file)
    try:
        # Run the synchronous pipeline in a thread pool.
        # This is the critical fix: process_report() contains CPU-bound
        # PDF parsing that would block the event loop if called directly.
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(_EXECUTOR, process_report, tmp_path)
 
        summary = result.get("result_summary", {})
        final_risk = summary.get("final_risk", "Unknown")
        risk_score = summary.get("risk_score", 0.0)
        status = summary.get("status", "unknown")
 
        return APIResponse(
            success=status in ("success", "partial"),
            message=(
                f"Pipeline {status} — "
                f"Final risk: {final_risk} | "
                f"Score: {risk_score:.4f} | "
                f"Grade: {summary.get('grade', 'N/A')} | "
                f"ESG fields: {summary.get('esg_fields_found', 0)}/"
                f"{summary.get('esg_fields_total', 17)} | "
                f"Time: {summary.get('total_seconds', 0.0):.2f}s"
            ),
            data=result,
        )
    except Exception as e:
        app_logger.error(f"api_analyze | {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


@router.post("/analyze/aggregate", response_model=APIResponse, tags=["Analysis"])
async def api_aggregate(body: MetricsRequest):
    """
    Aggregate pre-computed metric results into a final risk verdict.

    Use this when you have already run /metrics/fraud and the individual
    metric endpoints and want to aggregate without re-running the pipeline.
    Pass the combined metrics dict as the request body.
    """
    try:
        result = aggregate_results(body.data)
        return APIResponse(
            success=True,
            message=(
                f"Aggregation complete — "
                f"Final risk: {result['final_risk']} | "
                f"Score: {result['risk_score']:.4f} | "
                f"Confidence: {result['confidence']*100:.0f}%"
            ),
            data=result,
        )
    except Exception as e:
        app_logger.error(f"api_aggregate | {e}")
        raise HTTPException(status_code=422, detail=str(e))