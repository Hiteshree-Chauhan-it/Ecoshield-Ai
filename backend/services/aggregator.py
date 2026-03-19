"""
ESG Risk Aggregator — ESG Fraud Detection System
-------------------------------------------------
Combines the six metric engine outputs into a single final risk decision.

Final risk levels:
  Green  : Low risk — disclosures are credible and internally consistent
  Yellow : Moderate risk — concerns present but not conclusive
  Red    : High risk — material misreporting or greenwashing signals

Decision logic:
  1. Weighted aggregation of the five primary metric scores
  2. Hard override rules (any single critical signal forces Red)
  3. Confidence-adjusted thresholds (low-quality data widens Yellow band)
  4. Fully explainable — every factor is traceable

Public API:
    aggregate_results(metrics: dict) -> dict
"""

from typing import Any
from utils.logger import app_logger

# ---------------------------------------------------------------------------
# Risk thresholds
# ---------------------------------------------------------------------------

# Primary thresholds — base case with sufficient data confidence
_THRESHOLD_RED:    float = 0.60   # score ≥ this → Red
_THRESHOLD_YELLOW: float = 0.35   # score ≥ this → Yellow; below → Green

# When confidence is low (< 0.50) the thresholds tighten:
# uncertainty alone warrants Yellow, and Red is reached more easily
_THRESHOLD_RED_LOW_CONF:    float = 0.50
_THRESHOLD_YELLOW_LOW_CONF: float = 0.25

# Hard override: if any individual engine score exceeds this → force Red
_HARD_OVERRIDE_THRESHOLD: float = 0.80

# Minimum confidence below which the result is always at least Yellow
_MIN_CONFIDENCE_FOR_GREEN: float = 0.50

# ---------------------------------------------------------------------------
# Aggregation weights
# Greenwashing and carbon carry the most weight — they are the most
# directly relevant to ESG fraud detection.
# ---------------------------------------------------------------------------

_WEIGHTS: dict[str, float] = {
    "fraud_score":        0.35,   # master score — already a weighted aggregate
    "greenwashing_score": 0.25,   # most direct fraud signal
    "carbon_consistency": 0.15,   # quantitative cross-check
    "financial_alignment": 0.15,  # financial reality check
    "cross_verification": 0.10,   # internal contradiction detection
    # sentiment_correlation is used as a modulator, not a primary weight
}

# ---------------------------------------------------------------------------
# Grade → numeric score mapping (for engines that return a grade string)
# ---------------------------------------------------------------------------

_GRADE_TO_SCORE: dict[str, float] = {
    "A": 0.10,
    "B": 0.30,
    "C": 0.50,
    "D": 0.68,
    "F": 0.88,
}

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def _safe_score(metrics: dict[str, Any], key: str) -> tuple[float, float]:
    """
    Safely extract (score, confidence) from a metric result dict.

    Returns (0.5, 0.0) when the key is missing — neutral score, zero
    confidence, so missing engines contribute uncertainty rather than
    a false low-risk reading.
    """
    result = metrics.get(key)
    if not isinstance(result, dict):
        return 0.5, 0.0
    raw_score = result.get("score")
    confidence = result.get("confidence", 0.0)
    if raw_score is None:
        # Try converting grade to score as fallback
        grade = result.get("grade", "C")
        raw_score = _GRADE_TO_SCORE.get(grade, 0.50)
    try:
        return _clamp(float(raw_score)), _clamp(float(confidence))
    except (TypeError, ValueError):
        return 0.5, 0.0


def _risk_label(score: float, confidence: float) -> str:
    """
    Map aggregated score and confidence to a risk label.

    Low confidence widens the Yellow band and lowers the Red threshold
    because uncertainty itself is a risk factor.
    """
    if confidence < _MIN_CONFIDENCE_FOR_GREEN and score < _THRESHOLD_YELLOW:
        return "Yellow"   # Cannot award Green on low-quality data

    if confidence < _MIN_CONFIDENCE_FOR_GREEN:
        red_threshold    = _THRESHOLD_RED_LOW_CONF
        yellow_threshold = _THRESHOLD_YELLOW_LOW_CONF
    else:
        red_threshold    = _THRESHOLD_RED
        yellow_threshold = _THRESHOLD_YELLOW

    if score >= red_threshold:
        return "Red"
    if score >= yellow_threshold:
        return "Yellow"
    return "Green"


def _check_hard_overrides(
    metrics: dict[str, Any],
    component_scores: dict[str, float],
) -> tuple[bool, list[str]]:
    """
    Check hard override conditions that force a Red result regardless of
    the weighted aggregate.

    Override conditions:
      1. Any single engine score ≥ _HARD_OVERRIDE_THRESHOLD
      2. fraud_score.grade == "F"
      3. Three or more engines return Grade D or worse
      4. Any CRITICAL non-disclosure risk signal is present in the data
         (surfaced through proxy_summary or non_disclosure_risks)

    Returns:
        (override_triggered: bool, reasons: list[str])
    """
    reasons: list[str] = []

    # Condition 1: any single engine critically high
    for engine, score in component_scores.items():
        if score >= _HARD_OVERRIDE_THRESHOLD:
            reasons.append(
                f"{engine} score {score:.4f} ≥ hard override threshold "
                f"({_HARD_OVERRIDE_THRESHOLD})"
            )

    # Condition 2: fraud grade F
    fraud_result = metrics.get("fraud_score", {})
    if isinstance(fraud_result, dict) and fraud_result.get("grade") == "F":
        reasons.append(
            "fraud_score grade is F — master risk assessment indicates "
            "high misreporting probability"
        )

    # Condition 3: three or more engines at D or worse
    bad_grades = []
    for engine in ["carbon_consistency", "financial_alignment",
                   "greenwashing_score", "cross_verification",
                   "sentiment_correlation"]:
        result = metrics.get(engine, {})
        if isinstance(result, dict):
            grade = result.get("grade", "")
            if grade in ("D", "F"):
                bad_grades.append(f"{engine}={grade}")

    if len(bad_grades) >= 3:
        reasons.append(
            f"Three or more engines at Grade D/F: {', '.join(bad_grades)}"
        )

    # Condition 4: CRITICAL non-disclosure from proxy_handler output
    # The metrics dict may carry non_disclosure_risks if aggregated from
    # the full pipeline output dict
    non_disc = metrics.get("non_disclosure_risks", [])
    critical_disclosures = [
        r for r in non_disc
        if isinstance(r, dict) and r.get("risk_level") == "CRITICAL"
    ]
    if critical_disclosures:
        field_names = [r.get("field", "unknown") for r in critical_disclosures]
        reasons.append(
            f"CRITICAL non-disclosure signals present: {field_names}"
        )

    return bool(reasons), reasons


def _build_component_summary(
    metrics: dict[str, Any],
    component_scores: dict[str, float],
    component_confidences: dict[str, float],
) -> list[dict[str, Any]]:
    """
    Build a per-engine summary row for the final output.
    """
    rows = []
    for engine in [
        "fraud_score", "carbon_consistency", "financial_alignment",
        "greenwashing_score", "cross_verification", "sentiment_correlation",
    ]:
        result = metrics.get(engine, {})
        score = component_scores.get(engine, 0.5)
        conf  = component_confidences.get(engine, 0.0)
        grade = result.get("grade", "N/A") if isinstance(result, dict) else "N/A"
        weight = _WEIGHTS.get(engine, 0.0)
        expl   = ""
        if isinstance(result, dict):
            expl = result.get("explanation", "")[:300]

        rows.append({
            "engine":      engine,
            "score":       round(score, 4),
            "grade":       grade,
            "confidence":  round(conf, 4),
            "weight":      weight,
            "contribution": round(score * weight, 4),
            "explanation": expl,
        })
    return rows


def _data_quality_summary(metrics: dict[str, Any]) -> dict[str, Any]:
    """
    Extract data quality indicators from the fraud_score factors_used list.
    These are attached to the aggregated output for transparency.
    """
    fraud_result = metrics.get("fraud_score", {})
    if not isinstance(fraud_result, dict):
        return {}

    factors = fraud_result.get("factors_used", [])
    quality_factor = next(
        (f for f in factors if isinstance(f, dict)
         and f.get("name") == "data_quality_floor"),
        None,
    )
    if not quality_factor:
        return {}

    return {
        "note":    quality_factor.get("note", ""),
        "floor":   quality_factor.get("value", "N/A"),
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def aggregate_results(metrics: dict[str, Any]) -> dict[str, Any]:
    """
    Aggregate all metric engine outputs into a final ESG risk decision.

    Args:
        metrics: Dict containing results from all six metric engines plus
                 optionally non_disclosure_risks and proxy_summary.
                 Expected keys:
                   - fraud_score
                   - carbon_consistency
                   - financial_alignment
                   - greenwashing_score
                   - cross_verification
                   - sentiment_correlation
                 Optional:
                   - non_disclosure_risks (from proxy_handler)
                   - proxy_summary        (from proxy_handler)

    Returns:
        {
            "final_risk"   : "Green" | "Yellow" | "Red",
            "risk_score"   : float  (0.0–1.0),
            "confidence"   : float  (0.0–1.0),
            "override"     : bool,
            "override_reasons": list[str],
            "summary"      : {
                "decision_basis"   : str,
                "weighted_score"   : float,
                "sentiment_modulator": float,
                "components"       : list[per-engine rows],
                "data_quality"     : dict,
                "risk_breakdown"   : dict,
                "recommendations"  : list[str]
            }
        }
    """
    app_logger.info("aggregate_results | starting aggregation")

    # ── Step 1: Extract scores and confidences ────────────────────────────
    component_scores:      dict[str, float] = {}
    component_confidences: dict[str, float] = {}

    for engine in [
        "fraud_score", "carbon_consistency", "financial_alignment",
        "greenwashing_score", "cross_verification", "sentiment_correlation",
    ]:
        score, conf = _safe_score(metrics, engine)
        component_scores[engine]      = score
        component_confidences[engine] = conf

    # ── Step 2: Weighted aggregation ──────────────────────────────────────
    weighted_total = 0.0
    weight_sum     = 0.0

    for engine, weight in _WEIGHTS.items():
        score = component_scores.get(engine, 0.5)
        conf  = component_confidences.get(engine, 0.0)

        # Low-confidence engine scores are partially discounted
        # so they do not dominate the aggregate
        effective_weight = weight * (0.70 + 0.30 * conf)
        weighted_total  += score * effective_weight
        weight_sum      += effective_weight

    raw_weighted = weighted_total / max(weight_sum, 1e-9)

    # Sentiment correlation acts as a ±5% modulator (not a full weight)
    sentiment_score = component_scores.get("sentiment_correlation", 0.5)
    sentiment_modulator = (sentiment_score - 0.5) * 0.05
    weighted_score = _clamp(raw_weighted + sentiment_modulator)

    # ── Step 3: Average confidence across all engines ─────────────────────
    all_confs = list(component_confidences.values())
    avg_confidence = sum(all_confs) / max(len(all_confs), 1)

    # ── Step 4: Hard override check ───────────────────────────────────────
    override_triggered, override_reasons = _check_hard_overrides(
        metrics, component_scores
    )

    # ── Step 5: Final risk label ──────────────────────────────────────────
    if override_triggered:
        final_risk  = "Red"
        final_score = max(weighted_score, _THRESHOLD_RED)
    else:
        final_risk  = _risk_label(weighted_score, avg_confidence)
        final_score = weighted_score

    # ── Step 6: Build explanation ──────────────────────────────────────────
    risk_colour_explanation = {
        "Green":  (
            "ESG disclosures appear credible and internally consistent. "
            "No material greenwashing or misreporting signals detected."
        ),
        "Yellow": (
            "Moderate ESG risk detected. Some claims lack adequate data "
            "support or contain inconsistencies requiring further review."
        ),
        "Red": (
            "High ESG fraud or greenwashing risk detected. Material "
            "misalignments between claims and measurable data, or critical "
            "non-disclosures that prevent independent verification."
        ),
    }

    decision_basis_parts = [
        f"Weighted aggregate score: {weighted_score:.4f}.",
        f"Sentiment modulator: {sentiment_modulator:+.4f}.",
        f"Average engine confidence: {avg_confidence*100:.0f}%.",
    ]
    if override_triggered:
        decision_basis_parts.append(
            "Hard override applied: " + "; ".join(override_reasons)
        )
    decision_basis_parts.append(risk_colour_explanation[final_risk])
    decision_basis = " ".join(decision_basis_parts)

    # ── Step 7: Risk breakdown by ESG pillar ──────────────────────────────
    risk_breakdown = {
        "Environmental": {
            "primary_engine": "carbon_consistency",
            "score":  component_scores["carbon_consistency"],
            "grade":  metrics.get("carbon_consistency", {}).get("grade", "N/A"),
        },
        "Social": {
            "primary_engine": "sentiment_correlation",
            "score":  component_scores["sentiment_correlation"],
            "grade":  metrics.get("sentiment_correlation", {}).get("grade", "N/A"),
        },
        "Governance": {
            "primary_engine": "cross_verification",
            "score":  component_scores["cross_verification"],
            "grade":  metrics.get("cross_verification", {}).get("grade", "N/A"),
        },
        "Financial": {
            "primary_engine": "financial_alignment",
            "score":  component_scores["financial_alignment"],
            "grade":  metrics.get("financial_alignment", {}).get("grade", "N/A"),
        },
        "Greenwashing": {
            "primary_engine": "greenwashing_score",
            "score":  component_scores["greenwashing_score"],
            "grade":  metrics.get("greenwashing_score", {}).get("grade", "N/A"),
        },
    }

    # ── Step 8: Recommendations ───────────────────────────────────────────
    recommendations = _build_recommendations(
        final_risk, component_scores, metrics, override_reasons
    )

    # ── Step 9: Assemble output ───────────────────────────────────────────
    result = {
        "final_risk":       final_risk,
        "risk_score":       round(final_score, 4),
        "confidence":       round(avg_confidence, 4),
        "override":         override_triggered,
        "override_reasons": override_reasons,
        "summary": {
            "decision_basis":     decision_basis,
            "weighted_score":     round(weighted_score, 4),
            "sentiment_modulator": round(sentiment_modulator, 4),
            "components":         _build_component_summary(
                                      metrics,
                                      component_scores,
                                      component_confidences,
                                  ),
            "data_quality":       _data_quality_summary(metrics),
            "risk_breakdown":     risk_breakdown,
            "recommendations":    recommendations,
        },
    }

    app_logger.info(
        f"aggregate_results | complete | "
        f"final_risk={final_risk} score={final_score:.4f} "
        f"confidence={avg_confidence:.4f} override={override_triggered}"
    )
    return result


def _build_recommendations(
    final_risk: str,
    scores: dict[str, float],
    metrics: dict[str, Any],
    override_reasons: list[str],
) -> list[str]:
    """
    Generate actionable recommendations based on the worst-scoring areas.
    """
    recs: list[str] = []

    if final_risk == "Red":
        recs.append(
            "URGENT: Seek independent third-party verification of all "
            "material ESG claims before making investment decisions."
        )

    if override_reasons:
        recs.append(
            "Hard override triggered — review override reasons in detail: "
            + "; ".join(override_reasons[:2])
        )

    # Engine-specific recommendations for poor scores
    engine_recs = {
        "carbon_consistency": (
            0.50,
            "Request reconciliation of Scope 1, 2, and 3 emission figures "
            "against total GHG disclosure."
        ),
        "financial_alignment": (
            0.45,
            "Request absolute CapEx figures and explicit green CapEx "
            "classification methodology."
        ),
        "greenwashing_score": (
            0.45,
            "Apply enhanced scrutiny to sustainability marketing claims — "
            "verify each claim against disclosed quantitative data."
        ),
        "cross_verification": (
            0.45,
            "Request clarification on internally inconsistent data points "
            "identified during cross-verification."
        ),
        "sentiment_correlation": (
            0.45,
            "Review positive ESG claims against actual performance metrics — "
            "significant narrative-data gaps were detected."
        ),
    }

    for engine, (threshold, rec) in engine_recs.items():
        if scores.get(engine, 0.0) >= threshold:
            recs.append(rec)

    # Non-disclosure specific
    non_disc = metrics.get("non_disclosure_risks", [])
    critical_fields = [
        r.get("field") for r in non_disc
        if isinstance(r, dict) and r.get("risk_level") == "CRITICAL"
    ]
    if critical_fields:
        recs.append(
            f"Request disclosure of critical fields: {critical_fields}. "
            f"Non-disclosure of these fields prevents independent ESG assessment."
        )

    if final_risk == "Green":
        recs.append(
            "Disclosures appear credible. Continue standard monitoring "
            "and re-evaluate at next reporting cycle."
        )

    return recs[:8]   # cap to 8 recommendations for readability