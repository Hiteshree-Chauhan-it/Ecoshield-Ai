"""
ESG Proxy Handler — ESG Fraud Detection System
-----------------------------------------------
Handles missing ESG data by inferring proxy values from related fields,
contextual keywords, and cross-field relationships.

Design principles:
  - Original values and normalized blocks are NEVER overwritten.
  - Proxy values live exclusively under a "proxy" key on each field.
  - Non-disclosure of material ESG fields is treated as a risk signal,
    not just a data gap.
  - Every proxy is fully explainable — method, source, and confidence
    are always recorded.

Proxy confidence tiers:
  HIGH   (0.65–0.80) : derived directly from a closely related field
  MEDIUM (0.40–0.64) : inferred from keyword patterns in related context
  LOW    (0.20–0.39) : weak signal — structural presence only, no value

Non-disclosure risk levels:
  CRITICAL : scope 1/2/3 emissions, total revenue (regulatory-grade fields)
  HIGH     : energy, employees, board independence
  MEDIUM   : green capex, turnover, injury rate
  LOW      : ratios and percentages that are often supplementary

Public API:
    handle_missing_data(cleaned: dict) -> dict
"""

import re
from typing import Any, Optional
from utils.logger import app_logger

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

NOT_MENTIONED: str = "Not Mentioned"

PROXY_CONFIDENCE_HIGH   = 0.72
PROXY_CONFIDENCE_MEDIUM = 0.50
PROXY_CONFIDENCE_LOW    = 0.28

# ---------------------------------------------------------------------------
# Non-disclosure risk catalogue
# Maps field name → (risk_level, rationale)
# ---------------------------------------------------------------------------

_NON_DISCLOSURE_RISK: dict[str, tuple[str, str]] = {
    # Environmental
    "scope_1_emissions": (
        "CRITICAL",
        "Scope 1 non-disclosure prevents direct emissions verification; "
        "strong greenwashing risk signal per GHG Protocol standards",
    ),
    "scope_2_emissions": (
        "CRITICAL",
        "Scope 2 non-disclosure hides purchased-energy carbon footprint; "
        "required by most ESG frameworks (GRI 305, TCFD)",
    ),
    "scope_3_emissions": (
        "HIGH",
        "Scope 3 covers 70–90% of value-chain emissions for most sectors; "
        "omission may signal incomplete climate accounting",
    ),
    "total_ghg_emissions": (
        "HIGH",
        "Total GHG non-disclosure makes carbon intensity calculation impossible",
    ),
    "energy_consumption": (
        "HIGH",
        "Energy data is foundational for emission factor verification",
    ),
    "renewable_energy_percent": (
        "MEDIUM",
        "Missing renewable share prevents energy transition assessment",
    ),
    # Social
    "total_employees": (
        "HIGH",
        "Workforce size is required for per-capita social metric normalisation",
    ),
    "female_employees_percent": (
        "MEDIUM",
        "Gender diversity non-disclosure is increasingly flagged by ESG raters",
    ),
    "employee_turnover_rate": (
        "MEDIUM",
        "Turnover non-disclosure may hide labour relations issues",
    ),
    "lost_time_injury_rate": (
        "HIGH",
        "Safety data non-disclosure is a red flag in high-risk industries",
    ),
    # Governance
    "board_independence_percent": (
        "HIGH",
        "Board independence non-disclosure signals potential governance opacity",
    ),
    "female_board_percent": (
        "MEDIUM",
        "Board gender diversity disclosure is mandated in many jurisdictions",
    ),
    "ceo_pay_ratio": (
        "MEDIUM",
        "Pay ratio non-disclosure is a growing regulatory focus (EU, UK, US)",
    ),
    # Financial
    "total_revenue": (
        "CRITICAL",
        "Revenue non-disclosure prevents ESG intensity normalisation",
    ),
    "capex": (
        "HIGH",
        "CapEx non-disclosure prevents green investment ratio calculation",
    ),
    "green_capex": (
        "HIGH",
        "Green CapEx non-disclosure prevents taxonomy alignment assessment",
    ),
    "green_capex_percent": (
        "MEDIUM",
        "Green CapEx share non-disclosure hides transition investment commitment",
    ),
}

# ---------------------------------------------------------------------------
# Keyword sets used by proxy inference
# Each entry is a frozenset of terms to search in context strings
# ---------------------------------------------------------------------------

_RENEWABLE_KEYWORDS: frozenset[str] = frozenset({
    "solar", "wind", "renewable", "hydro", "geothermal", "biomass",
    "clean energy", "green energy", "low-carbon energy", "ppa",
    "power purchase agreement", "renewable electricity",
})

_GREEN_INVESTMENT_KEYWORDS: frozenset[str] = frozenset({
    "green investment", "sustainable investment", "climate investment",
    "low-carbon", "clean technology", "cleantech", "net zero investment",
    "taxonomy aligned", "taxonomy-aligned", "green bond", "sustainability bond",
    "transition finance", "environmental capex",
})

_ESG_GOVERNANCE_KEYWORDS: frozenset[str] = frozenset({
    "esg committee", "sustainability committee", "csr committee",
    "board oversight", "esg oversight", "climate committee",
    "sustainability governance", "esg working group",
    "chief sustainability officer", "cso", "sustainability strategy",
})

_INDEPENDENT_DIRECTOR_KEYWORDS: frozenset[str] = frozenset({
    "independent director", "independent directors", "non-executive",
    "independent board", "board independence", "independent member",
    "independent chair", "audit committee", "remuneration committee",
})

_SAFETY_PROGRAM_KEYWORDS: frozenset[str] = frozenset({
    "safety program", "health and safety", "zero harm", "safety culture",
    "safety management", "occupational health", "hse",
    "safety training", "near miss", "safety audit",
})

_GENDER_DIVERSITY_KEYWORDS: frozenset[str] = frozenset({
    "gender diversity", "women in leadership", "gender equality",
    "inclusion", "diversity and inclusion", "dei", "gender parity",
    "equal opportunity", "female representation",
})

_WORKFORCE_KEYWORDS: frozenset[str] = frozenset({
    "our people", "our employees", "our workforce", "talent",
    "human capital", "employer of choice", "employee engagement",
    "people strategy", "workforce development",
})

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _is_missing(attr: dict[str, Any]) -> bool:
    """Return True if extractor marked this field as not found."""
    v = attr.get("value", NOT_MENTIONED)
    return v == NOT_MENTIONED or v is None


def _normalized_value(attr: dict[str, Any]) -> Optional[float]:
    """
    Return the validated normalized value from a cleaned field, or None.
    Only returns a value when validation_status is 'valid' or 'uncertain'.
    Rejected fields return None.
    """
    norm = attr.get("normalized", {})
    if not norm:
        return None
    status = norm.get("validation_status", "uncertain")
    if status == "rejected":
        return None
    return norm.get("value")


def _all_contexts(data: dict[str, Any]) -> str:
    """
    Concatenate all context sentences from all fields into a single
    searchable string. Used for cross-field keyword inference.
    """
    parts = []
    for attr in data.values():
        if isinstance(attr, dict) and "context" in attr:
            ctx = attr.get("context", "")
            if ctx:
                parts.append(ctx.lower())
    return " ".join(parts)


def _keyword_hit(text: str, keywords: frozenset[str]) -> tuple[bool, str]:
    """
    Check whether any keyword from the set appears in text.

    Returns:
        (matched: bool, matched_keyword: str)
    """
    for kw in keywords:
        if kw in text:
            return True, kw
    return False, ""


def _build_proxy_block(
    value: Optional[float],
    unit: str,
    confidence: float,
    method: str,
    source_field: Optional[str],
    note: str,
    proxy_used: bool = True,
) -> dict[str, Any]:
    """
    Build the standard proxy sub-dict attached to a field.

    Schema:
        {
            "value"       : float | None,
            "unit"        : str,
            "confidence"  : float (0.0 – 1.0),
            "proxy_used"  : bool,
            "method"      : str  (human-readable inference method name),
            "source_field": str | None (field name that provided the proxy),
            "note"        : str
        }
    """
    return {
        "value":        round(value, 6) if value is not None else None,
        "unit":         unit,
        "confidence":   round(min(max(confidence, 0.0), 1.0), 3),
        "proxy_used":   proxy_used,
        "method":       method,
        "source_field": source_field,
        "note":         note,
    }


def _no_proxy_block(reason: str) -> dict[str, Any]:
    """Return a block indicating no proxy could be constructed."""
    return _build_proxy_block(
        value=None,
        unit="",
        confidence=0.0,
        method="none",
        source_field=None,
        note=reason,
        proxy_used=False,
    )
# ---------------------------------------------------------------------------
# Unit-safety guard — prevents proxy calculations across incompatible types
# ---------------------------------------------------------------------------

def _is_absolute(attr: dict[str, Any]) -> tuple[bool, str]:
    """
    Check whether a field's normalized value is safe to use in arithmetic.

    A field is only usable in proxy calculations when ALL three conditions
    hold simultaneously:
      1. normalized["data_type"] == "absolute"
      2. normalized["validation_status"] in ("valid", "uncertain")
      3. normalized["value"] is a non-None, positive number

    Args:
        attr: Full field dict (output of data_cleaner).

    Returns:
        (is_safe: bool, reason: str)
        reason is empty when is_safe=True, explanatory when False.
    """
    norm = attr.get("normalized", {})

    if not norm:
        return False, "no normalized block present"

    dtype  = norm.get("data_type", "unknown")
    status = norm.get("validation_status", "uncertain")
    value  = norm.get("value")

    if dtype != "absolute":
        return (
            False,
            f"data_type is '{dtype}' — only 'absolute' values are safe "
            f"for arithmetic proxy calculations; '{dtype}' cannot be "
            f"converted to a monetary or physical unit",
        )

    if status == "rejected":
        return (
            False,
            f"validation_status is 'rejected' — field was flagged as "
            f"invalid during normalization and cannot be used as proxy source",
        )

    if value is None:
        return False, "normalized value is None — no numeric basis for calculation"

    if value <= 0:
        return False, f"normalized value is {value} — must be positive for proxy arithmetic"

    return True, ""

def _build_risk_signal(
    field_name: str,
    risk_level: str,
    rationale: str,
    category: str,
) -> dict[str, Any]:
    """
    Build a non-disclosure risk signal dict.

    Schema:
        {
            "field"     : str,
            "category"  : str,
            "risk_level": "CRITICAL" | "HIGH" | "MEDIUM" | "LOW",
            "rationale" : str
        }
    """
    return {
        "field":      field_name,
        "category":   category,
        "risk_level": risk_level,
        "rationale":  rationale,
    }

# ---------------------------------------------------------------------------
# Field → ESG category mapping (for risk signal grouping)
# ---------------------------------------------------------------------------

_FIELD_CATEGORY: dict[str, str] = {
    "scope_1_emissions": "Environmental",
    "scope_2_emissions": "Environmental",
    "scope_3_emissions": "Environmental",
    "total_ghg_emissions": "Environmental",
    "energy_consumption": "Environmental",
    "renewable_energy_percent": "Environmental",
    "total_employees": "Social",
    "female_employees_percent": "Social",
    "employee_turnover_rate": "Social",
    "lost_time_injury_rate": "Social",
    "board_independence_percent": "Governance",
    "female_board_percent": "Governance",
    "ceo_pay_ratio": "Governance",
    "total_revenue": "Financial",
    "capex": "Financial",
    "green_capex": "Financial",
    "green_capex_percent": "Financial",
}

# ---------------------------------------------------------------------------
# Individual proxy inference functions
# ---------------------------------------------------------------------------

def _proxy_green_capex(data: dict[str, Any], all_ctx: str) -> dict[str, Any]:
    """
    Proxy for green_capex (absolute USD value).

    Strategy cascade:
      1. green_capex_percent × capex  — mathematical identity (HIGH confidence)
         GUARD: both operands must have data_type == "absolute".
         capex expressed as a percentage makes this calculation nonsensical
         (e.g. 54% × USD → meaningless result).

      2. renewable_energy_percent × capex  — correlation proxy (MEDIUM confidence)
         GUARD: capex must be absolute; renewable_energy_percent is allowed to
         be a percentage because it is used as a dimensionless ratio (÷ 100).

      3. Green investment keyword detection  — structural signal (LOW confidence)
         No numeric estimate produced.
    """
    pct_attr   = data.get("green_capex_percent", {})
    capex_attr = data.get("capex", {})

    pct_val   = _normalized_value(pct_attr)
    capex_val = _normalized_value(capex_attr)

    # ── Strategy 1: green_capex_percent × capex ───────────────────────────
    if pct_val is not None and capex_val is not None:
        capex_ok, capex_reason = _is_absolute(capex_attr)
        pct_ok,   pct_reason   = _is_absolute(pct_attr)

        # green_capex_percent is intentionally a percentage field — it is
        # always data_type="percentage". We only need capex to be absolute.
        # The percentage is applied as a ratio (÷ 100), so its data_type is
        # not a disqualifier here.
        if not capex_ok:
            return _build_proxy_block(
                value=None,
                unit="USD",
                confidence=0.0,
                method="green_capex_percent × capex (skipped — unit mismatch)",
                source_field="capex",
                note=(
                    f"Proxy skipped due to non-absolute capex value: "
                    f"{capex_reason}. "
                    f"A percentage capex cannot be converted to USD — "
                    f"the result would be dimensionally invalid."
                ),
                proxy_used=False,
            )

        estimated = (pct_val / 100.0) * capex_val
        return _build_proxy_block(
            value=estimated,
            unit="USD",
            confidence=PROXY_CONFIDENCE_HIGH,
            method="green_capex_percent × capex",
            source_field="green_capex_percent + capex",
            note=(
                f"Derived: green_capex = ({pct_val}% / 100) × "
                f"{capex_val:,.2f} USD = {estimated:,.2f} USD. "
                "Mathematical identity — high reliability. "
                "Unit consistency verified: capex is absolute USD."
            ),
        )

    # ── Strategy 2: renewable_energy_percent × capex ──────────────────────
    renew_attr = data.get("renewable_energy_percent", {})
    renew_val  = _normalized_value(renew_attr)

    if renew_val is not None and capex_val is not None and renew_val >= 50.0:
        capex_ok, capex_reason = _is_absolute(capex_attr)

        if not capex_ok:
            return _build_proxy_block(
                value=None,
                unit="USD",
                confidence=0.0,
                method="renewable_energy_percent × capex (skipped — unit mismatch)",
                source_field="capex",
                note=(
                    f"Proxy skipped due to non-absolute capex value: "
                    f"{capex_reason}. "
                    f"Cannot multiply renewable share against a non-USD capex."
                ),
                proxy_used=False,
            )

        estimated = (renew_val / 100.0) * capex_val
        return _build_proxy_block(
            value=estimated,
            unit="USD",
            confidence=PROXY_CONFIDENCE_MEDIUM,
            method="renewable_energy_percent × capex (correlation proxy)",
            source_field="renewable_energy_percent + capex",
            note=(
                f"Estimated: {renew_val}% renewable share applied to "
                f"capex ({capex_val:,.2f} USD) = {estimated:,.2f} USD. "
                "Correlation proxy — indicative, not precise. "
                "Unit consistency verified: capex is absolute USD."
            ),
        )

    # ── Strategy 3: keyword structural presence ───────────────────────────
    hit, kw = _keyword_hit(all_ctx, _GREEN_INVESTMENT_KEYWORDS)
    if hit:
        return _build_proxy_block(
            value=None,
            unit="USD",
            confidence=PROXY_CONFIDENCE_LOW,
            method="green investment keyword detection",
            source_field=None,
            note=(
                f"Green investment activity inferred from keyword '{kw}'. "
                "No numeric estimate possible — capex or green_capex_percent "
                "data required for a monetary figure."
            ),
        )

    return _no_proxy_block(
        "No proxy available for green_capex — "
        "green_capex_percent and capex both unavailable, "
        "and no green investment keywords found in report"
    )

def _proxy_green_capex_percent(data: dict[str, Any], all_ctx: str) -> dict[str, Any]:
    """
    Proxy for green_capex_percent.

    Strategy cascade:
      1. green_capex / capex × 100  — mathematical identity (HIGH confidence)
         GUARD: both operands must be absolute USD values.

      2. renewable_energy_percent as directional proxy (MEDIUM confidence)
         This is percentage → percentage so no unit conversion needed;
         no _is_absolute guard required.

      3. Keyword structural signal (LOW confidence).
    """
    gcapex_attr = data.get("green_capex", {})
    capex_attr  = data.get("capex", {})

    gcapex_val = _normalized_value(gcapex_attr)
    capex_val  = _normalized_value(capex_attr)

    # ── Strategy 1: green_capex / capex × 100 ────────────────────────────
    if gcapex_val is not None and capex_val is not None:
        gcapex_ok, gcapex_reason = _is_absolute(gcapex_attr)
        capex_ok,  capex_reason  = _is_absolute(capex_attr)

        if not gcapex_ok:
            return _build_proxy_block(
                value=None, unit="%", confidence=0.0,
                method="green_capex / capex (skipped — unit mismatch)",
                source_field="green_capex",
                note=(
                    f"Proxy skipped: green_capex is not absolute — "
                    f"{gcapex_reason}"
                ),
                proxy_used=False,
            )

        if not capex_ok:
            return _build_proxy_block(
                value=None, unit="%", confidence=0.0,
                method="green_capex / capex (skipped — unit mismatch)",
                source_field="capex",
                note=(
                    f"Proxy skipped: capex is not absolute — "
                    f"{capex_reason}. "
                    f"Dividing USD by a percentage yields a dimensionless "
                    f"result that does not represent a valid share."
                ),
                proxy_used=False,
            )

        pct = (gcapex_val / capex_val) * 100.0
        return _build_proxy_block(
            value=pct, unit="%",
            confidence=PROXY_CONFIDENCE_HIGH,
            method="green_capex / capex × 100",
            source_field="green_capex + capex",
            note=(
                f"Derived: ({gcapex_val:,.2f} / {capex_val:,.2f}) × 100 "
                f"= {pct:.2f}%. Mathematical identity. "
                "Unit consistency verified: both operands are absolute USD."
            ),
        )

    # ── Strategy 2: renewable_energy_percent (% → % proxy) ───────────────
    renew_val = _normalized_value(data.get("renewable_energy_percent", {}))
    if renew_val is not None:
        return _build_proxy_block(
            value=renew_val, unit="%",
            confidence=PROXY_CONFIDENCE_MEDIUM,
            method="renewable_energy_percent as directional proxy",
            source_field="renewable_energy_percent",
            note=(
                f"Renewable energy share ({renew_val}%) used as directional "
                "proxy for green CapEx share. "
                "Both values are dimensionless percentages — no unit "
                "conversion needed. Indicative only; sector coefficients vary."
            ),
        )

    # ── Strategy 3: keyword signal ────────────────────────────────────────
    hit, kw = _keyword_hit(all_ctx, _GREEN_INVESTMENT_KEYWORDS)
    if hit:
        return _build_proxy_block(
            value=None, unit="%",
            confidence=PROXY_CONFIDENCE_LOW,
            method="green investment keyword detection",
            source_field=None,
            note=(
                f"Green investment activity signalled by '{kw}'. "
                "No percentage estimate possible without monetary figures."
            ),
        )

    return _no_proxy_block("No proxy available for green_capex_percent")


def _proxy_board_independence(data: dict[str, Any], all_ctx: str) -> dict[str, Any]:
    """
    Proxy for board_independence_percent.

    Strategy cascade:
      1. Keyword detection of independence-related language → LOW confidence
         structural signal. No numeric estimate is safe without actual counts.
      2. ESG governance committee presence → weak structural proxy.
    """
    hit, kw = _keyword_hit(all_ctx, _INDEPENDENT_DIRECTOR_KEYWORDS)
    if hit:
        return _build_proxy_block(
            value=None,
            unit="%",
            confidence=PROXY_CONFIDENCE_LOW,
            method="independent director keyword detection",
            source_field=None,
            note=(
                f"Board independence language detected ('{kw}'). "
                "Cannot estimate percentage without director count data. "
                "Structural governance signal only."
            ),
        )

    hit, kw = _keyword_hit(all_ctx, _ESG_GOVERNANCE_KEYWORDS)
    if hit:
        return _build_proxy_block(
            value=None,
            unit="%",
            confidence=PROXY_CONFIDENCE_LOW * 0.7,
            method="ESG governance committee keyword detection",
            source_field=None,
            note=(
                f"ESG governance structure signalled by '{kw}'. "
                "Weak proxy — existence of ESG committee does not confirm "
                "board independence level."
            ),
        )

    return _no_proxy_block(
        "No proxy available for board_independence_percent — "
        "no governance keywords detected in report"
    )


def _proxy_female_board_percent(data: dict[str, Any], all_ctx: str) -> dict[str, Any]:
    """
    Proxy for female_board_percent.

    Strategy cascade:
      1. Use female_employees_percent as a weak directional proxy
         (corporate culture signal, not a board-specific figure).
      2. Gender diversity keyword structural signal.
    """
    emp_pct = _normalized_value(data.get("female_employees_percent", {}))
    if emp_pct is not None:
        # Board % is typically lower than workforce % — apply a conservative
        # discount to avoid overstating board diversity.
        board_est = emp_pct * 0.75
        return _build_proxy_block(
            value=board_est,
            unit="%",
            confidence=PROXY_CONFIDENCE_LOW,
            method="female_employees_percent × 0.75 discount (cultural proxy)",
            source_field="female_employees_percent",
            note=(
                f"Board gender estimate: {emp_pct:.1f}% workforce female × 0.75 "
                f"= {board_est:.1f}%. "
                "Discount applied because board diversity typically lags workforce. "
                "Use for directional analysis only — not for compliance reporting."
            ),
        )

    hit, kw = _keyword_hit(all_ctx, _GENDER_DIVERSITY_KEYWORDS)
    if hit:
        return _build_proxy_block(
            value=None,
            unit="%",
            confidence=PROXY_CONFIDENCE_LOW,
            method="gender diversity keyword detection",
            source_field=None,
            note=(
                f"Gender diversity commitment signalled by '{kw}'. "
                "No numeric board composition estimate available."
            ),
        )

    return _no_proxy_block("No proxy available for female_board_percent")


def _proxy_female_employees_percent(
    data: dict[str, Any], all_ctx: str
) -> dict[str, Any]:
    """
    Proxy for female_employees_percent.

    Strategy cascade:
      1. If female_board_percent is known → use as directional proxy
         (board diversity often correlates with workforce diversity, but
         leads rather than follows — apply a 1.2× uplift).
      2. Gender diversity keyword signal.
    """
    board_pct = _normalized_value(data.get("female_board_percent", {}))
    if board_pct is not None:
        est = min(board_pct * 1.2, 100.0)
        return _build_proxy_block(
            value=est,
            unit="%",
            confidence=PROXY_CONFIDENCE_LOW,
            method="female_board_percent × 1.2 uplift (cultural proxy)",
            source_field="female_board_percent",
            note=(
                f"Workforce gender estimate: {board_pct:.1f}% board female × 1.2 "
                f"= {est:.1f}%. "
                "Indicative only — use for trend analysis, not reporting."
            ),
        )

    hit, kw = _keyword_hit(all_ctx, _GENDER_DIVERSITY_KEYWORDS)
    if hit:
        return _build_proxy_block(
            value=None,
            unit="%",
            confidence=PROXY_CONFIDENCE_LOW,
            method="gender diversity keyword detection",
            source_field=None,
            note=f"Gender diversity language detected ('{kw}'). No numeric estimate.",
        )

    return _no_proxy_block("No proxy available for female_employees_percent")


def _proxy_lost_time_injury_rate(
    data: dict[str, Any], all_ctx: str
) -> dict[str, Any]:
    """
    Proxy for lost_time_injury_rate.

    No numeric estimate is safe without actual incident counts.
    Strategy: detect safety program keywords → structural LOW-confidence signal.
    """
    hit, kw = _keyword_hit(all_ctx, _SAFETY_PROGRAM_KEYWORDS)
    if hit:
        return _build_proxy_block(
            value=None,
            unit="per million hours worked",
            confidence=PROXY_CONFIDENCE_LOW,
            method="safety program keyword detection",
            source_field=None,
            note=(
                f"Safety management activity signalled by '{kw}'. "
                "Cannot estimate LTIR without incident count and hours data. "
                "Active safety programme is a positive governance signal."
            ),
        )

    return _no_proxy_block(
        "No proxy available for lost_time_injury_rate — "
        "no safety-related language detected in report"
    )


def _proxy_total_employees(data: dict[str, Any], all_ctx: str) -> dict[str, Any]:
    """
    Proxy for total_employees.

    Strategy cascade:
      1. Keyword presence signals workforce reporting culture.
         No numeric estimate without explicit headcount.
    """
    hit, kw = _keyword_hit(all_ctx, _WORKFORCE_KEYWORDS)
    if hit:
        return _build_proxy_block(
            value=None,
            unit="employees",
            confidence=PROXY_CONFIDENCE_LOW,
            method="workforce mention keyword detection",
            source_field=None,
            note=(
                f"Workforce narrative detected ('{kw}'). "
                "Cannot estimate headcount from keyword presence alone. "
                "Consider manual extraction from 'About Us' or HR sections."
            ),
        )

    return _no_proxy_block(
        "No proxy available for total_employees — "
        "no workforce-related language detected"
    )


def _proxy_scope_3_emissions(data: dict[str, Any], all_ctx: str) -> dict[str, Any]:
    """
    Proxy for scope_3_emissions.

    Industry heuristic: Scope 3 emissions are typically 10–15× the
    combined Scope 1+2 for most sectors (GHGP research data).
    This is a rough order-of-magnitude estimate only.
    """
    s1 = _normalized_value(data.get("scope_1_emissions", {}))
    s2 = _normalized_value(data.get("scope_2_emissions", {}))

    if s1 is not None and s2 is not None:
        combined = s1 + s2
        # Mid-point of the 10–15× industry heuristic range
        estimated = combined * 12.0
        return _build_proxy_block(
            value=estimated,
            unit="tCO2e",
            confidence=PROXY_CONFIDENCE_MEDIUM,
            method="(Scope 1 + Scope 2) × 12 industry heuristic",
            source_field="scope_1_emissions + scope_2_emissions",
            note=(
                f"Industry heuristic: Scope 3 ≈ 10–15× (Scope 1+2). "
                f"Combined Scope 1+2 = {combined:,.0f} tCO2e × 12 "
                f"= {estimated:,.0f} tCO2e (estimated). "
                "Sector-specific multiplier may differ significantly. "
                "Use only for order-of-magnitude comparison."
            ),
        )

    if s1 is not None:
        estimated = s1 * 15.0
        return _build_proxy_block(
            value=estimated,
            unit="tCO2e",
            confidence=PROXY_CONFIDENCE_LOW,
            method="Scope 1 × 15 weak heuristic (Scope 2 missing)",
            source_field="scope_1_emissions",
            note=(
                f"Weak heuristic: Scope 3 ≈ 15× Scope 1 only "
                f"(Scope 2 not available). "
                f"Scope 1 = {s1:,.0f} tCO2e → estimate = {estimated:,.0f} tCO2e. "
                "Very low reliability — for directional use only."
            ),
        )

    return _no_proxy_block(
        "No proxy available for scope_3_emissions — "
        "Scope 1 and Scope 2 both missing; cannot apply industry heuristic"
    )


def _proxy_total_ghg_emissions(data: dict[str, Any], all_ctx: str) -> dict[str, Any]:
    """
    Proxy for total_ghg_emissions.

    Strategy: Sum whichever scope fields are available.
    If all three present → high confidence sum.
    If one missing   → medium confidence partial sum.
    """
    s1 = _normalized_value(data.get("scope_1_emissions", {}))
    s2 = _normalized_value(data.get("scope_2_emissions", {}))
    s3 = _normalized_value(data.get("scope_3_emissions", {}))

    available   = {k: v for k, v in {"S1": s1, "S2": s2, "S3": s3}.items() if v is not None}
    missing_cnt = 3 - len(available)

    if not available:
        return _no_proxy_block(
            "No proxy for total_ghg_emissions — all scope fields missing"
        )

    total = sum(available.values())
    scope_str = " + ".join(
        f"{k}={v:,.0f}" for k, v in available.items()
    )

    confidence = (
        PROXY_CONFIDENCE_HIGH   if missing_cnt == 0 else
        PROXY_CONFIDENCE_MEDIUM if missing_cnt == 1 else
        PROXY_CONFIDENCE_LOW
    )
    note_suffix = (
        "" if missing_cnt == 0 else
        f" ({missing_cnt} scope field(s) missing — total is a partial sum)"
    )

    return _build_proxy_block(
        value=total,
        unit="tCO2e",
        confidence=confidence,
        method=f"Sum of available scope fields: {', '.join(available.keys())}",
        source_field=", ".join(
            f"{k.lower()}_emissions" for k in available
        ),
        note=f"Partial sum: {scope_str} = {total:,.0f} tCO2e.{note_suffix}",
    )


def _proxy_renewable_energy_percent(
    data: dict[str, Any], all_ctx: str
) -> dict[str, Any]:
    """
    Proxy for renewable_energy_percent.

    Strategy: keyword detection only — cannot estimate a percentage
    without actual energy generation data.
    """
    hit, kw = _keyword_hit(all_ctx, _RENEWABLE_KEYWORDS)
    if hit:
        return _build_proxy_block(
            value=None,
            unit="%",
            confidence=PROXY_CONFIDENCE_LOW,
            method="renewable energy keyword detection",
            source_field=None,
            note=(
                f"Renewable energy activity signalled by '{kw}'. "
                "Cannot estimate share without total and renewable energy figures."
            ),
        )

    return _no_proxy_block(
        "No proxy for renewable_energy_percent — no renewable keyword detected"
    )


def _proxy_employee_turnover_rate(
    data: dict[str, Any], all_ctx: str
) -> dict[str, Any]:
    """
    Proxy for employee_turnover_rate.

    No reliable numeric proxy exists without actual departure counts.
    Strategy: detect retention language as a weak structural signal.
    """
    retention_kws: frozenset[str] = frozenset({
        "retention", "employee engagement", "talent retention",
        "turnover", "attrition", "voluntary departure",
    })
    hit, kw = _keyword_hit(all_ctx, retention_kws)
    if hit:
        return _build_proxy_block(
            value=None,
            unit="%",
            confidence=PROXY_CONFIDENCE_LOW,
            method="retention/turnover keyword detection",
            source_field=None,
            note=(
                f"Retention/turnover language detected ('{kw}'). "
                "Cannot estimate rate without headcount and departure figures."
            ),
        )

    return _no_proxy_block("No proxy available for employee_turnover_rate")


def _proxy_ceo_pay_ratio(data: dict[str, Any], all_ctx: str) -> dict[str, Any]:
    """
    Proxy for ceo_pay_ratio.

    No reliable numeric proxy. Detect executive pay language as signal.
    """
    pay_kws: frozenset[str] = frozenset({
        "executive compensation", "executive pay", "ceo compensation",
        "remuneration", "pay equity", "fair pay", "living wage",
    })
    hit, kw = _keyword_hit(all_ctx, pay_kws)
    if hit:
        return _build_proxy_block(
            value=None,
            unit="x (ratio)",
            confidence=PROXY_CONFIDENCE_LOW,
            method="executive compensation keyword detection",
            source_field=None,
            note=(
                f"Executive pay language detected ('{kw}'). "
                "Cannot estimate ratio without CEO and median salary data."
            ),
        )

    return _no_proxy_block("No proxy available for ceo_pay_ratio")


def _proxy_capex(data: dict[str, Any], all_ctx: str) -> dict[str, Any]:
    """
    Proxy for capex.

    Strategy: back-calculate from green_capex ÷ (green_capex_percent / 100).
    GUARD: green_capex must be absolute USD; green_capex_percent must be
    a valid percentage (data_type="percentage" is expected here).
    """
    gcapex_attr = data.get("green_capex", {})
    gpct_attr   = data.get("green_capex_percent", {})

    gcapex = _normalized_value(gcapex_attr)
    gpct   = _normalized_value(gpct_attr)

    if gcapex is not None and gpct is not None and gpct > 0:
        gcapex_ok, gcapex_reason = _is_absolute(gcapex_attr)

        if not gcapex_ok:
            return _build_proxy_block(
                value=None, unit="USD", confidence=0.0,
                method="green_capex / green_capex_percent (skipped — unit mismatch)",
                source_field="green_capex",
                note=(
                    f"Proxy skipped: green_capex is not absolute — "
                    f"{gcapex_reason}. "
                    f"Back-calculation requires a USD numerator."
                ),
                proxy_used=False,
            )

        estimated = gcapex / (gpct / 100.0)
        return _build_proxy_block(
            value=estimated, unit="USD",
            confidence=PROXY_CONFIDENCE_HIGH,
            method="green_capex / green_capex_percent (back-calculation)",
            source_field="green_capex + green_capex_percent",
            note=(
                f"Back-calculated: capex = {gcapex:,.2f} / ({gpct}% / 100) "
                f"= {estimated:,.2f} USD. Mathematical identity. "
                "Unit consistency verified: green_capex is absolute USD."
            ),
        )

    return _no_proxy_block(
        "No proxy available for capex — "
        "green_capex and green_capex_percent both unavailable "
        "for back-calculation"
    )

# ---------------------------------------------------------------------------
# Proxy dispatch table
# Maps field name → proxy inference function
# ---------------------------------------------------------------------------

_PROXY_DISPATCH: dict[str, Any] = {
    "green_capex":               _proxy_green_capex,
    "green_capex_percent":       _proxy_green_capex_percent,
    "board_independence_percent": _proxy_board_independence,
    "female_board_percent":      _proxy_female_board_percent,
    "female_employees_percent":  _proxy_female_employees_percent,
    "lost_time_injury_rate":     _proxy_lost_time_injury_rate,
    "total_employees":           _proxy_total_employees,
    "scope_3_emissions":         _proxy_scope_3_emissions,
    "total_ghg_emissions":       _proxy_total_ghg_emissions,
    "renewable_energy_percent":  _proxy_renewable_energy_percent,
    "employee_turnover_rate":    _proxy_employee_turnover_rate,
    "ceo_pay_ratio":             _proxy_ceo_pay_ratio,
    "capex":                     _proxy_capex,
}

# ---------------------------------------------------------------------------
# Non-disclosure risk detection
# ---------------------------------------------------------------------------

def _detect_non_disclosure_risks(data: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Scan all fields and emit risk signals for material non-disclosures.

    A non-disclosure risk is emitted when:
      - The field is "Not Mentioned" (original value), AND
      - The field is in the _NON_DISCLOSURE_RISK catalogue.

    Additionally, category-level patterns are detected:
      - All three scope fields missing → elevated Environmental risk
      - All governance fields missing  → Governance opacity risk

    Returns:
        List of risk signal dicts, sorted by severity (CRITICAL first).
    """
    signals: list[dict[str, Any]] = []
    severity_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}

    for field_name, attr in data.items():
        if not isinstance(attr, dict) or "value" not in attr:
            continue
        if not _is_missing(attr):
            continue
        if field_name not in _NON_DISCLOSURE_RISK:
            continue

        risk_level, rationale = _NON_DISCLOSURE_RISK[field_name]
        category = _FIELD_CATEGORY.get(field_name, "Unknown")

        signals.append(_build_risk_signal(
            field_name=field_name,
            risk_level=risk_level,
            rationale=rationale,
            category=category,
        ))

    # Category-level compound signals
    scope_fields = ["scope_1_emissions", "scope_2_emissions", "scope_3_emissions"]
    if all(_is_missing(data.get(f, {"value": NOT_MENTIONED})) for f in scope_fields):
        signals.append({
            "field":      "ALL_SCOPE_EMISSIONS",
            "category":   "Environmental",
            "risk_level": "CRITICAL",
            "rationale":  (
                "All three scope emission fields are undisclosed. "
                "Complete emissions non-disclosure is the highest greenwashing "
                "risk signal — the company cannot substantiate any climate claims."
            ),
        })

    gov_fields = ["board_independence_percent", "female_board_percent", "ceo_pay_ratio"]
    if all(_is_missing(data.get(f, {"value": NOT_MENTIONED})) for f in gov_fields):
        signals.append({
            "field":      "ALL_GOVERNANCE_METRICS",
            "category":   "Governance",
            "risk_level": "HIGH",
            "rationale":  (
                "All board-level governance metrics are undisclosed. "
                "Complete governance opacity is a significant investor risk signal."
            ),
        })

    signals.sort(key=lambda s: severity_order.get(s["risk_level"], 99))
    return signals


# ---------------------------------------------------------------------------
# Proxy summary builder
# ---------------------------------------------------------------------------

def _build_proxy_summary(
    data: dict[str, Any],
    risk_signals: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Build a summary of the proxy handling pass.

    Returns:
        {
            "total_fields"        : int,
            "originally_missing"  : int,
            "proxies_applied"     : int,
            "proxies_with_value"  : int,
            "proxies_keyword_only": int,
            "no_proxy_possible"   : int,
            "risk_signals_count"  : int,
            "critical_risks"      : int,
            "high_risks"          : int,
            "field_proxy_status"  : { field_name: method }
        }
    """
    total = originally_missing = proxies_applied = 0
    proxies_with_value = proxies_keyword_only = no_proxy = 0
    field_proxy_status: dict[str, str] = {}

    for field_name, attr in data.items():
        if not isinstance(attr, dict) or "value" not in attr:
            continue
        total += 1
        proxy = attr.get("proxy", {})

        if _is_missing(attr):
            originally_missing += 1

        if proxy.get("proxy_used"):
            proxies_applied += 1
            method = proxy.get("method", "unknown")
            field_proxy_status[field_name] = method
            if proxy.get("value") is not None:
                proxies_with_value += 1
            else:
                proxies_keyword_only += 1
        elif proxy:
            no_proxy += 1
            field_proxy_status[field_name] = "no_proxy"

    critical = sum(1 for s in risk_signals if s["risk_level"] == "CRITICAL")
    high     = sum(1 for s in risk_signals if s["risk_level"] == "HIGH")

    return {
        "total_fields":         total,
        "originally_missing":   originally_missing,
        "proxies_applied":      proxies_applied,
        "proxies_with_value":   proxies_with_value,
        "proxies_keyword_only": proxies_keyword_only,
        "no_proxy_possible":    no_proxy,
        "risk_signals_count":   len(risk_signals),
        "critical_risks":       critical,
        "high_risks":           high,
        "field_proxy_status":   field_proxy_status,
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def handle_missing_data(cleaned: dict[str, Any]) -> dict[str, Any]:
    """
    Handle missing ESG data using proxy inference and non-disclosure detection.

    This function operates on the output of data_cleaner.clean_esg_data().
    It does NOT modify any existing key — it only ADDS:
      - A "proxy" sub-key to each field
      - A "non_disclosure_risks" key at the top level
      - A "proxy_summary" key at the top level

    Full pipeline position:
        esg_extractor.extract_esg_attributes()
                ↓
        data_cleaner.clean_esg_data()
                ↓
        proxy_handler.handle_missing_data()   ← this function

    Output schema per field (existing keys untouched):
        {
            "value"      : <original>,
            "unit"       : <original>,
            "confidence" : float,
            "context"    : str,
            "normalized" : { ... },          ← from data_cleaner
            "proxy"      : {                 ← ADDED by this function
                "value"       : float | None,
                "unit"        : str,
                "confidence"  : float,
                "proxy_used"  : bool,
                "method"      : str,
                "source_field": str | None,
                "note"        : str
            }
        }

    Top-level additions:
        "non_disclosure_risks" : list of risk signal dicts
        "proxy_summary"        : summary statistics

    Args:
        cleaned: Output of data_cleaner.clean_esg_data().

    Returns:
        New dict with proxy blocks and risk signals added.
        Original + normalized data are untouched.

    Raises:
        Never raises — per-field errors are caught and logged.
    """
    app_logger.info("handle_missing_data | starting proxy inference pass")

    # Build the global context string once — used by all proxy functions
    all_ctx = _all_contexts(cleaned)

    result: dict[str, Any] = {}

    for field_name, attr in cleaned.items():

        # Pass through non-field keys
        if not isinstance(attr, dict) or "value" not in attr:
            result[field_name] = attr
            continue

        attr = dict(attr)   # shallow copy — never mutate the input

        # Only run proxy inference for missing fields
        if not _is_missing(attr):
            attr["proxy"] = _build_proxy_block(
                value=None,
                unit="",
                confidence=0.0,
                method="not required",
                source_field=None,
                note="field has an original value; proxy not needed",
                proxy_used=False,
            )
            result[field_name] = attr
            continue

        # Dispatch to the field-specific proxy function
        proxy_fn = _PROXY_DISPATCH.get(field_name)
        try:
            if proxy_fn is not None:
                attr["proxy"] = proxy_fn(cleaned, all_ctx)
            else:
                attr["proxy"] = _no_proxy_block(
                    f"No proxy strategy defined for '{field_name}'"
                )
        except Exception as exc:
            app_logger.error(
                f"handle_missing_data | field={field_name} | proxy error | {exc}"
            )
            attr["proxy"] = _no_proxy_block(
                f"Proxy inference failed with error: {exc}"
            )

        result[field_name] = attr

        proxy = attr["proxy"]
        app_logger.debug(
            f"handle_missing_data | {field_name} | "
            f"proxy_used={proxy['proxy_used']} | "
            f"value={proxy['value']} | "
            f"confidence={proxy['confidence']}"
        )

    # Non-disclosure risk detection across all fields
    risk_signals = _detect_non_disclosure_risks(cleaned)
    result["non_disclosure_risks"] = risk_signals

    # Summary
    result["proxy_summary"] = _build_proxy_summary(result, risk_signals)

    summary = result["proxy_summary"]
    app_logger.info(
        f"handle_missing_data | complete | "
        f"missing={summary['originally_missing']} | "
        f"proxies_applied={summary['proxies_applied']} | "
        f"with_value={summary['proxies_with_value']} | "
        f"critical_risks={summary['critical_risks']}"
    )
    return result