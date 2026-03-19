"""
ESG Report Pydantic models.
Defines typed schemas for the esg_extractor output.
"""

from pydantic import BaseModel, Field
from typing import Union


class ESGAttribute(BaseModel):
    """
    A single extracted ESG data point.
    value is float when found, "Not Mentioned" string when absent.
    """
    value:      Union[float, str]   = Field(..., description="Numeric value or 'Not Mentioned'")
    unit:       str                 = Field(..., description="Unit of measurement or 'Not Mentioned'")
    confidence: float               = Field(..., ge=0.0, le=1.0, description="Extraction confidence 0–1")
    context:    str                 = Field("", description="Source sentence(s) where value was found")


class CategoryStats(BaseModel):
    found: int
    total: int


class ExtractionSummary(BaseModel):
    total_fields:        int
    found:               int
    not_mentioned:       int
    avg_confidence:      float
    fields_by_category:  dict[str, CategoryStats]


class ESGAttributeSet(BaseModel):
    """
    Full structured output from extract_esg_attributes().
    One field per ESG metric plus a summary block.
    """
    # Environmental
    scope_1_emissions:         ESGAttribute
    scope_2_emissions:         ESGAttribute
    scope_3_emissions:         ESGAttribute
    total_ghg_emissions:       ESGAttribute
    energy_consumption:        ESGAttribute
    renewable_energy_percent:  ESGAttribute

    # Social
    total_employees:           ESGAttribute
    female_employees_percent:  ESGAttribute
    employee_turnover_rate:    ESGAttribute
    lost_time_injury_rate:     ESGAttribute

    # Governance
    board_independence_percent: ESGAttribute
    female_board_percent:       ESGAttribute
    ceo_pay_ratio:              ESGAttribute

    # Financial
    total_revenue:             ESGAttribute
    capex:                     ESGAttribute
    green_capex:               ESGAttribute
    green_capex_percent:       ESGAttribute

    extraction_summary:        ExtractionSummary