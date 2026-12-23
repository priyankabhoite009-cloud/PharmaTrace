"""Analytics helpers for the PharmaTrace manual-entry application.

All calculations use only records entered or imported by the user.
"""
from __future__ import annotations

import pandas as pd


def risk_for(row) -> tuple[int, str, str]:
    """Return an illustrative risk score, label and reasons for one shipment."""
    score = 0
    reasons: list[str] = []

    if str(row.get("serial_verification", "")).strip().lower() == "failed":
        score += 40
        reasons.append("Serial verification failed")

    if str(row.get("handoff_status", "")).strip().lower() in {"incomplete", "unverified"}:
        score += 25
        reasons.append("Handoff incomplete/unverified")

    if str(row.get("delivery_status", "")).strip().lower() == "delayed":
        score += 15
        reasons.append("Delivery delayed")

    try:
        cold_chain = str(row.get("cold_chain_required", "")).strip().lower() in {"true", "1", "yes"}
        allowed_min = float(row.get("temperature_min_c"))
        allowed_max = float(row.get("temperature_max_c"))
        observed_min = float(row.get("observed_min_c"))
        observed_max = float(row.get("observed_max_c"))
        if cold_chain and (observed_min < allowed_min or observed_max > allowed_max):
            score += 40
            reasons.append("Temperature outside product range")
    except (TypeError, ValueError):
        pass

    score = min(score, 100)
    if score >= 60:
        level = "Critical"
    elif score >= 35:
        level = "High"
    elif score >= 15:
        level = "Medium"
    else:
        level = "Low"

    return score, level, "; ".join(reasons) if reasons else "No recorded risk indicators"


def add_risk_columns(shipments: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of shipments with calculated risk fields."""
    result = shipments.copy()
    if result.empty:
        result["risk_score"] = pd.Series(dtype="int64")
        result["risk_level"] = pd.Series(dtype="object")
        result["risk_reasons"] = pd.Series(dtype="object")
        return result

    calculated = result.apply(lambda row: risk_for(row), axis=1, result_type="expand")
    result["risk_score"] = calculated[0].astype(int)
    result["risk_level"] = calculated[1]
    result["risk_reasons"] = calculated[2]
    return result


def dashboard_metrics(shipments: pd.DataFrame, readings: pd.DataFrame) -> dict[str, int]:
    """Calculate headline dashboard metrics from user-supplied tables."""
    reviewed = add_risk_columns(shipments)
    return {
        "total_shipments": int(len(shipments)),
        "high_critical": int(reviewed["risk_level"].isin(["High", "Critical"]).sum()),
        "temperature_readings": int(len(readings)),
        "delayed_deliveries": int(
            shipments["delivery_status"].astype(str).str.lower().eq("delayed").sum()
        ) if not shipments.empty else 0,
    }
