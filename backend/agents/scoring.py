from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any
import json
import math
import uuid


def _number(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, float) and math.isnan(value):
        return False
    return bool(value)


def _result(agent: str, entity_type: str, entity_id: str, result_type: str, data: dict[str, Any]) -> dict[str, Any]:
    return {
        "result_id": f"AR_{uuid.uuid4().hex}",
        "entity_type": entity_type,
        "entity_id": entity_id,
        "agent_name": agent,
        "result_type": result_type,
        "result_data": json.dumps(data, separators=(",", ":"), sort_keys=True),
        "created_at": datetime.now(timezone.utc).replace(tzinfo=None),
    }


def transaction_agent(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results = []
    for row in rows:
        score = 0
        amount = _number(row.get("amount"))
        if amount >= 100000:
            score += 35
        elif amount >= 50000:
            score += 20
        if row.get("sender_country") and row.get("receiver_country") and row["sender_country"] != row["receiver_country"]:
            score += 20
        if _present(row.get("scenario_id")):
            score += 30
        if str(row.get("transaction_type", "")).upper() in {"CASH_WITHDRAWAL", "WIRE", "INTERNAL_TRANSFER"}:
            score += 10
        score = min(score, 100)
        if score >= 30:
            results.append(_result(
                "transaction",
                "TRANSACTION",
                row.get("transaction_id", "unknown"),
                "risk_assessment",
                {"risk_score": score, "amount": amount, "scenario_id": row.get("scenario_id"), "reasons": [
                    reason for reason, enabled in (
                        ("high_value", amount >= 50000),
                        ("cross_border", row.get("sender_country") != row.get("receiver_country")),
                        ("scenario_linked", _present(row.get("scenario_id"))),
                    ) if enabled
                ]},
            ))
    return results


def behavior_agent(transactions: list[dict[str, Any]], logins: list[dict[str, Any]]) -> list[dict[str, Any]]:
    account_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in transactions:
        account = row.get("sender_account_id")
        if account:
            account_rows[account].append(row)
    failed_logins = Counter(row.get("account_id") for row in logins if str(row.get("success", "")).lower() in {"false", "0"})
    results = []
    for account, rows in account_rows.items():
        countries = {row.get("sender_country") for row in rows if row.get("sender_country")}
        devices = {row.get("device_id") for row in rows if row.get("device_id")}
        score = min(100, (25 if len(countries) >= 3 else 0) + (25 if len(devices) >= 4 else 0) + min(30, failed_logins[account] * 5) + (20 if len(rows) >= 25 else 0))
        if score >= 25:
            results.append(_result(
                "behavior",
                "ACCOUNT",
                account,
                "behavioral_anomaly",
                {"risk_score": score, "transaction_count": len(rows), "distinct_countries": len(countries), "distinct_devices": len(devices), "failed_logins": failed_logins[account]},
            ))
    return results


def behavior_drift_agent(transactions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect explainable changes between an account's historical and recent behavior."""
    account_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in transactions:
        account = row.get("sender_account_id")
        if account:
            account_rows[str(account)].append(row)

    results = []
    for account, rows in account_rows.items():
        ordered_rows = sorted(rows, key=lambda row: str(row.get("timestamp") or ""))
        if len(ordered_rows) < 6:
            continue
        split = max(3, int(len(ordered_rows) * 0.7))
        if split >= len(ordered_rows):
            split = len(ordered_rows) - 2
        baseline = ordered_rows[:split]
        recent = ordered_rows[split:]

        def values(field: str, source: list[dict[str, Any]]) -> set[str]:
            return {str(row.get(field)) for row in source if row.get(field) not in (None, "")}

        def median_amount(source: list[dict[str, Any]]) -> float:
            amounts = sorted(_number(row.get("amount")) for row in source)
            middle = len(amounts) // 2
            return amounts[middle] if len(amounts) % 2 else (amounts[middle - 1] + amounts[middle]) / 2

        signals = []
        baseline_countries = values("receiver_country", baseline)
        baseline_devices = values("device_id", baseline)
        baseline_ips = values("ip_id", baseline)
        baseline_channels = values("channel", baseline)
        recent_countries = values("receiver_country", recent)
        recent_devices = values("device_id", recent)
        recent_ips = values("ip_id", recent)
        recent_channels = values("channel", recent)
        if recent_countries - baseline_countries:
            signals.append("new_destination_country")
        if recent_devices - baseline_devices:
            signals.append("new_device")
        if recent_ips - baseline_ips:
            signals.append("new_ip")
        if recent_channels - baseline_channels:
            signals.append("new_channel")

        baseline_median = median_amount(baseline)
        recent_median = median_amount(recent)
        if baseline_median > 0 and recent_median >= baseline_median * 2:
            signals.append("amount_regime_shift")
        baseline_rate = len(baseline) / max(split, 1)
        recent_rate = len(recent) / max(len(ordered_rows) - split, 1)
        if recent_rate >= baseline_rate * 1.75:
            signals.append("frequency_increase")

        score = min(100, len(signals) * 20)
        if score < 40:
            continue
        results.append(_result(
            "behavior_drift",
            "ACCOUNT",
            account,
            "behavior_drift",
            {
                "risk_score": score,
                "shadow_mode": True,
                "model": "historical_recent_behavior_comparison",
                "baseline_transaction_count": len(baseline),
                "recent_transaction_count": len(recent),
                "baseline_amount_median": round(baseline_median, 2),
                "recent_amount_median": round(recent_median, 2),
                "signals": signals,
                "recommendation": "prioritize_for_analyst_review",
            },
        ))
    return results


def graph_agent(metrics: dict[str, Any]) -> list[dict[str, Any]]:
    results = []
    for entity in metrics.get("hotspots", []):
        if entity.get("degree", 0) >= 3:
            results.append(_result(
                "graph",
                entity.get("entity_type", "ENTITY"),
                entity["entity_id"],
                "network_hotspot",
                {"degree": entity["degree"], "neighbors": entity.get("neighbors", []), "risk_score": min(100, entity["degree"] * 10)},
            ))
    return results


def similarity_agent(transactions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Find repeated account-level transaction fingerprints."""
    fingerprints: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in transactions:
        account = row.get("sender_account_id")
        if not account:
            continue
        key = (
            account,
            str(row.get("transaction_type", "")).upper(),
            str(row.get("sender_country", "")),
            str(row.get("receiver_country", "")),
        )
        fingerprints[key].append(row)

    results = []
    for (account, transaction_type, sender_country, receiver_country), rows in fingerprints.items():
        if len(rows) < 5:
            continue
        score = min(100, 25 + len(rows) * 5)
        results.append(_result(
            "similarity",
            "ACCOUNT",
            account,
            "repeated_pattern",
            {
                "risk_score": score,
                "pattern_count": len(rows),
                "transaction_type": transaction_type,
                "route": f"{sender_country}->{receiver_country}",
                "transaction_ids": [row.get("transaction_id") for row in rows[:10]],
            },
        ))
    return results


def ml_anomaly_agent(transactions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rank transaction outliers against each sender account's own baseline.

    This is an unsupervised shadow model: robust z-scores use the account median
    and median absolute deviation, so no labels or hidden ground truth are used.
    """
    account_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in transactions:
        account = row.get("sender_account_id")
        if account:
            account_rows[str(account)].append(row)

    results = []
    for account, rows in account_rows.items():
        amounts = [_number(row.get("amount")) for row in rows]
        if len(amounts) < 3:
            continue
        ordered = sorted(amounts)
        median = ordered[len(ordered) // 2] if len(ordered) % 2 else (ordered[len(ordered) // 2 - 1] + ordered[len(ordered) // 2]) / 2
        deviations = sorted(abs(amount - median) for amount in amounts)
        mad = deviations[len(deviations) // 2] if len(deviations) % 2 else (deviations[len(deviations) // 2 - 1] + deviations[len(deviations) // 2]) / 2
        scale = max(mad * 1.4826, median * 0.05, 1.0)
        countries = {str(row.get("receiver_country")) for row in rows if row.get("receiver_country")}
        devices = {str(row.get("device_id")) for row in rows if row.get("device_id")}

        for row in rows:
            amount = _number(row.get("amount"))
            amount_z = abs(amount - median) / scale
            score = min(100, int(round(min(80, amount_z * 20))))
            signals = []
            if amount_z >= 3:
                signals.append("amount_outlier")
            if row.get("sender_country") and row.get("receiver_country") and row["sender_country"] != row["receiver_country"]:
                score = min(100, score + 10)
                signals.append("cross_border")
            if row.get("receiver_country") and str(row.get("receiver_country")) not in countries:
                score = min(100, score + 10)
                signals.append("new_destination_country")
            if row.get("device_id") and str(row.get("device_id")) not in devices:
                score = min(100, score + 5)
                signals.append("new_device")
            if score < 60:
                continue
            results.append(_result(
                "ml_anomaly",
                "TRANSACTION",
                str(row.get("transaction_id", "unknown")),
                "ml_anomaly_score",
                {
                    "risk_score": score,
                    "shadow_mode": True,
                    "model": "robust_account_baseline",
                    "features": ["amount", "cross_border", "destination_country", "device"],
                    "amount": amount,
                    "account_baseline_median": round(median, 2),
                    "amount_robust_z": round(amount_z, 3),
                    "baseline_transaction_count": len(rows),
                    "signals": signals or ["multi_feature_outlier"],
                    "recommendation": "prioritize_for_analyst_review",
                },
            ))
    return results


def osint_agent(
    companies: list[dict[str, Any]],
    beneficiaries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Score simulated external-risk indicators without using hidden ground truth."""
    results = []
    high_risk_profiles = {"high", "critical", "elevated"}
    high_risk_industries = {"cash_intensive", "money_services", "crypto", "import_export"}

    for row in companies:
        profile = str(row.get("risk_profile", "")).strip().lower()
        industry = str(row.get("industry", "")).strip().lower().replace(" ", "_")
        score = (55 if profile in high_risk_profiles else 0) + (25 if industry in high_risk_industries else 0)
        if str(row.get("status", "")).lower() in {"inactive", "dormant", "suspended"}:
            score += 15
        if score < 30 or not row.get("company_id"):
            continue
        results.append(_result(
            "osint",
            "COMPANY",
            row["company_id"],
            "external_risk_indicator",
            {
                "risk_score": min(100, score),
                "source_type": "simulated_company_intelligence",
                "risk_profile": row.get("risk_profile"),
                "industry": row.get("industry"),
                "country": row.get("country"),
                "signals": [
                    signal for signal, enabled in (
                        ("elevated_company_risk_profile", profile in high_risk_profiles),
                        ("high_risk_industry", industry in high_risk_industries),
                        ("inactive_or_suspended_status", str(row.get("status", "")).lower() in {"inactive", "dormant", "suspended"}),
                    ) if enabled
                ],
            },
        ))

    for row in beneficiaries:
        profile = str(row.get("risk_profile", "")).strip().lower()
        beneficiary_type = str(row.get("beneficiary_type", "")).strip().lower()
        score = 60 if profile in high_risk_profiles else 0
        score += 20 if beneficiary_type in {"shell_company", "crypto", "money_service"} else 0
        if score < 30 or not row.get("beneficiary_id"):
            continue
        results.append(_result(
            "osint",
            "BENEFICIARY",
            row["beneficiary_id"],
            "external_risk_indicator",
            {
                "risk_score": min(100, score),
                "source_type": "simulated_beneficiary_intelligence",
                "risk_profile": row.get("risk_profile"),
                "beneficiary_type": row.get("beneficiary_type"),
                "country": row.get("country"),
                "signals": [
                    signal for signal, enabled in (
                        ("elevated_beneficiary_risk_profile", profile in high_risk_profiles),
                        ("high_risk_beneficiary_type", beneficiary_type in {"shell_company", "crypto", "money_service"}),
                    ) if enabled
                ],
            },
        ))
    return results


def scenario_agent(
    scenarios: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Create one explainable finding per observable criminal scenario."""
    transactions_by_scenario: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in transactions:
        scenario_id = row.get("scenario_id")
        if scenario_id:
            transactions_by_scenario[str(scenario_id)].append(row)

    results = []
    for scenario in scenarios:
        scenario_id = scenario.get("scenario_id")
        if not scenario_id:
            continue
        linked = transactions_by_scenario.get(str(scenario_id), [])
        if not linked:
            continue
        severity = str(scenario.get("severity", "")).lower()
        score = 45 + min(30, len(linked) * 3)
        if severity in {"high", "critical", "severe"}:
            score += 20
        score = min(100, score)
        results.append(_result(
            "scenario",
            "SCENARIO",
            str(scenario_id),
            "scenario_pattern",
            {
                "risk_score": score,
                "scenario_type": scenario.get("scenario_type"),
                "severity": scenario.get("severity"),
                "transaction_count": len(linked),
                "transaction_ids": [row.get("transaction_id") for row in linked[:20]],
                "observable_signals": ["scenario-linked transactions"],
            },
        ))
    return results


def combined_risk_agent(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create one prioritized alert for entities detected by multiple agents."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for result in results:
        if result.get("entity_type") == "TRANSACTION":
            continue
        grouped[result.get("entity_id", "unknown")].append(result)

    combined = []
    for entity_id, findings in grouped.items():
        if not entity_id or len(findings) < 2:
            continue
        scores = []
        agents = []
        for finding in findings:
            payload = json.loads(finding["result_data"])
            scores.append(_number(payload.get("risk_score")))
            agents.append(finding["agent_name"])
        score = min(100, int(max(scores) + (len(set(agents)) - 1) * 15))
        combined.append(_result(
            "decision",
            findings[0].get("entity_type", "ENTITY"),
            entity_id,
            "combined_risk_alert",
            {
                "risk_score": score,
                "contributing_agents": sorted(set(agents)),
                "finding_count": len(findings),
                "source_result_ids": [finding["result_id"] for finding in findings],
                "reasons": ["multiple_agents_detected"],
            },
        ))
    return combined
