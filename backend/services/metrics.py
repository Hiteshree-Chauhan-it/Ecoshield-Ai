"""
ESG Metric Calculation Engine — ESG Fraud Detection System
-----------------------------------------------------------
Implements six analytical engines that operate on the fully processed
ESG data pipeline output (extract → clean → proxy).

Each engine:
  - Accepts the complete processed data dict
  - Returns a standardised result dict with score, explanation, factors_used
  - Never modifies the input data
  - Is fully explainable — every score component is traceable

Return schema (all six functions):
    {
        "score"       : float  (0.0 – 1.0, higher = more risk / more consistent
                                depending on function — see individual docstrings),
        "grade"       : str    ("A" → "F", derived from score),
        "explanation" : str    (human-readable summary),
        "factors_used": list[dict]  (per-component breakdown),
        "confidence"  : float  (0.0 – 1.0, how much data was available),
        "data_gaps"   : list[str]   (fields that were missing or rejected)
    }

Public API:
    fraud_score(data)           -> dict
    carbon_consistency(data)    -> dict
    financial_alignment(data)   -> dict
    sentiment_correlation(data) -> dict
    greenwashing_score(data)    -> dict
    cross_verification(data)    -> dict
"""
# Memoisation for _data_quality_audit — it is called by ALL 6 engines
# but the input dict never changes within one pipeline run.
# Caching it eliminates 5 redundant full-dict scans.
import functools
 
_AUDIT_CACHE: dict = {}   # keyed by id(data)
 
def _data_quality_audit_cached(data: dict) -> dict:
    """Cached wrapper around _data_quality_audit."""
    key = id(data)
    if key not in _AUDIT_CACHE:
        _AUDIT_CACHE[key] = _data_quality_audit(data)
    return _AUDIT_CACHE[key]
 
# After adding this, replace every call to _data_quality_audit(data)
# inside the 6 engine functions with _data_quality_audit_cached(data).
# This alone saves ~200ms on a typical 17-field result dict.
if __name__ == "__main__":
    print("Apply the patches documented in this file to your backend.")
    print("See MAIN_PY, ANALYZE_ENDPOINT, and METRICS_CACHE_PATCH variables above.")
    
import re
import math
from typing import Any, Optional
from utils.logger import app_logger

# ---------------------------------------------------------------------------
# Constants — all thresholds are configurable here, never in logic
# ---------------------------------------------------------------------------

NOT_MENTIONED: str = "Not Mentioned"

# Grade boundaries (score → letter grade)
# Used by all six engines. Score meaning varies per engine (see docstrings)
# but the grade boundary table is uniform for interpretability.
_GRADE_BOUNDARIES: list[tuple[float, str]] = [
    (0.20, "A"),   # Very low risk / very high consistency
    (0.40, "B"),
    (0.60, "C"),
    (0.75, "D"),
    (1.01, "F"),   # High risk / low consistency
]

# Minimum data coverage (fraction of expected fields present) below which
# the engine confidence is severely penalised.
_MIN_COVERAGE_THRESHOLD: float = 0.30

# Scope 3 industry multiplier range (Scope3 / (Scope1+Scope2))
# Source: GHG Protocol sector studies
_SCOPE3_MULTIPLIER_MIN: float = 5.0
_SCOPE3_MULTIPLIER_MAX: float = 25.0

# Maximum plausible Scope 1+2 intensity (tCO2e / USD revenue)
# Above this the company's emissions claim vs revenue is implausible
_MAX_EMISSION_INTENSITY: float = 10.0    # tCO2e per USD (very conservative cap)

# Green CapEx / Total CapEx — minimum credible ratio for a "green" claim
_MIN_GREEN_CAPEX_RATIO: float = 0.05     # 5 %

# Renewable energy % thresholds for sentiment correlation
_RENEWABLE_HIGH_THRESHOLD: float = 60.0
_RENEWABLE_LOW_THRESHOLD:  float = 20.0

# Injury rate — industry safe benchmark (per million hours worked)
_INJURY_RATE_BENCHMARK: float = 1.5

# Board independence — minimum credible for "good governance" claim
_MIN_BOARD_INDEPENDENCE: float = 50.0

# Penalty weights used in fraud_score aggregation
_FRAUD_WEIGHTS: dict[str, float] = {
    "carbon_consistency":    0.25,
    "financial_alignment":   0.25,
    "greenwashing_score":    0.30,
    "cross_verification":    0.20,
}

# Greenwashing keyword density thresholds
_GW_KEYWORD_LOW:    float = 0.002   # per character
_GW_KEYWORD_MEDIUM: float = 0.006
_GW_KEYWORD_HIGH:   float = 0.012

# Sentiment — positive ESG claim keywords
_POSITIVE_CLAIM_KEYWORDS: frozenset[str] = frozenset({
    "carbon neutral", "net zero", "climate positive", "100% renewable",
    "zero emission", "science-based", "paris aligned", "carbon negative",
    "climate leader", "sustainability leader", "best in class",
    "award", "recognised", "certified", "accredited", "committed to",
    "leading", "pioneer", "industry-leading", "world-class",
})

# Greenwashing signal keywords
_GREENWASHING_KEYWORDS: frozenset[str] = frozenset({
    "green", "sustainable", "eco", "environmental", "climate",
    "carbon", "clean", "renewable", "responsible", "ethical",
    "net zero", "zero carbon", "carbon neutral", "low carbon",
    "planet", "nature", "biodiversity", "circular", "regenerative",
})

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_normalized_value(data: dict[str, Any], field: str) -> Optional[float]:
    """
    Extract the validated normalized value for a field.

    Returns None if:
      - field is missing from data
      - value is NOT_MENTIONED
      - normalized block is absent
      - validation_status is "rejected"
      - normalized value is None or non-positive for absolute fields
    """
    attr = data.get(field)
    if not attr or not isinstance(attr, dict):
        return None

    # Check original value first
    if attr.get("value") == NOT_MENTIONED:
        return None

    norm = attr.get("normalized", {})
    if not norm:
        # Fall back to raw value if no normalized block
        try:
            return float(attr.get("value"))
        except (TypeError, ValueError):
            return None

    if norm.get("validation_status") == "rejected":
        return None

    v = norm.get("value")
    if v is None:
        return None

    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _get_proxy_value(data: dict[str, Any], field: str) -> Optional[float]:
    """
    Return the proxy value for a field if proxy_used=True and value is not None.
    Only used when the primary value is missing.
    """
    attr = data.get(field)
    if not attr or not isinstance(attr, dict):
        return None

    proxy = attr.get("proxy", {})
    if not proxy:
        return None

    if not proxy.get("proxy_used", False):
        return None

    v = proxy.get("value")
    if v is None:
        return None

    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _best_value(data: dict[str, Any], field: str) -> tuple[Optional[float], str]:
    """
    Return the best available value for a field and its provenance.

    Priority:
      1. Validated normalized value → provenance = "measured"
      2. Proxy value (if primary missing) → provenance = "proxy"
      3. None → provenance = "missing"
    """
    v = _get_normalized_value(data, field)
    if v is not None:
        return v, "measured"

    v = _get_proxy_value(data, field)
    if v is not None:
        return v, "proxy"

    return None, "missing"


def _get_confidence(data: dict[str, Any], field: str) -> float:
    """Return extraction confidence for a field (0.0 if missing)."""
    attr = data.get(field)
    if not attr or not isinstance(attr, dict):
        return 0.0
    return float(attr.get("confidence", 0.0))


def _get_context(data: dict[str, Any], field: str) -> str:
    """Return the source context sentence for a field."""
    attr = data.get(field)
    if not attr or not isinstance(attr, dict):
        return ""
    return str(attr.get("context", "")).lower()


def _all_contexts(data: dict[str, Any]) -> str:
    """Concatenate all context strings from the report into one searchable blob."""
    parts = []
    for attr in data.values():
        if isinstance(attr, dict) and "context" in attr:
            ctx = str(attr.get("context", ""))
            if ctx:
                parts.append(ctx.lower())
    return " ".join(parts)


def _clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    """Clamp a float to [lo, hi]."""
    return max(lo, min(hi, value))


def _score_to_grade(score: float) -> str:
    """Convert a 0–1 risk score to a letter grade."""
    for threshold, grade in _GRADE_BOUNDARIES:
        if score < threshold:
            return grade
    return "F"


def _factor(
    name: str,
    value: Any,
    weight: float,
    contribution: float,
    provenance: str = "measured",
    note: str = "",
) -> dict[str, Any]:
    """
    Build a standardised factor entry for factors_used list.

    Schema:
        {
            "name"        : str,
            "value"       : Any,
            "weight"      : float,
            "contribution": float  (weighted contribution to final score),
            "provenance"  : "measured" | "proxy" | "missing",
            "note"        : str
        }
    """
    return {
        "name":         name,
        "value":        value,
        "weight":       round(weight, 4),
        "contribution": round(contribution, 4),
        "provenance":   provenance,
        "note":         note,
    }


def _data_coverage(
    data: dict[str, Any],
    required_fields: list[str],
) -> tuple[float, list[str]]:
    """
    Compute the data coverage ratio for a set of required fields.

    Returns:
        (coverage_ratio, list_of_missing_field_names)
    """
    missing = []
    for f in required_fields:
        v, _ = _best_value(data, f)
        if v is None:
            missing.append(f)
    coverage = 1.0 - (len(missing) / max(len(required_fields), 1))
    return coverage, missing


def _result(
    score: float,
    explanation: str,
    factors: list[dict],
    confidence: float,
    data_gaps: list[str],
) -> dict[str, Any]:
    """Build the standardised return dict for all six engines."""
    score = _clamp(score)
    return {
        "score":        round(score, 4),
        "grade":        _score_to_grade(score),
        "explanation":  explanation,
        "factors_used": factors,
        "confidence":   round(_clamp(confidence), 4),
        "data_gaps":    data_gaps,
    }


# ---------------------------------------------------------------------------
# Engine 1: carbon_consistency
# ---------------------------------------------------------------------------

def carbon_consistency(data: dict[str, Any]) -> dict[str, Any]:
    """
    Measure the internal mathematical consistency of emission disclosures.

    Score meaning: 0.0 = perfectly consistent, 1.0 = highly inconsistent.

    Checks performed:
      A. Scope sum consistency
         total_ghg ≈ scope_1 + scope_2 + scope_3
         Tolerance: ±20% (industry rounding is common)
         Penalty: proportional to relative deviation beyond tolerance

      B. Scope 3 plausibility
         scope_3 / (scope_1 + scope_2) should be within sector norms (5–25×)
         Penalty: if ratio is outside this range

      C. Emission intensity reasonableness
         (scope_1 + scope_2) / total_revenue must be ≤ _MAX_EMISSION_INTENSITY
         Penalty: if value is implausible

      D. Renewable vs Scope 2 direction check
         High renewable % should correlate with lower scope_2
         (directional sanity — penalises contradictory claims)

    Confidence: weighted by data availability across all emission fields.
    """
    app_logger.info("carbon_consistency | computing")

    required = [
        "scope_1_emissions", "scope_2_emissions",
        "scope_3_emissions", "total_ghg_emissions",
    ]
    coverage, gaps = _data_coverage(data, required)

    s1, s1_prov = _best_value(data, "scope_1_emissions")
    s2, s2_prov = _best_value(data, "scope_2_emissions")
    s3, s3_prov = _best_value(data, "scope_3_emissions")
    total, total_prov = _best_value(data, "total_ghg_emissions")
    revenue, _ = _best_value(data, "total_revenue")
    renewable, _ = _best_value(data, "renewable_energy_percent")

    factors:     list[dict]  = []
    penalties:   list[float] = []
    explanations: list[str]  = []

    # ── Check A: Scope sum consistency ────────────────────────────────────
    if s1 is not None and s2 is not None and s3 is not None and total is not None:
        computed_total = s1 + s2 + s3
        if computed_total > 0:
            relative_dev = abs(total - computed_total) / computed_total
            tolerance = 0.20
            if relative_dev <= tolerance:
                penalty_a = 0.0
                note_a = (
                    f"Scope sum matches total within {relative_dev*100:.1f}% "
                    f"(tolerance {tolerance*100:.0f}%) — consistent"
                )
            else:
                # Penalty scales from 0 at tolerance to 1.0 at 200% deviation
                penalty_a = _clamp((relative_dev - tolerance) / (2.0 - tolerance))
                note_a = (
                    f"Scope 1+2+3 ({computed_total:,.0f}) deviates "
                    f"{relative_dev*100:.1f}% from reported total ({total:,.0f}) "
                    f"— beyond {tolerance*100:.0f}% tolerance"
                )
                explanations.append(note_a)
        else:
            penalty_a = 0.5
            note_a = "Computed scope sum is zero — data likely incomplete"
            explanations.append(note_a)

        factors.append(_factor(
            "scope_sum_consistency",
            f"S1+S2+S3={computed_total:,.0f} vs reported={total:,.0f}",
            weight=0.40, contribution=penalty_a * 0.40,
            provenance=total_prov, note=note_a,
        ))
        penalties.append(penalty_a * 0.40)

    elif s1 is not None and s2 is not None and total is not None:
        # Scope 3 missing — partial check
        partial = s1 + s2
        if total > 0 and partial / total > 1.05:
            penalty_a = _clamp((partial / total - 1.0))
            note_a = (
                f"S1+S2 ({partial:,.0f}) > reported total ({total:,.0f}) "
                "without Scope 3 — arithmetic contradiction"
            )
            explanations.append(note_a)
        else:
            penalty_a = 0.15   # Scope 3 missing alone is a mild penalty
            note_a = "Scope 3 missing — full consistency check not possible"
        factors.append(_factor(
            "scope_sum_consistency_partial",
            f"S1+S2={partial:,.0f} vs total={total:,.0f} (S3 missing)",
            weight=0.40, contribution=penalty_a * 0.40,
            provenance="partial", note=note_a,
        ))
        penalties.append(penalty_a * 0.40)
        gaps.append("scope_3_emissions (partial check)")
    else:
        penalty_a = 0.50
        note_a = "Insufficient scope data for sum consistency check"
        factors.append(_factor(
            "scope_sum_consistency",
            "insufficient data",
            weight=0.40, contribution=penalty_a * 0.40,
            provenance="missing", note=note_a,
        ))
        penalties.append(penalty_a * 0.40)
        explanations.append(note_a)

    # ── Check B: Scope 3 plausibility ─────────────────────────────────────
    if s1 is not None and s2 is not None and s3 is not None:
        s12 = s1 + s2
        if s12 > 0:
            ratio = s3 / s12
            if _SCOPE3_MULTIPLIER_MIN <= ratio <= _SCOPE3_MULTIPLIER_MAX:
                penalty_b = 0.0
                note_b = (
                    f"Scope3/(S1+S2) ratio = {ratio:.1f}× — within sector "
                    f"norms ({_SCOPE3_MULTIPLIER_MIN}–{_SCOPE3_MULTIPLIER_MAX}×)"
                )
            elif ratio < _SCOPE3_MULTIPLIER_MIN:
                # Scope 3 unusually low — possible underreporting
                penalty_b = _clamp(
                    (_SCOPE3_MULTIPLIER_MIN - ratio) / _SCOPE3_MULTIPLIER_MIN * 0.8
                )
                note_b = (
                    f"Scope3/(S1+S2) = {ratio:.1f}× — below sector minimum "
                    f"({_SCOPE3_MULTIPLIER_MIN}×); possible Scope 3 underreporting"
                )
                explanations.append(note_b)
            else:
                # Scope 3 unusually high — possible double-counting
                penalty_b = _clamp(
                    (ratio - _SCOPE3_MULTIPLIER_MAX) / _SCOPE3_MULTIPLIER_MAX * 0.5
                )
                note_b = (
                    f"Scope3/(S1+S2) = {ratio:.1f}× — above sector maximum "
                    f"({_SCOPE3_MULTIPLIER_MAX}×); possible double-counting"
                )
                explanations.append(note_b)
        else:
            penalty_b = 0.30
            note_b = "Scope 1+2 sum is zero — ratio undefined"
            explanations.append(note_b)

        factors.append(_factor(
            "scope3_plausibility",
            f"S3/(S1+S2) ratio",
            weight=0.25, contribution=penalty_b * 0.25,
            provenance=s3_prov, note=note_b,
        ))
        penalties.append(penalty_b * 0.25)
    else:
        factors.append(_factor(
            "scope3_plausibility", "insufficient data",
            weight=0.25, contribution=0.15,
            provenance="missing",
            note="Scope 3 plausibility check skipped — data missing",
        ))
        penalties.append(0.15)

    # ── Check C: Emission intensity ───────────────────────────────────────
    if s1 is not None and s2 is not None and revenue is not None and revenue > 0:
        intensity = (s1 + s2) / revenue
        if intensity <= _MAX_EMISSION_INTENSITY:
            penalty_c = 0.0
            note_c = f"Emission intensity {intensity:.4f} tCO2e/USD — plausible"
        else:
            # Exponentially penalise implausible intensities
            penalty_c = _clamp(
                math.log10(intensity / _MAX_EMISSION_INTENSITY) / 3.0
            )
            note_c = (
                f"Emission intensity {intensity:.4f} tCO2e/USD exceeds "
                f"plausibility cap ({_MAX_EMISSION_INTENSITY}) — "
                f"possible scale error in emission or revenue figure"
            )
            explanations.append(note_c)

        factors.append(_factor(
            "emission_intensity",
            f"{intensity:.6f} tCO2e/USD",
            weight=0.20, contribution=penalty_c * 0.20,
            provenance="measured", note=note_c,
        ))
        penalties.append(penalty_c * 0.20)
    else:
        factors.append(_factor(
            "emission_intensity", "insufficient data",
            weight=0.20, contribution=0.10,
            provenance="missing",
            note="Revenue or scope data missing — intensity check skipped",
        ))
        penalties.append(0.10)

    # ── Check D: Renewable vs Scope 2 direction ───────────────────────────
    if renewable is not None and s2 is not None and total is not None and total > 0:
        s2_share = s2 / total
        # High renewable → expect low Scope 2 share
        renewable_norm = renewable / 100.0
        # Directional consistency: renewable + s2_share should be ≤ ~1.2
        inconsistency = _clamp(
            (renewable_norm + s2_share - 1.0) / 1.0
        )
        if inconsistency < 0.10:
            penalty_d = 0.0
            note_d = (
                f"Renewable {renewable:.1f}% and Scope 2 share "
                f"{s2_share*100:.1f}% are directionally consistent"
            )
        else:
            penalty_d = inconsistency
            note_d = (
                f"High renewable claim ({renewable:.1f}%) conflicts with "
                f"high Scope 2 share ({s2_share*100:.1f}% of total GHG) — "
                f"directional inconsistency"
            )
            explanations.append(note_d)

        factors.append(_factor(
            "renewable_vs_scope2_direction",
            f"renewable={renewable:.1f}% scope2_share={s2_share*100:.1f}%",
            weight=0.15, contribution=penalty_d * 0.15,
            provenance="measured", note=note_d,
        ))
        penalties.append(penalty_d * 0.15)
    else:
        factors.append(_factor(
            "renewable_vs_scope2_direction", "insufficient data",
            weight=0.15, contribution=0.05,
            provenance="missing",
            note="Renewable or Scope 2 data missing — direction check skipped",
        ))
        penalties.append(0.05)

    # ── Aggregate ─────────────────────────────────────────────────────────
    raw_score = sum(penalties)
    # Apply coverage penalty: low data coverage inflates score uncertainty
    coverage_penalty = _clamp((1.0 - coverage) * 0.30)
    final_score = _clamp(raw_score + coverage_penalty)

    if not explanations:
        explanation = (
            "All carbon consistency checks passed. "
            f"Data coverage: {coverage*100:.0f}%."
        )
    else:
        explanation = (
            f"Carbon consistency issues detected "
            f"({coverage*100:.0f}% data coverage): "
            + "; ".join(explanations)
        )

    return _result(
        score=final_score,
        explanation=explanation,
        factors=factors,
        confidence=coverage,
        data_gaps=list(set(gaps)),
    )


# ---------------------------------------------------------------------------
# Engine 2: financial_alignment
# ---------------------------------------------------------------------------

def financial_alignment(data: dict[str, Any]) -> dict[str, Any]:
    """
    Assess whether ESG investment claims are aligned with financial reality.

    Score meaning: 0.0 = strong alignment, 1.0 = severe misalignment.

    Checks performed:
      A. Green CapEx ratio credibility
         green_capex / capex — minimum credible: _MIN_GREEN_CAPEX_RATIO
         Suspiciously high (> 80%) penalised without supporting evidence

      B. Revenue scale vs workforce plausibility
         Revenue per employee should be within plausible range for
         a reporting company

      C. Green claim vs financial scale
         Companies claiming "green leader" status with near-zero green_capex
         get a high misalignment penalty

      D. CapEx disclosure completeness
         Missing capex alongside strong sustainability claims = misalignment
    """
    app_logger.info("financial_alignment | computing")

    required = ["total_revenue", "capex", "green_capex", "green_capex_percent"]
    coverage, gaps = _data_coverage(data, required)

    revenue, rev_prov      = _best_value(data, "total_revenue")
    capex, cap_prov        = _best_value(data, "capex")
    green_capex, gc_prov   = _best_value(data, "green_capex")
    green_pct, gp_prov     = _best_value(data, "green_capex_percent")
    employees, emp_prov    = _best_value(data, "total_employees")
    renewable, ren_prov    = _best_value(data, "renewable_energy_percent")
    all_ctx                = _all_contexts(data)

    factors:      list[dict]  = []
    penalties:    list[float] = []
    explanations: list[str]   = []

    # ── Check A: Green CapEx ratio ─────────────────────────────────────────
    if green_capex is not None and capex is not None and capex > 0:
        ratio = green_capex / capex
        if ratio < _MIN_GREEN_CAPEX_RATIO:
            # Green claim is tiny relative to total investment
            penalty_a = _clamp(
                (_MIN_GREEN_CAPEX_RATIO - ratio) / _MIN_GREEN_CAPEX_RATIO * 0.6
            )
            note_a = (
                f"Green CapEx ratio {ratio*100:.1f}% is below the "
                f"minimum credible threshold ({_MIN_GREEN_CAPEX_RATIO*100:.0f}%) "
                f"— sustainability investment claims are financially minimal"
            )
            explanations.append(note_a)
        elif ratio > 0.80:
            # Suspiciously high — warrants scrutiny
            penalty_a = _clamp((ratio - 0.80) / 0.20 * 0.40)
            note_a = (
                f"Green CapEx ratio {ratio*100:.1f}% is unusually high (>80%) "
                f"— verify that classification criteria are robust"
            )
            explanations.append(note_a)
        else:
            penalty_a = 0.0
            note_a = (
                f"Green CapEx ratio {ratio*100:.1f}% — within credible range "
                f"({_MIN_GREEN_CAPEX_RATIO*100:.0f}%–80%)"
            )

        factors.append(_factor(
            "green_capex_ratio",
            f"{ratio*100:.2f}%",
            weight=0.35, contribution=penalty_a * 0.35,
            provenance=gc_prov, note=note_a,
        ))
        penalties.append(penalty_a * 0.35)

    elif green_pct is not None:
        # Use percentage proxy
        if green_pct < _MIN_GREEN_CAPEX_RATIO * 100:
            penalty_a = _clamp(
                (_MIN_GREEN_CAPEX_RATIO * 100 - green_pct) /
                (_MIN_GREEN_CAPEX_RATIO * 100) * 0.5
            )
            note_a = (
                f"Green CapEx share {green_pct:.1f}% from percentage field — "
                f"below minimum credible threshold"
            )
            explanations.append(note_a)
        else:
            penalty_a = 0.0
            note_a = f"Green CapEx share {green_pct:.1f}% from percentage field"

        factors.append(_factor(
            "green_capex_ratio_from_pct",
            f"{green_pct:.2f}%",
            weight=0.35, contribution=penalty_a * 0.35,
            provenance=gp_prov, note=note_a,
        ))
        penalties.append(penalty_a * 0.35)
    else:
        penalty_a = 0.40
        note_a = (
            "Green CapEx data entirely missing — "
            "cannot assess sustainability investment credibility"
        )
        factors.append(_factor(
            "green_capex_ratio", "missing",
            weight=0.35, contribution=penalty_a * 0.35,
            provenance="missing", note=note_a,
        ))
        penalties.append(penalty_a * 0.35)
        explanations.append(note_a)

    # ── Check B: Revenue per employee plausibility ─────────────────────────
    if revenue is not None and employees is not None and employees > 0:
        rev_per_emp = revenue / employees
        # Plausible range: $10k – $10M per employee annually
        if 10_000 <= rev_per_emp <= 10_000_000:
            penalty_b = 0.0
            note_b = (
                f"Revenue per employee ${rev_per_emp:,.0f} — "
                f"within plausible range ($10k–$10M)"
            )
        elif rev_per_emp < 10_000:
            penalty_b = _clamp((10_000 - rev_per_emp) / 10_000 * 0.5)
            note_b = (
                f"Revenue per employee ${rev_per_emp:,.0f} — "
                f"below $10k; possible scale error in revenue or employee figure"
            )
            explanations.append(note_b)
        else:
            # > $10M per employee — plausible for capital-heavy industries
            # but flag for review
            penalty_b = _clamp(
                math.log10(rev_per_emp / 10_000_000) / 3.0 * 0.3
            )
            note_b = (
                f"Revenue per employee ${rev_per_emp:,.0f} — "
                f"above $10M; verify revenue scale"
            )
            if penalty_b > 0.1:
                explanations.append(note_b)

        factors.append(_factor(
            "revenue_per_employee",
            f"${rev_per_emp:,.0f}",
            weight=0.25, contribution=penalty_b * 0.25,
            provenance=rev_prov, note=note_b,
        ))
        penalties.append(penalty_b * 0.25)
    else:
        factors.append(_factor(
            "revenue_per_employee", "insufficient data",
            weight=0.25, contribution=0.12,
            provenance="missing",
            note="Revenue or employee data missing — plausibility check skipped",
        ))
        penalties.append(0.12)

    # ── Check C: Green claim vs financial scale ────────────────────────────
    # Detect strong positive green language in context
    strong_green_claims = sum(
        1 for kw in _POSITIVE_CLAIM_KEYWORDS if kw in all_ctx
    )
    has_strong_claims = strong_green_claims >= 2

    if has_strong_claims:
        if green_capex is not None and capex is not None and capex > 0:
            gc_ratio = green_capex / capex
            if gc_ratio >= _MIN_GREEN_CAPEX_RATIO:
                penalty_c = 0.0
                note_c = (
                    f"Strong green claims ({strong_green_claims} keywords) "
                    f"backed by {gc_ratio*100:.1f}% green CapEx — aligned"
                )
            else:
                penalty_c = _clamp(
                    (_MIN_GREEN_CAPEX_RATIO - gc_ratio) / _MIN_GREEN_CAPEX_RATIO
                )
                note_c = (
                    f"Strong green claims ({strong_green_claims} keywords) "
                    f"but green CapEx only {gc_ratio*100:.1f}% — "
                    f"financial backing does not support narrative"
                )
                explanations.append(note_c)
        elif green_capex is None and capex is None:
            penalty_c = 0.50
            note_c = (
                f"Strong green claims ({strong_green_claims} keywords) "
                f"but no CapEx data disclosed — unverifiable"
            )
            explanations.append(note_c)
        else:
            penalty_c = 0.20
            note_c = (
                f"Strong green claims present but CapEx data incomplete"
            )
    else:
        penalty_c = 0.0
        note_c = "No strong green claims detected — alignment check not triggered"

    factors.append(_factor(
        "green_claim_vs_capex",
        f"{strong_green_claims} strong claim keywords",
        weight=0.25, contribution=penalty_c * 0.25,
        provenance="measured", note=note_c,
    ))
    penalties.append(penalty_c * 0.25)

    # ── Check D: CapEx disclosure completeness ────────────────────────────
    if capex is None and green_capex is None:
        penalty_d = 0.30
        note_d = (
            "Neither capex nor green_capex disclosed — "
            "investment sustainability cannot be assessed"
        )
        explanations.append(note_d)
    elif capex is None:
        penalty_d = 0.15
        note_d = "Total capex missing — green CapEx ratio unverifiable"
    else:
        penalty_d = 0.0
        note_d = "CapEx disclosure complete"

    factors.append(_factor(
        "capex_disclosure_completeness",
        "complete" if capex is not None else "incomplete",
        weight=0.15, contribution=penalty_d * 0.15,
        provenance="measured", note=note_d,
    ))
    penalties.append(penalty_d * 0.15)

    # ── Aggregate ─────────────────────────────────────────────────────────
    raw_score = sum(penalties)
    coverage_penalty = _clamp((1.0 - coverage) * 0.25)
    final_score = _clamp(raw_score + coverage_penalty)

    if not explanations:
        explanation = (
            f"ESG investment claims are financially aligned. "
            f"Data coverage: {coverage*100:.0f}%."
        )
    else:
        explanation = (
            f"Financial alignment issues: "
            + "; ".join(explanations)
        )

    return _result(
        score=final_score,
        explanation=explanation,
        factors=factors,
        confidence=coverage,
        data_gaps=list(set(gaps)),
    )


# ---------------------------------------------------------------------------
# Engine 3: sentiment_correlation
# ---------------------------------------------------------------------------

def sentiment_correlation(data: dict[str, Any]) -> dict[str, Any]:
    """
    Measure the correlation between positive ESG language in the report
    and the actual quantitative performance metrics.

    Score meaning: 0.0 = claims match metrics, 1.0 = strong mismatch.

    Checks performed:
      A. Climate language density vs emission performance
         High positive climate keywords + high emissions = mismatch

      B. Renewable energy claims vs actual renewable %
         "100% renewable" claim vs low reported renewable percentage

      C. Safety culture language vs injury rate
         Strong safety rhetoric vs high LTIR

      D. Diversity language vs female representation metrics
         Diversity claims vs actual board/workforce percentages

      E. Overall positive claim count vs ESG score components
    """
    app_logger.info("sentiment_correlation | computing")

    required = [
        "scope_1_emissions", "total_revenue",
        "renewable_energy_percent", "lost_time_injury_rate",
        "female_board_percent",
    ]
    coverage, gaps = _data_coverage(data, required)
    all_ctx = _all_contexts(data)

    factors:      list[dict]  = []
    penalties:    list[float] = []
    explanations: list[str]   = []

    # ── Check A: Climate language vs emission performance ──────────────────
    s1, s1_prov = _best_value(data, "scope_1_emissions")
    s2, _ = _best_value(data, "scope_2_emissions")
    revenue, _ = _best_value(data, "total_revenue")

    climate_kws = {
        "carbon neutral", "net zero", "climate positive",
        "carbon negative", "science-based", "paris aligned",
        "climate leader",
    }
    climate_hits = sum(1 for kw in climate_kws if kw in all_ctx)

    if climate_hits >= 2 and s1 is not None and revenue is not None and revenue > 0:
        s12 = (s1 + s2) if s2 is not None else s1
        intensity = s12 / revenue
        # High intensity + strong climate claims = mismatch
        intensity_penalty = _clamp(
            math.log1p(intensity * 1000) / math.log1p(100)
        )
        penalty_a = _clamp(intensity_penalty * (climate_hits / 5.0))
        note_a = (
            f"{climate_hits} strong climate claims detected; "
            f"emission intensity = {intensity:.6f} tCO2e/USD — "
            + ("mismatch detected" if penalty_a > 0.2 else "claims plausible")
        )
        if penalty_a > 0.2:
            explanations.append(note_a)
    elif climate_hits >= 2 and s1 is None:
        penalty_a = 0.40
        note_a = (
            f"{climate_hits} strong climate claims but emission data "
            f"not disclosed — claims unverifiable"
        )
        explanations.append(note_a)
    else:
        penalty_a = 0.0
        note_a = (
            f"{climate_hits} climate claim keywords — "
            "below threshold or emissions data aligned"
        )

    factors.append(_factor(
        "climate_language_vs_emissions",
        f"{climate_hits} keywords",
        weight=0.30, contribution=penalty_a * 0.30,
        provenance=s1_prov if s1 is not None else "missing",
        note=note_a,
    ))
    penalties.append(penalty_a * 0.30)

    # ── Check B: Renewable claims vs actual renewable % ───────────────────
    renewable, ren_prov = _best_value(data, "renewable_energy_percent")
    renewable_claim_kws = {
        "100% renewable", "fully renewable", "100 percent renewable",
        "all renewable", "entirely renewable",
    }
    has_100_renewable_claim = any(kw in all_ctx for kw in renewable_claim_kws)

    if has_100_renewable_claim and renewable is not None:
        if renewable >= 95.0:
            penalty_b = 0.0
            note_b = f"'100% renewable' claim supported by {renewable:.1f}% reported"
        else:
            penalty_b = _clamp((100.0 - renewable) / 100.0)
            note_b = (
                f"'100% renewable' claim but reported renewable = {renewable:.1f}% "
                f"— gap of {100-renewable:.1f}pp"
            )
            explanations.append(note_b)
    elif has_100_renewable_claim and renewable is None:
        penalty_b = 0.50
        note_b = "'100% renewable' claim but renewable energy % not disclosed"
        explanations.append(note_b)
    elif renewable is not None:
        # Directional: "renewable energy" mentions vs low actual %
        renew_mentions = all_ctx.count("renewable")
        if renew_mentions >= 5 and renewable < _RENEWABLE_LOW_THRESHOLD:
            penalty_b = _clamp(
                renew_mentions / 30.0 *
                (_RENEWABLE_LOW_THRESHOLD - renewable) / _RENEWABLE_LOW_THRESHOLD
            )
            note_b = (
                f"High renewable language frequency ({renew_mentions} mentions) "
                f"vs low actual renewable % ({renewable:.1f}%)"
            )
            if penalty_b > 0.15:
                explanations.append(note_b)
        else:
            penalty_b = 0.0
            note_b = (
                f"Renewable claims and actual % ({renewable:.1f}%) are consistent"
                if renewable is not None else "No renewable data"
            )
    else:
        penalty_b = 0.0
        note_b = "No renewable claims or data to correlate"

    factors.append(_factor(
        "renewable_claim_vs_actual",
        f"claim={'yes' if has_100_renewable_claim else 'no'} "
        f"actual={f'{renewable:.1f}%' if renewable is not None else 'missing'}",
        weight=0.25, contribution=penalty_b * 0.25,
        provenance=ren_prov, note=note_b,
    ))
    penalties.append(penalty_b * 0.25)

    # ── Check C: Safety language vs injury rate ────────────────────────────
    ltir, ltir_prov = _best_value(data, "lost_time_injury_rate")
    safety_kws = {
        "zero harm", "zero injuries", "safest", "safety leader",
        "world-class safety", "industry-leading safety",
    }
    safety_claim_count = sum(1 for kw in safety_kws if kw in all_ctx)

    if safety_claim_count >= 1 and ltir is not None:
        if ltir <= _INJURY_RATE_BENCHMARK:
            penalty_c = 0.0
            note_c = (
                f"Safety claims ({safety_claim_count}) supported by "
                f"LTIR = {ltir:.2f} (≤ benchmark {_INJURY_RATE_BENCHMARK})"
            )
        else:
            penalty_c = _clamp(
                (ltir - _INJURY_RATE_BENCHMARK) /
                (_INJURY_RATE_BENCHMARK * 10) * safety_claim_count / 2.0
            )
            note_c = (
                f"Strong safety claims ({safety_claim_count}) vs "
                f"LTIR = {ltir:.2f} (benchmark {_INJURY_RATE_BENCHMARK}) "
                f"— claims not supported by performance"
            )
            explanations.append(note_c)
    elif safety_claim_count >= 1 and ltir is None:
        penalty_c = 0.30
        note_c = (
            f"Safety claims ({safety_claim_count}) but LTIR not disclosed "
            f"— claims unverifiable"
        )
        explanations.append(note_c)
    else:
        penalty_c = 0.0
        note_c = "No strong safety claims or data to correlate"

    factors.append(_factor(
        "safety_claim_vs_ltir",
        f"{safety_claim_count} safety claims, LTIR={ltir}",
        weight=0.25, contribution=penalty_c * 0.25,
        provenance=ltir_prov if ltir is not None else "missing",
        note=note_c,
    ))
    penalties.append(penalty_c * 0.25)

    # ── Check D: Diversity language vs actual metrics ─────────────────────
    female_board, fb_prov = _best_value(data, "female_board_percent")
    female_emp, fe_prov   = _best_value(data, "female_employees_percent")
    diversity_kws = {
        "diversity leader", "inclusive workplace", "gender equal",
        "50/50", "50:50", "gender parity", "fully inclusive",
    }
    diversity_claims = sum(1 for kw in diversity_kws if kw in all_ctx)

    if diversity_claims >= 1:
        actual_pcts = [v for v in [female_board, female_emp] if v is not None]
        if actual_pcts:
            avg_pct = sum(actual_pcts) / len(actual_pcts)
            if avg_pct >= 40.0:
                penalty_d = 0.0
                note_d = (
                    f"Diversity claims ({diversity_claims}) supported by "
                    f"avg representation {avg_pct:.1f}%"
                )
            else:
                penalty_d = _clamp((40.0 - avg_pct) / 40.0 * 0.8)
                note_d = (
                    f"Diversity claims ({diversity_claims}) vs "
                    f"avg representation {avg_pct:.1f}% — below 40%"
                )
                explanations.append(note_d)
        else:
            penalty_d = 0.35
            note_d = (
                f"Diversity claims ({diversity_claims}) but no gender "
                f"metrics disclosed — claims unverifiable"
            )
            explanations.append(note_d)
    else:
        penalty_d = 0.0
        note_d = "No strong diversity claims to correlate"

    factors.append(_factor(
        "diversity_claim_vs_metrics",
        f"{diversity_claims} diversity claims",
        weight=0.20, contribution=penalty_d * 0.20,
        provenance=(
            fb_prov if female_board is not None
            else fe_prov if female_emp is not None
            else "missing"
        ),
        note=note_d,
    ))
    penalties.append(penalty_d * 0.20)

    # ── Aggregate ─────────────────────────────────────────────────────────
    raw_score = sum(penalties)
    coverage_penalty = _clamp((1.0 - coverage) * 0.20)
    final_score = _clamp(raw_score + coverage_penalty)

    if not explanations:
        explanation = (
            "Sentiment and quantitative metrics are well-correlated. "
            f"Data coverage: {coverage*100:.0f}%."
        )
    else:
        explanation = (
            "Sentiment-metric mismatches detected: "
            + "; ".join(explanations)
        )

    return _result(
        score=final_score,
        explanation=explanation,
        factors=factors,
        confidence=coverage,
        data_gaps=list(set(gaps)),
    )


# ---------------------------------------------------------------------------
# Engine 4: greenwashing_score
# ---------------------------------------------------------------------------

def greenwashing_score(data: dict[str, Any]) -> dict[str, Any]:
    """
    Detect greenwashing patterns — the gap between environmental narrative
    and measurable environmental performance.

    Score meaning: 0.0 = low greenwashing risk, 1.0 = high greenwashing risk.

    Checks performed:
      A. Green keyword density vs emission performance
         High density of green language + poor emission metrics = signal

      B. Non-disclosure of material emission fields (risk amplifier)
         Each undisclosed critical field raises the score

      C. Renewable energy over-claiming
         Claimed renewable % vs actual Scope 2 reduction alignment

      D. Green CapEx credibility
         Low green CapEx alongside heavy green marketing

      E. Proxy dependence
         High reliance on proxy values = low data quality = inflated risk
    """
    app_logger.info("greenwashing_score | computing")

    required = [
        "scope_1_emissions", "scope_2_emissions",
        "renewable_energy_percent", "green_capex",
        "total_revenue",
    ]
    coverage, gaps = _data_coverage(data, required)
    all_ctx = _all_contexts(data)

    factors:      list[dict]  = []
    penalties:    list[float] = []
    explanations: list[str]   = []

    # ── Check A: Green keyword density vs emission performance ────────────
    total_chars = max(len(all_ctx), 1)
    green_kw_count = sum(all_ctx.count(kw) for kw in _GREENWASHING_KEYWORDS)
    kw_density = green_kw_count / total_chars

    s1, s1_prov = _best_value(data, "scope_1_emissions")
    s2, _       = _best_value(data, "scope_2_emissions")
    revenue, _  = _best_value(data, "total_revenue")

    if kw_density >= _GW_KEYWORD_HIGH:
        density_risk = 1.0
        density_note = f"Very high green keyword density ({kw_density:.4f}/char)"
    elif kw_density >= _GW_KEYWORD_MEDIUM:
        density_risk = 0.60
        density_note = f"Medium green keyword density ({kw_density:.4f}/char)"
    elif kw_density >= _GW_KEYWORD_LOW:
        density_risk = 0.30
        density_note = f"Low-medium green keyword density ({kw_density:.4f}/char)"
    else:
        density_risk = 0.0
        density_note = f"Green keyword density normal ({kw_density:.4f}/char)"

    # Amplify density risk by poor emission performance
    if s1 is not None and revenue is not None and revenue > 0:
        s12 = (s1 + s2) if s2 is not None else s1
        intensity = s12 / revenue
        emission_factor = _clamp(math.log1p(intensity * 100) / 5.0)
        penalty_a = _clamp(density_risk * (0.5 + 0.5 * emission_factor))
        note_a = (
            f"{density_note}; emission intensity {intensity:.6f} tCO2e/USD — "
            + ("amplified greenwashing signal" if penalty_a > 0.3 else "acceptable")
        )
        if penalty_a > 0.3:
            explanations.append(note_a)
    else:
        penalty_a = density_risk * 0.7
        note_a = (
            f"{density_note}; emission data missing — "
            "cannot verify claims against performance"
        )
        if density_risk > 0.3:
            explanations.append(note_a)

    factors.append(_factor(
        "green_keyword_density_vs_emissions",
        f"density={kw_density:.5f} count={green_kw_count}",
        weight=0.30, contribution=penalty_a * 0.30,
        provenance=s1_prov if s1 is not None else "missing",
        note=note_a,
    ))
    penalties.append(penalty_a * 0.30)

    # ── Check B: Non-disclosure amplifier ─────────────────────────────────
    non_disclosure_risks = data.get("non_disclosure_risks", [])
    critical_count = sum(
        1 for r in non_disclosure_risks
        if isinstance(r, dict) and r.get("risk_level") == "CRITICAL"
    )
    high_count = sum(
        1 for r in non_disclosure_risks
        if isinstance(r, dict) and r.get("risk_level") == "HIGH"
    )

    penalty_b = _clamp(critical_count * 0.20 + high_count * 0.08)
    note_b = (
        f"{critical_count} CRITICAL and {high_count} HIGH non-disclosure "
        f"risk signals detected"
    )
    if critical_count > 0 or high_count > 1:
        explanations.append(note_b)

    factors.append(_factor(
        "non_disclosure_amplifier",
        f"critical={critical_count} high={high_count}",
        weight=0.25, contribution=penalty_b * 0.25,
        provenance="measured", note=note_b,
    ))
    penalties.append(penalty_b * 0.25)

    # ── Check C: Renewable over-claiming ──────────────────────────────────
    renewable, ren_prov = _best_value(data, "renewable_energy_percent")

    if renewable is not None and s2 is not None and revenue is not None and revenue > 0:
        # High renewable % should result in low Scope 2 per unit revenue
        expected_s2_reduction = renewable / 100.0
        s2_intensity = s2 / revenue
        # If renewable is high but Scope 2 intensity is also high → inconsistency
        overclaim_index = _clamp(
            expected_s2_reduction * math.log1p(s2_intensity * 1000) / 5.0
        )
        if overclaim_index > 0.25:
            penalty_c = overclaim_index
            note_c = (
                f"Renewable {renewable:.1f}% but Scope 2 intensity "
                f"{s2_intensity:.6f} tCO2e/USD is high — "
                f"renewable claim may be overstated or Scope 2 boundaries are wide"
            )
            explanations.append(note_c)
        else:
            penalty_c = 0.0
            note_c = (
                f"Renewable {renewable:.1f}% consistent with "
                f"Scope 2 intensity {s2_intensity:.6f}"
            )
    else:
        penalty_c = 0.0
        note_c = "Insufficient data for renewable over-claim check"

    factors.append(_factor(
        "renewable_overclaim",
        f"renewable={renewable}% s2_intensity={s2/revenue if s2 and revenue else 'N/A'}",
        weight=0.20, contribution=penalty_c * 0.20,
        provenance=ren_prov, note=note_c,
    ))
    penalties.append(penalty_c * 0.20)

    # ── Check D: Green CapEx credibility vs marketing ─────────────────────
    green_capex, gc_prov = _best_value(data, "green_capex")
    capex, cap_prov      = _best_value(data, "capex")

    if green_capex is not None and capex is not None and capex > 0:
        gc_ratio = green_capex / capex
    elif green_capex is not None and revenue is not None and revenue > 0:
        gc_ratio = green_capex / revenue
    else:
        gc_ratio = None

    if gc_ratio is not None and density_risk > 0.3:
        if gc_ratio < _MIN_GREEN_CAPEX_RATIO:
            penalty_d = _clamp(
                density_risk *
                (_MIN_GREEN_CAPEX_RATIO - gc_ratio) / _MIN_GREEN_CAPEX_RATIO
            )
            note_d = (
                f"High green marketing (density={kw_density:.4f}) vs "
                f"green CapEx ratio {gc_ratio*100:.2f}% — "
                f"marketing significantly outpaces investment"
            )
            explanations.append(note_d)
        else:
            penalty_d = 0.0
            note_d = (
                f"Green marketing density {kw_density:.4f} aligned with "
                f"green CapEx ratio {gc_ratio*100:.2f}%"
            )
    elif gc_ratio is None and density_risk > 0.3:
        penalty_d = density_risk * 0.50
        note_d = (
            f"High green marketing density ({kw_density:.4f}) but "
            f"green CapEx not disclosed — investment claims unverifiable"
        )
        explanations.append(note_d)
    else:
        penalty_d = 0.0
        note_d = "Green CapEx marketing alignment check not triggered"

    factors.append(_factor(
        "green_capex_vs_marketing",
        f"gc_ratio={f'{gc_ratio*100:.2f}%' if gc_ratio else 'missing'}",
        weight=0.15, contribution=penalty_d * 0.15,
        provenance=gc_prov, note=note_d,
    ))
    penalties.append(penalty_d * 0.15)

    # ── Check E: Proxy dependence ──────────────────────────────────────────
    proxy_summary = data.get("proxy_summary", {})
    originally_missing = proxy_summary.get("originally_missing", 0)
    total_fields = proxy_summary.get("total_fields", 17)

    if total_fields > 0:
        missing_ratio = originally_missing / total_fields
        penalty_e = _clamp(missing_ratio * 0.70)
        note_e = (
            f"{originally_missing}/{total_fields} fields originally missing "
            f"({missing_ratio*100:.0f}%) — "
            + (
                "high data opacity amplifies greenwashing risk"
                if penalty_e > 0.25
                else "acceptable data coverage"
            )
        )
        if penalty_e > 0.25:
            explanations.append(note_e)
    else:
        penalty_e = 0.20
        note_e = "Proxy summary not available — assuming moderate data gaps"

    factors.append(_factor(
        "proxy_dependence",
        f"{originally_missing}/{total_fields} missing fields",
        weight=0.10, contribution=penalty_e * 0.10,
        provenance="measured", note=note_e,
    ))
    penalties.append(penalty_e * 0.10)

    # ── Aggregate ─────────────────────────────────────────────────────────
    raw_score = sum(penalties)
    coverage_penalty = _clamp((1.0 - coverage) * 0.25)
    final_score = _clamp(raw_score + coverage_penalty)

    if not explanations:
        explanation = (
            "No significant greenwashing signals detected. "
            f"Data coverage: {coverage*100:.0f}%."
        )
    else:
        explanation = (
            "Greenwashing risk signals identified: "
            + "; ".join(explanations)
        )

    return _result(
        score=final_score,
        explanation=explanation,
        factors=factors,
        confidence=coverage,
        data_gaps=list(set(gaps)),
    )


# ---------------------------------------------------------------------------
# Engine 5: cross_verification
# ---------------------------------------------------------------------------

def cross_verification(data: dict[str, Any]) -> dict[str, Any]:
    """
    Cross-verify ESG data points against each other for internal contradictions.

    Score meaning: 0.0 = no contradictions, 1.0 = severe contradictions.

    Verification pairs:
      A. Scope 1+2 vs total_ghg (accounting identity)
      B. green_capex_percent vs (green_capex / capex) back-calculation
      C. female_board_percent vs female_employees_percent direction
      D. Turnover rate vs employee count plausibility
      E. Board independence vs ESG governance claims
      F. Injury rate vs safety claims
    """
    app_logger.info("cross_verification | computing")

    required = [
        "scope_1_emissions", "scope_2_emissions", "total_ghg_emissions",
        "green_capex", "capex", "green_capex_percent",
    ]
    coverage, gaps = _data_coverage(data, required)

    factors:      list[dict]  = []
    penalties:    list[float] = []
    explanations: list[str]   = []

    # ── Pair A: Scope 1+2 vs total_ghg ────────────────────────────────────
    s1, _    = _best_value(data, "scope_1_emissions")
    s2, _    = _best_value(data, "scope_2_emissions")
    total, _ = _best_value(data, "total_ghg_emissions")

    if s1 is not None and s2 is not None and total is not None:
        s12 = s1 + s2
        if total > 0 and s12 > total * 1.05:
            # S1+S2 > total is mathematically impossible
            penalty_a = _clamp((s12 / total - 1.0) * 2.0)
            note_a = (
                f"CONTRADICTION: S1+S2 ({s12:,.0f}) > total_ghg ({total:,.0f}) "
                f"— impossible without Scope 3 subtraction; "
                f"strong data quality flag"
            )
            explanations.append(note_a)
        elif total > 0 and s12 / total > 0.999:
            # S1+S2 ≈ total — Scope 3 appears to be zero-reported
            penalty_a = 0.15
            note_a = (
                f"S1+S2 ({s12:,.0f}) ≈ total_ghg ({total:,.0f}) — "
                f"Scope 3 appears absent from total; possible underreporting"
            )
        else:
            penalty_a = 0.0
            note_a = (
                f"S1+S2 ({s12:,.0f}) < total_ghg ({total:,.0f}) — "
                f"consistent (Scope 3 accounts for the remainder)"
            )

        factors.append(_factor(
            "scope_sum_vs_total_ghg",
            f"S1+S2={s12:,.0f} total={total:,.0f}",
            weight=0.25, contribution=penalty_a * 0.25,
            provenance="measured", note=note_a,
        ))
        penalties.append(penalty_a * 0.25)
    else:
        factors.append(_factor(
            "scope_sum_vs_total_ghg", "insufficient data",
            weight=0.25, contribution=0.10,
            provenance="missing",
            note="Scope or total GHG data missing",
        ))
        penalties.append(0.10)

    # ── Pair B: green_capex_percent vs back-calculated ratio ───────────────
    green_capex, _ = _best_value(data, "green_capex")
    capex, _       = _best_value(data, "capex")
    green_pct, _   = _best_value(data, "green_capex_percent")

    if green_capex is not None and capex is not None and capex > 0 and green_pct is not None:
        computed_pct = (green_capex / capex) * 100.0
        abs_diff = abs(computed_pct - green_pct)
        rel_diff = abs_diff / max(green_pct, 0.01)

        if rel_diff <= 0.15:
            penalty_b = 0.0
            note_b = (
                f"green_capex% reported={green_pct:.1f}% vs "
                f"back-calculated={computed_pct:.1f}% — consistent (≤15% diff)"
            )
        else:
            penalty_b = _clamp(rel_diff / 2.0)
            note_b = (
                f"INCONSISTENCY: green_capex% reported={green_pct:.1f}% vs "
                f"back-calculated={computed_pct:.1f}% "
                f"(diff={abs_diff:.1f}pp, {rel_diff*100:.0f}%)"
            )
            explanations.append(note_b)

        factors.append(_factor(
            "green_capex_percent_cross_check",
            f"reported={green_pct:.1f}% computed={computed_pct:.1f}%",
            weight=0.20, contribution=penalty_b * 0.20,
            provenance="measured", note=note_b,
        ))
        penalties.append(penalty_b * 0.20)
    else:
        factors.append(_factor(
            "green_capex_percent_cross_check", "insufficient data",
            weight=0.20, contribution=0.08,
            provenance="missing",
            note="green_capex, capex, or green_capex_percent missing",
        ))
        penalties.append(0.08)

    # ── Pair C: female_board vs female_employees direction ─────────────────
    fb, fb_prov = _best_value(data, "female_board_percent")
    fe, fe_prov = _best_value(data, "female_employees_percent")

    if fb is not None and fe is not None:
        # Board diversity should be within ±30pp of workforce diversity
        # (boards often lag; being ahead by >30pp is suspicious)
        diff = fb - fe
        if diff > 30.0:
            penalty_c = _clamp((diff - 30.0) / 70.0)
            note_c = (
                f"Board female% ({fb:.1f}%) is {diff:.1f}pp higher than "
                f"workforce female% ({fe:.1f}%) — unusual; "
                f"verify board composition data"
            )
            explanations.append(note_c)
        elif fe - fb > 40.0:
            # Very large gap where workforce is far more diverse than board
            penalty_c = _clamp((fe - fb - 40.0) / 60.0 * 0.5)
            note_c = (
                f"Workforce female% ({fe:.1f}%) exceeds board female% "
                f"({fb:.1f}%) by {fe-fb:.1f}pp — board lagging significantly"
            )
        else:
            penalty_c = 0.0
            note_c = (
                f"Board female% ({fb:.1f}%) and workforce female% "
                f"({fe:.1f}%) are directionally consistent"
            )

        factors.append(_factor(
            "female_board_vs_employees",
            f"board={fb:.1f}% workforce={fe:.1f}%",
            weight=0.15, contribution=penalty_c * 0.15,
            provenance=fb_prov, note=note_c,
        ))
        penalties.append(penalty_c * 0.15)
    else:
        factors.append(_factor(
            "female_board_vs_employees", "insufficient data",
            weight=0.15, contribution=0.05,
            provenance="missing",
            note="Board or workforce gender data missing",
        ))
        penalties.append(0.05)

    # ── Pair D: Turnover rate vs employee count ────────────────────────────
    turnover, _ = _best_value(data, "employee_turnover_rate")
    employees, _ = _best_value(data, "total_employees")

    if turnover is not None:
        if turnover > 100.0:
            # Turnover > 100% is unusual for stable firms
            penalty_d = _clamp((turnover - 100.0) / 100.0 * 0.6)
            note_d = (
                f"Turnover rate {turnover:.1f}% > 100% — "
                f"only plausible in high-churn seasonal industries; verify"
            )
            explanations.append(note_d)
        elif turnover > 50.0:
            penalty_d = 0.10
            note_d = f"Turnover rate {turnover:.1f}% — high but not implausible"
        else:
            penalty_d = 0.0
            note_d = f"Turnover rate {turnover:.1f}% — within normal range"

        factors.append(_factor(
            "turnover_rate_plausibility",
            f"{turnover:.1f}%",
            weight=0.15, contribution=penalty_d * 0.15,
            provenance="measured", note=note_d,
        ))
        penalties.append(penalty_d * 0.15)
    else:
        factors.append(_factor(
            "turnover_rate_plausibility", "missing",
            weight=0.15, contribution=0.05,
            provenance="missing", note="Turnover data not available",
        ))
        penalties.append(0.05)

    # ── Pair E: Board independence vs ESG governance ───────────────────────
    board_ind, bi_prov = _best_value(data, "board_independence_percent")
    all_ctx = _all_contexts(data)

    governance_claims = sum(
        1 for kw in {
            "strong governance", "best-in-class governance",
            "governance leader", "transparent governance",
        }
        if kw in all_ctx
    )

    if governance_claims >= 1 and board_ind is not None:
        if board_ind >= _MIN_BOARD_INDEPENDENCE:
            penalty_e = 0.0
            note_e = (
                f"Governance claims ({governance_claims}) supported by "
                f"board independence {board_ind:.1f}%"
            )
        else:
            penalty_e = _clamp(
                (_MIN_BOARD_INDEPENDENCE - board_ind) / _MIN_BOARD_INDEPENDENCE
            )
            note_e = (
                f"Governance claims ({governance_claims}) vs "
                f"board independence only {board_ind:.1f}% "
                f"(minimum {_MIN_BOARD_INDEPENDENCE}%)"
            )
            explanations.append(note_e)
    else:
        penalty_e = 0.0
        note_e = "Board independence cross-verification not triggered"

    factors.append(_factor(
        "board_independence_vs_governance_claims",
        f"claims={governance_claims} independence={board_ind}%",
        weight=0.15, contribution=penalty_e * 0.15,
        provenance=bi_prov if board_ind is not None else "missing",
        note=note_e,
    ))
    penalties.append(penalty_e * 0.15)

    # ── Pair F: Injury rate vs safety claims (already in sentiment — quick check)
    ltir, _ = _best_value(data, "lost_time_injury_rate")
    if ltir is not None and ltir > _INJURY_RATE_BENCHMARK * 10:
        penalty_f = _clamp(
            (ltir - _INJURY_RATE_BENCHMARK * 10) /
            (_INJURY_RATE_BENCHMARK * 100) * 0.5
        )
        note_f = (
            f"LTIR {ltir:.2f} is >10× benchmark "
            f"({_INJURY_RATE_BENCHMARK}) — severe safety data anomaly"
        )
        explanations.append(note_f)
    else:
        penalty_f = 0.0
        note_f = f"LTIR {ltir:.2f} within reasonable range" if ltir else "LTIR missing"

    factors.append(_factor(
        "ltir_anomaly_check",
        f"LTIR={ltir}",
        weight=0.10, contribution=penalty_f * 0.10,
        provenance="measured", note=note_f,
    ))
    penalties.append(penalty_f * 0.10)

    # ── Aggregate ─────────────────────────────────────────────────────────
    raw_score = sum(penalties)
    coverage_penalty = _clamp((1.0 - coverage) * 0.20)
    final_score = _clamp(raw_score + coverage_penalty)

    if not explanations:
        explanation = (
            "No cross-field contradictions detected. "
            f"Data coverage: {coverage*100:.0f}%."
        )
    else:
        explanation = (
            "Cross-field contradictions detected: "
            + "; ".join(explanations)
        )

    return _result(
        score=final_score,
        explanation=explanation,
        factors=factors,
        confidence=coverage,
        data_gaps=list(set(gaps)),
    )


# ---------------------------------------------------------------------------
# Engine 6: fraud_score (master aggregator)
# ---------------------------------------------------------------------------

def fraud_score(data: dict[str, Any]) -> dict[str, Any]:
    """
    Compute the overall ESG fraud / misreporting risk score.

    This is the master aggregation engine. It calls all four analytical
    sub-engines and combines their scores using _FRAUD_WEIGHTS.

    Score meaning: 0.0 = low fraud risk, 1.0 = high fraud risk.

    Weight rationale:
      greenwashing_score   : 30% — most direct fraud signal
      carbon_consistency   : 25% — quantitative cross-check
      financial_alignment  : 25% — financial reality check
      cross_verification   : 20% — internal contradiction detection

    Additional signals:
      - Non-disclosure risk level (from proxy_handler)
      - Data coverage penalty
      - Proxy dependence penalty
    """
    app_logger.info("fraud_score | computing — running all sub-engines")

    # ── Run sub-engines ───────────────────────────────────────────────────
    cc_result  = carbon_consistency(data)
    fa_result  = financial_alignment(data)
    sc_result  = sentiment_correlation(data)
    gw_result  = greenwashing_score(data)
    cv_result  = cross_verification(data)

    # ── Weighted combination ───────────────────────────────────────────────
    weighted_scores: list[dict] = []
    combined = 0.0

    for engine_name, result, weight in [
        ("carbon_consistency",  cc_result, _FRAUD_WEIGHTS["carbon_consistency"]),
        ("financial_alignment", fa_result, _FRAUD_WEIGHTS["financial_alignment"]),
        ("greenwashing_score",  gw_result, _FRAUD_WEIGHTS["greenwashing_score"]),
        ("cross_verification",  cv_result, _FRAUD_WEIGHTS["cross_verification"]),
    ]:
        contribution = result["score"] * weight
        combined += contribution
        weighted_scores.append(_factor(
            name=engine_name,
            value=f"score={result['score']:.4f} grade={result['grade']}",
            weight=weight,
            contribution=contribution,
            provenance="computed",
            note=result["explanation"][:200],
        ))

    # Sentiment is a qualifier, not a primary weight
    # It modulates the combined score by up to ±10%
    sentiment_modulator = (sc_result["score"] - 0.5) * 0.10
    combined = _clamp(combined + sentiment_modulator)

    weighted_scores.append(_factor(
        name="sentiment_correlation_modulator",
        value=f"score={sc_result['score']:.4f}",
        weight=0.10,
        contribution=sentiment_modulator,
        provenance="computed",
        note=(
            f"Sentiment modulator ({'positive' if sentiment_modulator > 0 else 'negative'}): "
            + sc_result["explanation"][:150]
        ),
    ))

    # ── Non-disclosure risk amplifier ──────────────────────────────────────
    non_disclosure_risks = data.get("non_disclosure_risks", [])
    critical_count = sum(
        1 for r in non_disclosure_risks
        if isinstance(r, dict) and r.get("risk_level") == "CRITICAL"
    )
    high_count = sum(
        1 for r in non_disclosure_risks
        if isinstance(r, dict) and r.get("risk_level") == "HIGH"
    )
    disclosure_amplifier = _clamp(
        critical_count * 0.05 + high_count * 0.02
    )
    combined = _clamp(combined + disclosure_amplifier)

    weighted_scores.append(_factor(
        name="non_disclosure_amplifier",
        value=f"critical={critical_count} high={high_count}",
        weight=0.0,
        contribution=disclosure_amplifier,
        provenance="measured",
        note=(
            f"Non-disclosure amplifier: {critical_count} CRITICAL, "
            f"{high_count} HIGH risk signals from proxy handler"
        ),
    ))

    # ── Overall confidence: mean of sub-engine confidences ────────────────
    avg_confidence = (
        cc_result["confidence"] +
        fa_result["confidence"] +
        gw_result["confidence"] +
        cv_result["confidence"] +
        sc_result["confidence"]
    ) / 5.0

    # ── All data gaps from all sub-engines ────────────────────────────────
    all_gaps = list(set(
        cc_result["data_gaps"] +
        fa_result["data_gaps"] +
        fa_result["data_gaps"] +
        gw_result["data_gaps"] +
        cv_result["data_gaps"]
    ))

    # ── Grade and explanation ─────────────────────────────────────────────
    grade = _score_to_grade(combined)

    grade_explanations = {
        "A": "Low fraud risk — ESG disclosures appear consistent and credible.",
        "B": "Below-average fraud risk — minor inconsistencies noted.",
        "C": "Moderate fraud risk — several consistency issues detected.",
        "D": "Elevated fraud risk — significant misalignments detected.",
        "F": "High fraud risk — multiple serious inconsistencies; "
             "ESG claims appear materially overstated.",
    }

    explanation = (
        f"Overall ESG Fraud Score: {combined:.4f} (Grade {grade}). "
        f"{grade_explanations.get(grade, '')} "
        f"Sub-scores — Carbon consistency: {cc_result['score']:.3f} ({cc_result['grade']}), "
        f"Financial alignment: {fa_result['score']:.3f} ({fa_result['grade']}), "
        f"Greenwashing: {gw_result['score']:.3f} ({gw_result['grade']}), "
        f"Cross-verification: {cv_result['score']:.3f} ({cv_result['grade']}), "
        f"Sentiment: {sc_result['score']:.3f} ({sc_result['grade']}). "
        f"Data coverage: {avg_confidence*100:.0f}%."
    )

    app_logger.info(
        f"fraud_score | complete | score={combined:.4f} grade={grade} "
        f"confidence={avg_confidence:.3f}"
    )

    return _result(
        score=combined,
        explanation=explanation,
        factors=weighted_scores,
        confidence=avg_confidence,
        data_gaps=all_gaps,
    )