"""
ESG Full Processing Pipeline — ESG Fraud Detection System
---------------------------------------------------------
Orchestrates the complete flow:

  PDF → Extract → Clean → Proxy → Metrics → Aggregate

Single entry point: process_report(pdf_path)

Each stage is isolated — a failure in one stage is caught, logged,
and surfaced in the output without crashing the pipeline.
"""

import os
import time
from typing import Any

from utils.logger import app_logger
from services.pdf_extractor    import extract_text, extract_pages, extract_tables
from services.esg_extractor    import extract_esg_attributes
from services.data_cleaner     import clean_esg_data
from services.proxy_handler    import handle_missing_data
from services.metrics          import (
    fraud_score,
    carbon_consistency,
    financial_alignment,
    sentiment_correlation,
    greenwashing_score,
    cross_verification,
)
from services.aggregator       import aggregate_results

# ---------------------------------------------------------------------------
# Stage helpers
# ---------------------------------------------------------------------------

def _stage(name: str, fn, *args, **kwargs) -> tuple[Any, float, str]:
    """
    Run a single pipeline stage, capturing timing and any error.

    Returns:
        (result, elapsed_seconds, error_message)
        result is None when an error occurs.
    """
    t0 = time.perf_counter()
    try:
        result = fn(*args, **kwargs)
        elapsed = time.perf_counter() - t0
        app_logger.info(f"pipeline | {name} | OK | {elapsed:.3f}s")
        return result, elapsed, ""
    except Exception as exc:
        elapsed = time.perf_counter() - t0
        app_logger.error(f"pipeline | {name} | FAILED | {elapsed:.3f}s | {exc}")
        return None, elapsed, str(exc)


def _stage_timings() -> dict:
    return {
        "extraction":    0.0,
        "esg_extract":   0.0,
        "cleaning":      0.0,
        "proxy":         0.0,
        "metrics":       0.0,
        "aggregation":   0.0,
        "total":         0.0,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def process_report(pdf_path: str) -> dict[str, Any]:
    """
    Run the complete ESG fraud detection pipeline on a PDF file.

    Flow:
        1. PDF text + table extraction       (pdf_extractor)
        2. ESG attribute extraction          (esg_extractor)
        3. Data cleaning & normalization     (data_cleaner)
        4. Missing data proxy handling       (proxy_handler)
        5. Six metric engines                (metrics)
        6. Risk aggregation                  (aggregator)

    Args:
        pdf_path: Absolute or relative path to the PDF report.

    Returns:
        {
            "status"    : "success" | "partial" | "failed",
            "pdf_path"  : str,
            "stages"    : { stage_name: { "ok": bool, "elapsed": float,
                                          "error": str } },
            "timings"   : { stage_name: float },

            # Stage outputs (None if stage failed)
            "extraction"  : { "full_text": str, "pages": [...], "tables": [...] },
            "esg_data"    : { raw ESG attributes },
            "cleaned_data": { cleaned + normalized attributes },
            "proxy_data"  : { proxy-filled attributes + risk signals },
            "metrics"     : {
                "fraud_score"         : {...},
                "carbon_consistency"  : {...},
                "financial_alignment" : {...},
                "sentiment_correlation": {...},
                "greenwashing_score"  : {...},
                "cross_verification"  : {...},
            },
            "aggregation" : {
                "final_risk"   : "Green" | "Yellow" | "Red",
                "risk_score"   : float,
                "confidence"   : float,
                "override"     : bool,
                "override_reasons": [...],
                "summary"      : {...},
            },
        }
    """
    pipeline_start = time.perf_counter()
    app_logger.info(f"process_report | starting | path={pdf_path}")

    output: dict[str, Any] = {
        "status":       "failed",
        "pdf_path":     pdf_path,
        "stages":       {},
        "timings":      _stage_timings(),
        "extraction":   None,
        "esg_data":     None,
        "cleaned_data": None,
        "proxy_data":   None,
        "metrics":      None,
        "aggregation":  None,
    }

    def _record(stage: str, ok: bool, elapsed: float, error: str = "") -> None:
        output["stages"][stage]    = {"ok": ok, "elapsed": round(elapsed, 3), "error": error}
        output["timings"][stage]   = round(elapsed, 3)

    # ── Stage 1: PDF extraction ───────────────────────────────────────────
    if not os.path.exists(pdf_path):
        output["stages"]["extraction"] = {
            "ok": False, "elapsed": 0.0,
            "error": f"File not found: {pdf_path}"
        }
        return output

    text_result, t1, e1 = _stage("extraction:text",   extract_text,   pdf_path)
    page_result, t2, e2 = _stage("extraction:pages",  extract_pages,  pdf_path)
    table_result, t3, e3 = _stage("extraction:tables", extract_tables, pdf_path)

    extraction_elapsed = t1 + t2 + t3
    if text_result is None:
        _record("extraction", False, extraction_elapsed, e1)
        return output   # Cannot continue without text

    output["extraction"] = {
        "full_text": text_result.get("full_text", ""),
        "pages":     page_result.get("pages", []) if page_result else [],
        "tables":    table_result.get("tables", []) if table_result else [],
        "page_count": len(page_result.get("pages", [])) if page_result else 0,
        "table_count": len(table_result.get("tables", [])) if table_result else 0,
        "char_count":  len(text_result.get("full_text", "")),
    }
    _record("extraction", True, extraction_elapsed)

    full_text = text_result.get("full_text", "")

    # ── Stage 2: ESG attribute extraction ────────────────────────────────
    esg_result, t_esg, e_esg = _stage(
        "esg_extract", extract_esg_attributes, full_text
    )
    if esg_result is None:
        _record("esg_extract", False, t_esg, e_esg)
        return output

    output["esg_data"] = esg_result
    _record("esg_extract", True, t_esg)

    # Attach extraction summary to output for transparency
    extraction_summary = esg_result.get("extraction_summary", {})

    # ── Stage 3: Cleaning & normalization ─────────────────────────────────
    cleaned_result, t_clean, e_clean = _stage(
        "cleaning", clean_esg_data, esg_result
    )
    if cleaned_result is None:
        _record("cleaning", False, t_clean, e_clean)
        # Use raw esg_data as fallback for downstream stages
        cleaned_result = esg_result
        output["cleaned_data"] = esg_result
        _record("cleaning", False, t_clean, e_clean)
    else:
        output["cleaned_data"] = cleaned_result
        _record("cleaning", True, t_clean)

    # ── Stage 4: Proxy handling ───────────────────────────────────────────
    proxy_result, t_proxy, e_proxy = _stage(
        "proxy", handle_missing_data, cleaned_result
    )
    if proxy_result is None:
        _record("proxy", False, t_proxy, e_proxy)
        proxy_result = cleaned_result
        output["proxy_data"] = cleaned_result
    else:
        output["proxy_data"] = proxy_result
        _record("proxy", True, t_proxy)

    # ── Stage 5: Metrics calculation ──────────────────────────────────────
    metrics_output: dict[str, Any] = {}
    metrics_errors: list[str] = []

    metric_fns = [
        ("fraud_score",          fraud_score),
        ("carbon_consistency",   carbon_consistency),
        ("financial_alignment",  financial_alignment),
        ("sentiment_correlation", sentiment_correlation),
        ("greenwashing_score",   greenwashing_score),
        ("cross_verification",   cross_verification),
    ]

    metrics_start = time.perf_counter()
    for metric_name, metric_fn in metric_fns:
        res, t_m, e_m = _stage(f"metrics:{metric_name}", metric_fn, proxy_result)
        if res is None:
            metrics_errors.append(f"{metric_name}: {e_m}")
            # Insert a neutral placeholder so aggregation can still run
            metrics_output[metric_name] = {
                "score": 0.5, "grade": "C",
                "explanation": f"Engine failed: {e_m}",
                "factors_used": [], "confidence": 0.0, "data_gaps": [],
            }
        else:
            metrics_output[metric_name] = res

    # Pass non-disclosure risks into metrics dict for aggregator
    metrics_output["non_disclosure_risks"] = proxy_result.get(
        "non_disclosure_risks", []
    )
    metrics_output["proxy_summary"] = proxy_result.get("proxy_summary", {})

    metrics_elapsed = time.perf_counter() - metrics_start
    if metrics_errors:
        _record("metrics", False, metrics_elapsed,
                f"Partial failures: {'; '.join(metrics_errors)}")
    else:
        _record("metrics", True, metrics_elapsed)

    output["metrics"] = metrics_output

    # ── Stage 6: Aggregation ──────────────────────────────────────────────
    agg_result, t_agg, e_agg = _stage(
        "aggregation", aggregate_results, metrics_output
    )
    if agg_result is None:
        _record("aggregation", False, t_agg, e_agg)
        output["aggregation"] = {
            "final_risk": "Yellow",
            "risk_score": 0.5,
            "confidence": 0.0,
            "override": False,
            "override_reasons": [f"Aggregation failed: {e_agg}"],
            "summary": {},
        }
    else:
        output["aggregation"] = agg_result
        _record("aggregation", True, t_agg)

    # ── Final status ──────────────────────────────────────────────────────
    total_elapsed = time.perf_counter() - pipeline_start
    output["timings"]["total"] = round(total_elapsed, 3)

    failed_stages = [s for s, v in output["stages"].items() if not v["ok"]]
    if not failed_stages:
        output["status"] = "success"
    elif "extraction" not in failed_stages and "esg_extract" not in failed_stages:
        output["status"] = "partial"
    else:
        output["status"] = "failed"

    # Attach top-level summary for quick API consumption
    agg = output["aggregation"] or {}
    output["result_summary"] = {
        "final_risk":   agg.get("final_risk", "Yellow"),
        "risk_score":   agg.get("risk_score", 0.5),
        "grade":        (output["metrics"] or {}).get("fraud_score", {}).get("grade", "N/A"),
        "confidence":   agg.get("confidence", 0.0),
        "override":     agg.get("override", False),
        "status":       output["status"],
        "total_seconds": total_elapsed,
        "esg_fields_found": extraction_summary.get("found", 0),
        "esg_fields_total": extraction_summary.get("total_fields", 17),
    }

    app_logger.info(
        f"process_report | complete | "
        f"status={output['status']} "
        f"risk={agg.get('final_risk', 'N/A')} "
        f"score={agg.get('risk_score', 0.0):.4f} "
        f"elapsed={total_elapsed:.3f}s"
    )
    return output