"""
ESG Data Cleaning, Normalization & Validation Engine
-----------------------------------------------------
ESG Fraud Detection System

Upgrades over previous version:
  - Context validation layer     : rejects values whose source sentence
                                   does not match the field's semantic domain
  - Scale detection              : reads "million / billion / thousand" from
                                   context and applies the correct multiplier
                                   even when the extractor missed it
  - Attribute-specific rules     : per-field acceptance / rejection criteria
  - Validation metadata          : every normalized block carries
                                   validation_status ∈ {valid, rejected, uncertain}
  - Safe uncertain handling      : ambiguous data is never forced into a value

Design principle:
    Incorrect data is worse than missing data.

Public API (unchanged from previous version):
    normalize_units(data: dict)    -> dict
    normalize_currency(data: dict) -> dict
    clean_esg_data(data: dict)     -> dict
"""

import re
from typing import Any, Optional
from utils.logger import app_logger

# ---------------------------------------------------------------------------
# Sentinel
# ---------------------------------------------------------------------------

NOT_MENTIONED: str = "Not Mentioned"

# ---------------------------------------------------------------------------
# Validation status constants
# ---------------------------------------------------------------------------

STATUS_VALID     = "valid"
STATUS_REJECTED  = "rejected"
STATUS_UNCERTAIN = "uncertain"

# ---------------------------------------------------------------------------
# Scale multiplier table
# Used by _detect_scale_from_context() to fix extractor misses.
# ---------------------------------------------------------------------------

_SCALE_WORDS: dict[str, float] = {
    "trillion": 1_000_000_000_000.0,
    "billion":  1_000_000_000.0,
    "bn":       1_000_000_000.0,
    "million":  1_000_000.0,
    "mn":       1_000_000.0,
    "thousand": 1_000.0,
    "k":        1_000.0,
    # Emission mass scales
    "gt":       1_000_000_000.0,
    "mt":       1_000_000.0,
    "kt":       1_000.0,
}

# Compiled pattern — matches a scale word preceded by a digit or space
_SCALE_RE = re.compile(
    r'\b(?P<scale>' + '|'.join(re.escape(k) for k in _SCALE_WORDS) + r')\b',
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Unit conversion tables (unchanged from previous version)
# ---------------------------------------------------------------------------

_EMISSION_TO_TONNES: dict[str, float] = {
    "gt": 1_000_000_000.0, "mt": 1_000_000.0, "kt": 1_000.0,
    "tco2e": 1.0, "tco2": 1.0, "co2e": 1.0,
    "tonnes": 1.0, "tons": 1.0, "t": 1.0,
}

_ENERGY_TO_MWH: dict[str, float] = {
    "twh": 1_000_000.0, "gwh": 1_000.0, "mwh": 1.0, "kwh": 0.001,
    "pj": 277_777.778, "tj": 277.778, "gj": 0.277778,
    "mj": 0.000277778, "kj": 2.77778e-7,
}

_CURRENCY_TO_USD: dict[str, float] = {
    "usd": 1.0, "$": 1.0, "us$": 1.0,
    "eur": 1.08, "€": 1.08,
    "gbp": 1.27, "£": 1.27,
    "jpy": 0.0067, "cny": 0.14, "inr": 0.012,
    "aud": 0.65,  "cad": 0.74, "chf": 1.13,
    "krw": 0.00075, "brl": 0.20,
}
# ---------------------------------------------------------------------------
# Sanity thresholds — realistic upper bounds per field
# Values exceeding these are almost certainly extraction errors.
#
# Rationale for each limit:
#   lost_time_injury_rate : industry max is ~50/million hours; 1000 is
#                           already 20× the worst recorded rates
#   ceo_pay_ratio         : highest ever recorded is ~5000:1 (US, 2022);
#                           10000 allows headroom without accepting garbage
#   employee_turnover_rate: 200% is extreme but theoretically possible in
#                           seasonal industries; above that is extraction noise
#   board_independence_*  : hard cap at 100% (it is a percentage)
#   female_*_percent      : hard cap at 100%
#   renewable_energy_*    : hard cap at 100%
#   green_capex_percent   : hard cap at 100%
# ---------------------------------------------------------------------------

_SANITY_THRESHOLDS: dict[str, dict[str, Any]] = {
    "lost_time_injury_rate": {
        "max": 1_000.0,
        "unit": "per million hours worked",
        "reason": (
            "Industry maximum is ~50 per million hours worked; "
            "values above 1,000 are not physically plausible and "
            "indicate an extraction error (e.g. a water-volume or "
            "revenue figure misclassified as an injury rate)"
        ),
    },
    "ceo_pay_ratio": {
        "max": 10_000.0,
        "unit": "x",
        "reason": (
            "Highest recorded CEO pay ratio is ~5,000:1; "
            "values above 10,000 indicate an extraction error"
        ),
    },
    "employee_turnover_rate": {
        "max": 200.0,
        "unit": "%",
        "reason": (
            "Turnover above 200% is not plausible for an annual rate; "
            "likely a headcount or revenue figure misclassified as turnover"
        ),
    },
    "board_independence_percent": {
        "max": 100.0,
        "unit": "%",
        "reason": "Percentage cannot exceed 100%",
    },
    "female_board_percent": {
        "max": 100.0,
        "unit": "%",
        "reason": "Percentage cannot exceed 100%",
    },
    "female_employees_percent": {
        "max": 100.0,
        "unit": "%",
        "reason": "Percentage cannot exceed 100%",
    },
    "renewable_energy_percent": {
        "max": 100.0,
        "unit": "%",
        "reason": "Percentage cannot exceed 100%",
    },
    "green_capex_percent": {
        "max": 100.0,
        "unit": "%",
        "reason": "Percentage cannot exceed 100%",
    },
}


def _apply_sanity_threshold(
    field_name: str,
    norm_block: dict[str, Any],
) -> dict[str, Any]:
    """
    Apply field-specific sanity thresholds to a normalized block.

    Called AFTER unit normalization, BEFORE the block is stored on the
    field dict. Modifies only the normalized block — raw "value" and
    "unit" keys on the field are never touched.

    If the normalized value exceeds the field's realistic maximum:
      - normalized["value"]             → set to None
      - normalized["validation_status"] → set to "rejected"
      - normalized["note"]              → prepend a threshold warning

    Fields not in _SANITY_THRESHOLDS are returned unchanged.

    Args:
        field_name : ESG field key.
        norm_block : The "normalized" dict built by a _norm_* function.

    Returns:
        The (possibly updated) normalized block dict.
    """
    threshold = _SANITY_THRESHOLDS.get(field_name)
    if threshold is None:
        return norm_block                           # field has no threshold

    value = norm_block.get("value")
    if value is None:
        return norm_block                           # already null — nothing to check

    max_val = threshold["max"]
    if value <= max_val:
        return norm_block                           # within bounds — no change

    # Value exceeds realistic threshold — reject it
    existing_note = norm_block.get("note", "")
    warning = (
        f"Value exceeds realistic threshold "
        f"({value:,.4g} > max {max_val:,} {threshold['unit']}): "
        f"{threshold['reason']}"
    )
    updated_note = "; ".join(filter(None, [warning, existing_note]))

    norm_block = dict(norm_block)                   # shallow copy
    norm_block["value"]             = None
    norm_block["validation_status"] = STATUS_REJECTED
    norm_block["note"]              = updated_note

    app_logger.warning(
        f"_apply_sanity_threshold | {field_name} | "
        f"REJECTED value={value} exceeds max={max_val}"
    )
    return norm_block
# ---------------------------------------------------------------------------
# Field classification sets (unchanged)
# ---------------------------------------------------------------------------

_EMISSION_FIELDS: frozenset[str] = frozenset({
    "scope_1_emissions", "scope_2_emissions",
    "scope_3_emissions", "total_ghg_emissions",
})
_ENERGY_FIELDS:    frozenset[str] = frozenset({"energy_consumption"})
_PERCENT_FIELDS:   frozenset[str] = frozenset({
    "renewable_energy_percent", "female_employees_percent",
    "employee_turnover_rate",   "board_independence_percent",
    "female_board_percent",     "green_capex_percent",
})
_HEADCOUNT_FIELDS: frozenset[str] = frozenset({"total_employees"})
_RATE_FIELDS:      frozenset[str] = frozenset({"lost_time_injury_rate", "ceo_pay_ratio"})
_CURRENCY_FIELDS:  frozenset[str] = frozenset({"total_revenue", "capex", "green_capex"})

# ---------------------------------------------------------------------------
# Context keyword sets — drive the validation layer
# Each entry is (required_any, forbidden_any):
#   required_any  : at least one keyword must appear in context
#   forbidden_any : if any of these appear AND required missing → reject
# ---------------------------------------------------------------------------

_CTX_RULES: dict[str, dict[str, tuple[str, ...]]] = {
    "total_employees": {
        "required": (
            "employee", "employees", "workforce", "headcount",
            "staff", "fte", "personnel", "workers",
        ),
        "forbidden": (
            "gender", "female", "women", "male", "diversity",
            "turnover", "attrition", "board", "director",
        ),
    },
    "female_employees_percent": {
        "required": (
            "female", "women", "gender", "workforce",
            "employee", "diversity",
        ),
        "forbidden": ("board", "director", "executive"),
    },
    "female_board_percent": {
        "required": (
            "board", "director", "directors", "governance",
            "female", "women", "gender",
        ),
        "forbidden": ("employee", "workforce", "headcount"),
    },
    "board_independence_percent": {
        "required": (
            "independent", "board", "director", "non-executive",
            "governance",
        ),
        "forbidden": ("employee", "workforce"),
    },
    "lost_time_injury_rate": {
        "required": (
            "injury", "injuries", "safety", "ltir", "ltifr",
            "lti", "incident", "accident", "recordable",
        ),
        "forbidden": (
            "water", "energy", "emission", "revenue", "revenue",
            "capex", "board", "gender",
        ),
    },
    "total_revenue": {
        "required": (
            "revenue", "sales", "turnover", "income",
            "net revenue", "total revenue",
        ),
        "forbidden": ("emission", "energy", "employee", "board"),
    },
    "capex": {
        "required": (
            "capital expenditure", "capex", "ppe",
            "property, plant", "investment",
        ),
        "forbidden": ("emission", "employee", "board", "injury"),
    },
    "green_capex": {
        "required": (
            "green", "sustainable", "climate", "low-carbon",
            "taxonomy", "environmental", "capex", "capital",
        ),
        "forbidden": ("employee", "board", "injury"),
    },
    "scope_1_emissions": {
        "required": (
            "scope 1", "scope i", "direct emission",
            "direct ghg", "stationary combustion",
        ),
        "forbidden": ("scope 2", "scope 3", "scope ii", "scope iii"),
    },
    "scope_2_emissions": {
        "required": (
            "scope 2", "scope ii", "indirect emission",
            "electricity", "purchased electricity",
        ),
        "forbidden": ("scope 1", "scope 3", "scope i", "scope iii"),
    },
    "scope_3_emissions": {
        "required": (
            "scope 3", "scope iii", "value chain",
            "supply chain", "upstream", "downstream",
        ),
        "forbidden": ("scope 1", "scope 2", "scope i", "scope ii"),
    },
    "total_ghg_emissions": {
        "required": (
            "total", "ghg", "greenhouse gas", "carbon",
            "combined", "aggregate", "gross",
        ),
        "forbidden": (),
    },
    "energy_consumption": {
        "required": (
            "energy", "electricity", "fuel", "consumption",
            "kwh", "mwh", "gwh", "twh", "gj",
        ),
        "forbidden": ("emission", "co2", "ghg", "board", "employee"),
    },
    "renewable_energy_percent": {
        "required": (
            "renewable", "clean energy", "solar", "wind",
            "green energy", "low-carbon energy",
        ),
        "forbidden": ("fossil", "coal", "oil", "gas"),
    },
    "employee_turnover_rate": {
        "required": (
            "turnover", "attrition", "retention",
            "voluntary", "departure",
        ),
        "forbidden": ("board", "director", "injury", "emission"),
    },
    "ceo_pay_ratio": {
        "required": (
            "ceo", "chief executive", "pay ratio",
            "compensation ratio", "executive pay",
        ),
        "forbidden": ("employee count", "workforce size", "injury"),
    },
}

# Minimum confidence threshold — below this we mark as uncertain
_MIN_CONFIDENCE: float = 0.40

# ---------------------------------------------------------------------------
# Internal shared helpers
# ---------------------------------------------------------------------------

def _is_missing(attr: dict[str, Any]) -> bool:
    return attr.get("value") == NOT_MENTIONED


def _is_percent_unit(attr: dict[str, Any]) -> bool:
    unit = str(attr.get("unit", "")).strip().lower()
    return unit in ("%", "percent", "proportion")


def _clean_unit(raw: str) -> str:
    return raw.strip().lower()


def _to_float(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _normalized_block(
    value: Optional[float],
    unit: str,
    data_type: str,
    original_value: Any,
    original_unit: str,
    note: str = "",
    validation_status: str = STATUS_VALID,
) -> dict[str, Any]:
    """
    Build the standard normalized sub-dict.

    Schema (backward-compatible — only adds validation_status):
        {
            "value"            : float | None,
            "unit"             : str,
            "data_type"        : "absolute" | "percentage" | "headcount"
                                 | "rate" | "unknown",
            "original_value"   : <raw value — never changed>,
            "original_unit"    : <raw unit  — never changed>,
            "note"             : str,
            "validation_status": "valid" | "rejected" | "uncertain"
        }
    """
    return {
        "value":             round(value, 6) if value is not None else None,
        "unit":              unit,
        "data_type":         data_type,
        "original_value":    original_value,
        "original_unit":     original_unit,
        "note":              note,
        "validation_status": validation_status,
    }

# ---------------------------------------------------------------------------
# Context validation layer
# ---------------------------------------------------------------------------

def _validate_context(
    field_name: str,
    attr: dict[str, Any],
) -> tuple[str, str]:
    """
    Validate whether the extraction context is semantically consistent
    with what the field is supposed to measure.

    Algorithm:
      1. Pull the context sentence from the attribute.
      2. Look up the field's required and forbidden keyword sets.
      3. If none of the required keywords appear → REJECTED.
      4. If a forbidden keyword appears AND no required keyword → REJECTED.
      5. If confidence is below _MIN_CONFIDENCE → UNCERTAIN.
      6. Otherwise → VALID.

    Args:
        field_name : ESG field key (e.g. "total_employees").
        attr       : Raw attribute dict from esg_extractor.

    Returns:
        (validation_status, note) — both strings.
    """
    # Fields with no context rules are passed through
    if field_name not in _CTX_RULES:
        return STATUS_VALID, ""

    context    = attr.get("context", "").lower()
    confidence = float(attr.get("confidence", 1.0))
    rules      = _CTX_RULES[field_name]
    required   = rules.get("required", ())
    forbidden  = rules.get("forbidden", ())

    # No context at all — treat as uncertain rather than rejected
    if not context.strip():
        return STATUS_UNCERTAIN, "no source context available for validation"

    has_required = any(kw in context for kw in required)
    has_forbidden = any(kw in context for kw in forbidden)

    if not has_required:
        note = (
            f"context mismatch — context does not contain any required "
            f"keyword for '{field_name}'; possible extraction error"
        )
        return STATUS_REJECTED, note

    if has_forbidden and not has_required:
        note = (
            f"context mismatch — forbidden keyword detected in context "
            f"for '{field_name}'"
        )
        return STATUS_REJECTED, note

    if confidence < _MIN_CONFIDENCE:
        note = (
            f"low extraction confidence ({confidence:.2f} < {_MIN_CONFIDENCE}); "
            f"value is uncertain"
        )
        return STATUS_UNCERTAIN, note

    return STATUS_VALID, ""


def _check_headcount_not_percent(attr: dict[str, Any]) -> tuple[str, str]:
    """
    Specific rule: total_employees must never be a percentage value.
    Catches the case where gender distribution (100%) is misclassified
    as a headcount.
    """
    if _is_percent_unit(attr):
        return (
            STATUS_REJECTED,
            "unit is '%' — percentage value cannot represent employee headcount; "
            "likely a gender or turnover distribution misclassified as headcount",
        )
    return STATUS_VALID, ""


def _check_revenue_scale(attr: dict[str, Any]) -> tuple[str, str]:
    """
    Specific rule: total_revenue / capex / green_capex should carry
    a scale word (million/billion) in context. Without it the value is
    flagged as uncertain because revenue figures in the single-digit range
    are implausible for reporting companies.
    """
    context = attr.get("context", "").lower()
    raw_val = _to_float(attr.get("value"))

    # If the value is already large (> 100k) it has been scaled correctly
    if raw_val is not None and raw_val > 100_000:
        return STATUS_VALID, ""

    has_scale = bool(_SCALE_RE.search(context))
    currency_present = any(c in context for c in _CURRENCY_TO_USD)

    if not has_scale:
        return (
            STATUS_UNCERTAIN,
            "no scale word (million/billion) detected in context; "
            "value may be unscaled — treat with caution",
        )
    if not currency_present:
        return (
            STATUS_UNCERTAIN,
            "no currency symbol detected in context; "
            "currency assumption required",
        )
    return STATUS_VALID, ""

# ---------------------------------------------------------------------------
# Scale detection & correction
# ---------------------------------------------------------------------------

def _detect_scale_from_context(context: str) -> Optional[float]:
    """
    Scan the context sentence for scale words and return the first
    multiplier found.

    This fixes cases where the extractor captured "43 USD" from a sentence
    that actually reads "43 billion USD" — the scale word was present but
    was not captured into the numeric value.

    Args:
        context: Source sentence from the attribute.

    Returns:
        Multiplier float (e.g. 1_000_000_000) or None if no scale word found.
    """
    m = _SCALE_RE.search(context)
    if m:
        return _SCALE_WORDS.get(m.group("scale").lower())
    return None


def _apply_context_scale(
    value: float,
    attr: dict[str, Any],
    already_scaled_threshold: float = 100_000.0,
) -> tuple[float, str]:
    """
    Apply a scale multiplier from context IF the value appears unscaled.

    Heuristic: if value < already_scaled_threshold AND context contains a
    scale word, multiply. If value is already large, do not double-scale.

    Args:
        value                   : Current numeric value.
        attr                    : Full attribute dict.
        already_scaled_threshold: Values above this are assumed already scaled.

    Returns:
        (corrected_value, note_string)
    """
    if value >= already_scaled_threshold:
        return value, ""

    context = attr.get("context", "").lower()
    multiplier = _detect_scale_from_context(context)

    if multiplier is None:
        return value, ""

    corrected = value * multiplier
    note = (
        f"scale correction applied from context: "
        f"×{multiplier:,.0f} "
        f"(original extractor value: {value})"
    )
    return corrected, note

# ---------------------------------------------------------------------------
# Per-type normalizers (extended with validation)
# ---------------------------------------------------------------------------

def _norm_emission(attr: dict[str, Any], field_name: str) -> dict[str, Any]:
    """
    Normalize emission field to tCO2e with context validation.

    Extra rule:
      - If unit = "%" → data_type = "percentage", not usable for
        emission intensity calculations.
    """
    attr = dict(attr)
    orig_val  = attr.get("value")
    orig_unit = _clean_unit(str(attr.get("unit", "")))

    if _is_missing(attr):
        attr["normalized"] = _normalized_block(
            None, "tCO2e", "absolute", orig_val, orig_unit,
            note="not found in source document",
            validation_status=STATUS_REJECTED,
        )
        return attr

    # Percentage form — distribution, not absolute emissions
    if _is_percent_unit(attr):
        fval = _to_float(orig_val)
        attr["normalized"] = _normalized_block(
            fval, "%", "percentage", orig_val, orig_unit,
            note=(
                "percentage value — represents share of total emissions; "
                "NOT usable for emission intensity calculations; "
                "do not convert to absolute tonnes without total GHG figure"
            ),
            validation_status=STATUS_UNCERTAIN,
        )
        return attr

    # Context validation
    vstatus, vnote = _validate_context(field_name, attr)
    if vstatus == STATUS_REJECTED:
        attr["normalized"] = _normalized_block(
            None, "tCO2e", "absolute", orig_val, orig_unit,
            note=vnote,
            validation_status=STATUS_REJECTED,
        )
        return attr

    fval = _to_float(orig_val)
    if fval is None:
        attr["normalized"] = _normalized_block(
            None, "tCO2e", "absolute", orig_val, orig_unit,
            note="value could not be parsed as a number",
            validation_status=STATUS_UNCERTAIN,
        )
        return attr

    # Scale correction from context (catches extractor misses)
    fval, scale_note = _apply_context_scale(fval, attr)

    # Unit conversion
    multiplier = _EMISSION_TO_TONNES.get(orig_unit)
    if multiplier is not None:
        converted  = fval * multiplier
        conv_note  = (
            "" if multiplier == 1.0
            else f"converted from {orig_unit} to tCO2e (×{multiplier:g})"
        )
    else:
        converted = fval
        conv_note = f"unit '{orig_unit}' not in conversion table; stored without conversion"

    notes = "; ".join(filter(None, [scale_note, conv_note, vnote]))

    attr["normalized"] = _normalized_block(
        converted, "tCO2e", "absolute", orig_val, orig_unit,
        note=notes,
        validation_status=vstatus,
    )
    attr["normalized"] = _apply_sanity_threshold(field_name, attr["normalized"])
    return attr


def _norm_energy(attr: dict[str, Any], field_name: str) -> dict[str, Any]:
    """Normalize energy field to MWh with context validation."""
    attr = dict(attr)
    orig_val  = attr.get("value")
    orig_unit = _clean_unit(str(attr.get("unit", "")))

    if _is_missing(attr):
        attr["normalized"] = _normalized_block(
            None, "MWh", "absolute", orig_val, orig_unit,
            note="not found in source document",
            validation_status=STATUS_REJECTED,
        )
        return attr

    if _is_percent_unit(attr):
        fval = _to_float(orig_val)
        attr["normalized"] = _normalized_block(
            fval, "%", "percentage", orig_val, orig_unit,
            note="percentage value — represents share of energy mix; not converted to MWh",
            validation_status=STATUS_UNCERTAIN,
        )
        return attr

    vstatus, vnote = _validate_context(field_name, attr)
    if vstatus == STATUS_REJECTED:
        attr["normalized"] = _normalized_block(
            None, "MWh", "absolute", orig_val, orig_unit,
            note=vnote,
            validation_status=STATUS_REJECTED,
        )
        return attr

    fval = _to_float(orig_val)
    if fval is None:
        attr["normalized"] = _normalized_block(
            None, "MWh", "absolute", orig_val, orig_unit,
            note="value could not be parsed as a number",
            validation_status=STATUS_UNCERTAIN,
        )
        return attr

    fval, scale_note = _apply_context_scale(fval, attr)

    multiplier = _ENERGY_TO_MWH.get(orig_unit)
    if multiplier is not None:
        converted = fval * multiplier
        conv_note = (
            "" if multiplier == 1.0
            else f"converted from {orig_unit} to MWh (×{multiplier:g})"
        )
    else:
        converted = fval
        conv_note = f"unit '{orig_unit}' not in conversion table; stored without conversion"

    notes = "; ".join(filter(None, [scale_note, conv_note, vnote]))
    attr["normalized"] = _normalized_block(
        converted, "MWh", "absolute", orig_val, orig_unit,
        note=notes,
        validation_status=vstatus,
    )
    attr["normalized"] = _apply_sanity_threshold(field_name, attr["normalized"])
    return attr


def _norm_percent(attr: dict[str, Any], field_name: str) -> dict[str, Any]:
    """
    Validate and tag percentage fields.

    Rules:
      - [0, 1]   → decimal form, convert to [0, 100].
      - (1, 100] → already correct.
      - > 100    → implausible, discarded.
      - NEVER converted to absolute values.
    """
    attr = dict(attr)
    orig_val  = attr.get("value")
    orig_unit = _clean_unit(str(attr.get("unit", "")))

    if _is_missing(attr):
        attr["normalized"] = _normalized_block(
            None, "%", "percentage", orig_val, orig_unit,
            note="not found in source document",
            validation_status=STATUS_REJECTED,
        )
        return attr

    vstatus, vnote = _validate_context(field_name, attr)
    if vstatus == STATUS_REJECTED:
        attr["normalized"] = _normalized_block(
            None, "%", "percentage", orig_val, orig_unit,
            note=vnote,
            validation_status=STATUS_REJECTED,
        )
        return attr

    fval = _to_float(orig_val)
    if fval is None:
        attr["normalized"] = _normalized_block(
            None, "%", "percentage", orig_val, orig_unit,
            note="value could not be parsed as a number",
            validation_status=STATUS_UNCERTAIN,
        )
        return attr

    conv_note = ""
    if 0.0 <= fval <= 1.0:
        fval = round(fval * 100, 4)
        conv_note = "converted from decimal form (0–1) to percentage (0–100)"
    elif fval > 100.0:
        attr["normalized"] = _normalized_block(
            None, "%", "percentage", orig_val, orig_unit,
            note=f"implausible value {orig_val} > 100%; discarded",
            validation_status=STATUS_REJECTED,
        )
        return attr

    notes = "; ".join(filter(None, [conv_note, vnote]))
    attr["normalized"] = _normalized_block(
        fval, "%", "percentage", orig_val, orig_unit,
        note=notes,
        validation_status=vstatus,
    )
    attr["normalized"] = _apply_sanity_threshold(field_name, attr["normalized"])
    return attr


def _norm_headcount(attr: dict[str, Any], field_name: str) -> dict[str, Any]:
    """
    Validate headcount fields.

    Extra rules:
      - Reject if unit is "%" (gender distribution misclassified as count).
      - Reject if context contains distribution keywords.
      - Flag if count is unrealistically small or large.
    """
    attr = dict(attr)
    orig_val  = attr.get("value")
    orig_unit = _clean_unit(str(attr.get("unit", "")))

    if _is_missing(attr):
        attr["normalized"] = _normalized_block(
            None, "employees", "headcount", orig_val, orig_unit,
            note="not found in source document",
            validation_status=STATUS_REJECTED,
        )
        return attr

    # Rule: percentage cannot be a headcount
    pct_status, pct_note = _check_headcount_not_percent(attr)
    if pct_status == STATUS_REJECTED:
        attr["normalized"] = _normalized_block(
            None, "employees", "headcount", orig_val, orig_unit,
            note=pct_note,
            validation_status=STATUS_REJECTED,
        )
        return attr

    # Context validation
    vstatus, vnote = _validate_context(field_name, attr)
    if vstatus == STATUS_REJECTED:
        attr["normalized"] = _normalized_block(
            None, "employees", "headcount", orig_val, orig_unit,
            note=vnote,
            validation_status=STATUS_REJECTED,
        )
        return attr

    fval = _to_float(orig_val)
    if fval is None:
        attr["normalized"] = _normalized_block(
            None, "employees", "headcount", orig_val, orig_unit,
            note="value could not be parsed",
            validation_status=STATUS_UNCERTAIN,
        )
        return attr

    range_note = ""
    if fval < 10:
        range_note = f"suspiciously low headcount ({fval}); verify against source"
        vstatus = STATUS_UNCERTAIN
    elif fval > 3_000_000:
        range_note = f"suspiciously high headcount ({fval}); verify against source"
        vstatus = STATUS_UNCERTAIN

    notes = "; ".join(filter(None, [range_note, vnote]))
    attr["normalized"] = _normalized_block(
        round(fval), "employees", "headcount", orig_val, orig_unit,
        note=notes,
        validation_status=vstatus,
    )
    attr["normalized"] = _apply_sanity_threshold(field_name, attr["normalized"])
    return attr


def _norm_rate(attr: dict[str, Any], field_name: str) -> dict[str, Any]:
    """
    Validate rate and ratio fields.

    Extra rules:
      - Reject if context is unrelated (e.g. water usage for injury rate).
      - Flag unusually high values.
    """
    attr = dict(attr)
    orig_val  = attr.get("value")
    orig_unit = _clean_unit(str(attr.get("unit", "")))
    canonical = orig_unit or "rate"

    if _is_missing(attr):
        attr["normalized"] = _normalized_block(
            None, canonical, "rate", orig_val, orig_unit,
            note="not found in source document",
            validation_status=STATUS_REJECTED,
        )
        return attr

    vstatus, vnote = _validate_context(field_name, attr)
    if vstatus == STATUS_REJECTED:
        attr["normalized"] = _normalized_block(
            None, canonical, "rate", orig_val, orig_unit,
            note=vnote,
            validation_status=STATUS_REJECTED,
        )
        return attr

    fval = _to_float(orig_val)
    if fval is None:
        attr["normalized"] = _normalized_block(
            None, canonical, "rate", orig_val, orig_unit,
            note="value could not be parsed",
            validation_status=STATUS_UNCERTAIN,
        )
        return attr

    range_note = ""
    if field_name == "lost_time_injury_rate" and fval > 100:
        range_note = (
            f"high injury rate ({fval}); expected per million hours worked — "
            "verify units in source document"
        )
        vstatus = STATUS_UNCERTAIN
    if field_name == "ceo_pay_ratio" and fval > 10_000:
        range_note = f"unusually high CEO pay ratio ({fval}); verify against source"
        vstatus = STATUS_UNCERTAIN

    notes = "; ".join(filter(None, [range_note, vnote]))
    attr["normalized"] = _normalized_block(
        fval, canonical, "rate", orig_val, orig_unit,
        note=notes,
        validation_status=vstatus,
    )
    attr["normalized"] = _apply_sanity_threshold(field_name, attr["normalized"])
    return attr

# ---------------------------------------------------------------------------
# Public function 1: normalize_units
# ---------------------------------------------------------------------------

def normalize_units(data: dict[str, Any]) -> dict[str, Any]:
    """
    Normalize measurement units for all ESG fields with context validation.

    Dispatch table:
      Emission fields  → tCO2e   (_norm_emission)
      Energy fields    → MWh     (_norm_energy)
      Percent fields   → %       (_norm_percent)
      Headcount fields → integer (_norm_headcount)
      Rate/ratio       → as-is   (_norm_rate)
      Currency fields  → placeholder (normalize_currency handles these)

    Every field receives a "normalized" block with validation_status.

    Args:
        data: Output of esg_extractor.extract_esg_attributes().

    Returns:
        New dict — same structure, every field has "normalized" key added.
        "extraction_summary" is preserved unchanged.
    """
    app_logger.info("normalize_units | starting")
    result: dict[str, Any] = {}

    for field_name, attr in data.items():

        if not isinstance(attr, dict) or "value" not in attr:
            result[field_name] = attr
            continue

        try:
            if field_name in _EMISSION_FIELDS:
                result[field_name] = _norm_emission(attr, field_name)
            elif field_name in _ENERGY_FIELDS:
                result[field_name] = _norm_energy(attr, field_name)
            elif field_name in _PERCENT_FIELDS:
                result[field_name] = _norm_percent(attr, field_name)
            elif field_name in _HEADCOUNT_FIELDS:
                result[field_name] = _norm_headcount(attr, field_name)
            elif field_name in _RATE_FIELDS:
                result[field_name] = _norm_rate(attr, field_name)
            elif field_name in _CURRENCY_FIELDS:
                # Placeholder block — currency conversion runs later
                attr = dict(attr)
                fval     = _to_float(attr.get("value")) if not _is_missing(attr) else None
                raw_unit = _clean_unit(str(attr.get("unit", "")))
                attr["normalized"] = _normalized_block(
                    fval, raw_unit, "absolute",
                    attr.get("value"), raw_unit,
                    note="currency normalization pending — handled by normalize_currency()",
                    validation_status=STATUS_UNCERTAIN,
                )
                result[field_name] = attr
            else:
                attr = dict(attr)
                fval     = _to_float(attr.get("value")) if not _is_missing(attr) else None
                raw_unit = _clean_unit(str(attr.get("unit", "")))
                attr["normalized"] = _normalized_block(
                    fval, raw_unit, "unknown",
                    attr.get("value"), raw_unit,
                    note="field not in any known classification group",
                    validation_status=STATUS_UNCERTAIN,
                )
                result[field_name] = attr

        except Exception as exc:
            app_logger.error(f"normalize_units | field={field_name} | error={exc}")
            attr = dict(attr)
            attr["normalized"] = _normalized_block(
                None, str(attr.get("unit", "")), "unknown",
                attr.get("value"), str(attr.get("unit", "")),
                note=f"normalization error: {exc}",
                validation_status=STATUS_UNCERTAIN,
            )
            result[field_name] = attr

    app_logger.info("normalize_units | complete")
    return result

# ---------------------------------------------------------------------------
# Public function 2: normalize_currency
# ---------------------------------------------------------------------------

def normalize_currency(data: dict[str, Any]) -> dict[str, Any]:
    """
    Normalize currency fields to USD with scale detection and validation.

    Improvements over previous version:
      - Calls _apply_context_scale() to fix unscaled extractor values.
      - Calls _check_revenue_scale() to flag missing scale word.
      - validation_status flows through to the normalized block.

    Currency detection order:
      1. Raw "unit" field
      2. Context sentence text
      3. Scale-word heuristic (defaults to USD)

    Args:
        data: Output of normalize_units().

    Returns:
        New dict with "normalized" updated for currency fields.
    """
    app_logger.info("normalize_currency | starting")
    result: dict[str, Any] = {}

    for field_name, attr in data.items():

        if not isinstance(attr, dict) or "value" not in attr:
            result[field_name] = attr
            continue

        if field_name not in _CURRENCY_FIELDS:
            result[field_name] = attr
            continue

        attr      = dict(attr)
        orig_val  = attr.get("value")
        orig_unit = _clean_unit(str(attr.get("unit", "")))

        if _is_missing(attr):
            attr["normalized"] = _normalized_block(
                None, "USD", "absolute", orig_val, orig_unit,
                note="not found in source document",
                validation_status=STATUS_REJECTED,
            )
            result[field_name] = attr
            continue

        if _is_percent_unit(attr):
            fval = _to_float(orig_val)
            attr["normalized"] = _normalized_block(
                fval, "%", "percentage", orig_val, orig_unit,
                note="percentage value — not converted to USD",
                validation_status=STATUS_UNCERTAIN,
            )
            result[field_name] = attr
            continue

        # Context validation
        vstatus, vnote = _validate_context(field_name, attr)
        if vstatus == STATUS_REJECTED:
            attr["normalized"] = _normalized_block(
                None, "USD", "absolute", orig_val, orig_unit,
                note=vnote,
                validation_status=STATUS_REJECTED,
            )
            result[field_name] = attr
            continue

        # Scale validation (revenue must have scale word or large value)
        scale_vstatus, scale_vnote = _check_revenue_scale(attr)

        # Resolve working value from previous normalize_units() pass
        norm_block  = attr.get("normalized", {})
        working_val = norm_block.get("value") if norm_block else None
        if working_val is None:
            working_val = _to_float(orig_val)

        # Apply scale correction from context
        scale_note = ""
        if working_val is not None:
            working_val, scale_note = _apply_context_scale(working_val, attr)

        context = attr.get("context", "").lower()

        # Currency detection
        detected: Optional[str] = None
        for symbol in _CURRENCY_TO_USD:
            if symbol == orig_unit:
                detected = symbol
                break
        if detected is None:
            for symbol in ("usd", "us$", "$", "eur", "€", "gbp", "£",
                           "jpy", "cny", "inr", "aud", "cad", "chf"):
                if symbol in context:
                    detected = symbol
                    break
        heuristic_note = ""
        if detected is None:
            scale_words = ("billion", "million", "bn", "mn", "trillion")
            if any(w in context for w in scale_words):
                detected       = "usd"
                heuristic_note = (
                    "currency assumed USD — scale word found in context, "
                    "no explicit currency symbol detected"
                )
            else:
                attr["normalized"] = _normalized_block(
                    working_val, orig_unit or "unknown currency", "absolute",
                    orig_val, orig_unit,
                    note=(
                        "currency could not be determined; stored without conversion. "
                        + scale_vnote
                    ),
                    validation_status=STATUS_UNCERTAIN,
                )
                result[field_name] = attr
                continue

        rate = _CURRENCY_TO_USD.get(detected, 1.0)
        if working_val is not None:
            usd_value = working_val * rate
            conv_note = (
                "" if detected in ("usd", "$", "us$")
                else f"converted from {detected.upper()} to USD (rate ≈ {rate})"
            )
        else:
            usd_value = None
            conv_note = "value could not be parsed for currency conversion"

        # Merge the final status: take the worst of context + scale checks
        final_status = vstatus
        if scale_vstatus == STATUS_UNCERTAIN and final_status == STATUS_VALID:
            final_status = STATUS_UNCERTAIN

        all_notes = "; ".join(filter(None, [
            scale_note, conv_note, heuristic_note, vnote, scale_vnote
        ]))

        attr["normalized"] = _normalized_block(
            usd_value, "USD", "absolute", orig_val, orig_unit,
            note=all_notes,
            validation_status=final_status,
        )
        result[field_name] = attr

    app_logger.info("normalize_currency | complete")
    return result

# ---------------------------------------------------------------------------
# Cleaning summary
# ---------------------------------------------------------------------------

def _build_cleaning_summary(data: dict[str, Any]) -> dict[str, Any]:
    """
    Summarize cleaning results grouped by validation status and data type.
    """
    totals: dict[str, int] = {
        "total": 0, "absolute": 0, "percentage": 0,
        "headcount": 0, "rate": 0, "missing": 0,
        "valid": 0, "rejected": 0, "uncertain": 0, "warnings": 0,
    }
    field_types:    dict[str, str] = {}
    field_statuses: dict[str, str] = {}

    for field_name, attr in data.items():
        if not isinstance(attr, dict) or "value" not in attr:
            continue

        totals["total"] += 1
        norm   = attr.get("normalized", {})
        dtype  = norm.get("data_type",         "unknown")
        status = norm.get("validation_status", STATUS_UNCERTAIN)
        note   = norm.get("note",              "")
        nval   = norm.get("value")

        field_types[field_name]    = dtype
        field_statuses[field_name] = status

        if nval is None:
            totals["missing"] += 1

        if dtype in totals:
            totals[dtype] += 1

        if status in (STATUS_VALID, STATUS_REJECTED, STATUS_UNCERTAIN):
            totals[status] += 1

        if note:
            totals["warnings"] += 1

    return {
        "total_fields":         totals["total"],
        "absolute_fields":      totals["absolute"],
        "percentage_fields":    totals["percentage"],
        "headcount_fields":     totals["headcount"],
        "rate_fields":          totals["rate"],
        "missing_fields":       totals["missing"],
        "valid":                totals["valid"],
        "rejected":             totals["rejected"],
        "uncertain":            totals["uncertain"],
        "fields_with_warnings": totals["warnings"],
        "field_types":          field_types,
        "field_statuses":       field_statuses,
    }

# ---------------------------------------------------------------------------
# Public function 3: clean_esg_data
# ---------------------------------------------------------------------------

def clean_esg_data(extracted: dict[str, Any]) -> dict[str, Any]:
    """
    Master cleaning pipeline.

    Sequence:
        normalize_units()     → unit conversion + context validation
        normalize_currency()  → currency conversion + scale correction

    Every field in the output carries:
        {
            "value"      : <original — never changed>,
            "unit"       : <original — never changed>,
            "confidence" : float,
            "context"    : str,
            "normalized" : {
                "value"            : float | None,
                "unit"             : str,
                "data_type"        : str,
                "original_value"   : <mirrors raw value>,
                "original_unit"    : <mirrors raw unit>,
                "note"             : str,
                "validation_status": "valid" | "rejected" | "uncertain"
            }
        }

    Downstream analysis rules by validation_status:
        "valid"     → use value in calculations
        "uncertain" → include with explicit caveat; reduce weight in scoring
        "rejected"  → exclude from all calculations

    Downstream analysis rules by data_type:
        "absolute"  → quantitative analysis
        "percentage"→ distribution/comparative analysis only
        "headcount" → integer counts; no unit arithmetic
        "rate"      → as-is; no cross-field arithmetic
        None value  → insufficient data; report as such

    Args:
        extracted: Output of esg_extractor.extract_esg_attributes().

    Returns:
        Fully cleaned dict with "cleaning_summary" appended.
    """
    app_logger.info("clean_esg_data | pipeline starting")

    try:
        step1 = normalize_units(extracted)
        step2 = normalize_currency(step1)
    except Exception as exc:
        app_logger.error(f"clean_esg_data | pipeline failed | {exc}")
        raise RuntimeError(f"ESG cleaning pipeline failed: {exc}") from exc

    step2["cleaning_summary"] = _build_cleaning_summary(step2)
    s = step2["cleaning_summary"]

    app_logger.info(
        f"clean_esg_data | complete | "
        f"valid={s['valid']} | rejected={s['rejected']} | "
        f"uncertain={s['uncertain']} | missing={s['missing_fields']}"
    )
    return step2