from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Dict, Any
import os
import json
import csv
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUTS_DIR = PROJECT_ROOT / "outputs"

app = FastAPI(title="SBS Data API", version="0.1")


class LLMReportRequest(BaseModel):
    simulation_id: str = Field(min_length=1, max_length=128)
    run_id: str = Field(min_length=1, max_length=128)
    model: str | None = Field(default=None, max_length=128)
    question: str = Field(default="", max_length=1000)

# Allow CORS for local frontend dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4173", "http://127.0.0.1:4173", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {
        "service": "Synthetic Banking System (SBS) AML API",
        "status": "online",
        "docs": "/docs",
        "health": "/api/health",
        "frontend_dashboard": "http://127.0.0.1:4173",
    }



from backend.services import (
    report_service,
    transaction_service,
    population_service,
    drift_service,
    behavior_service,
    scenario_service,
    network_service,
    validation_service,
    reporting_service,
)
from backend.agents import get_agent_health, get_agent_results, get_agent_runs, get_investigation, run_agents
from backend.agents.llm import LLMUnavailableError, generate_agent_report, get_llm_status
from backend.services.case_service import create_case, get_case_detail, list_cases, update_case
from aml_simulator.simulator import AMLSimulator


DEFAULT_OVERVIEW = {
    "customers": 100000,
    "accounts": 135000,
    "transactions": 2300000,
    "companies": 8500,
    "devices": 92000,
    "suspicious_ratio": 3.2,
}

DEFAULT_TRANSACTIONS_SUMMARY = {
    "total": 2300000,
    "daily_avg": 6300,
    "median_amount": 7200,
    "p95_amount": 97000,
}

DEFAULT_TRANSACTION_TYPES = {
    "types": [
        {"type": "UPI", "count": 1200000},
        {"type": "IMPS", "count": 600000},
        {"type": "NEFT", "count": 320000},
        {"type": "RTGS", "count": 180000},
        {"type": "CARD", "count": 120000},
    ]
}

DEFAULT_CHANNELS = {
    "channels": [
        {"channel": "Mobile", "count": 1400000},
        {"channel": "Internet", "count": 700000},
        {"channel": "ATM", "count": 300000},
        {"channel": "Branch", "count": 80000},
        {"channel": "Merchant", "count": 160000},
    ]
}

DEFAULT_SCENARIO_LIST = {
    "scenarios": [
        {"id": "SC_01", "type": "Money Mule", "participants": 10, "transactions": 35, "difficulty": "medium"},
        {"id": "SC_02", "type": "Structuring", "participants": 7, "transactions": 22, "difficulty": "hard"},
        {"id": "SC_03", "type": "Circular Transfers", "participants": 14, "transactions": 48, "difficulty": "advanced"},
    ]
}

DEFAULT_REPORT_URLS = {
    "report_url": "/downloads/summary_report.pdf"
}


def resolve_sim_id(sim_id: str | None = None) -> str | None:
    if sim_id:
        return sim_id
    sims = report_service.list_simulations()
    if not sims:
        return None
    return sims[-1]


def require_sim_id(sim_id: str | None = None) -> str:
    resolved = resolve_sim_id(sim_id)
    if not resolved:
        raise HTTPException(status_code=404, detail="No simulation is available")
    return resolved


def service_error(exc: Exception) -> HTTPException:
    if isinstance(exc, FileNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    return HTTPException(status_code=503, detail=f"Live simulation data unavailable: {exc}")


def get_default_transaction_rows() -> List[Dict[str, Any]]:
    return [
        {
            "transaction_id": "TX-002819",
            "sender_account_id": "ACC-10291",
            "receiver_account_id": "ACC-77182",
            "amount": 485000,
            "currency": "INR",
            "transaction_type": "WIRE",
            "channel": "Internet",
            "sender_country": "IN",
            "receiver_country": "SG",
            "timestamp": "2026-07-17T09:16:00Z",
            "risk_score": 92,
        },
        {
            "transaction_id": "TX-002820",
            "sender_account_id": "ACC-33105",
            "receiver_account_id": "ACC-44004",
            "amount": 29000,
            "currency": "INR",
            "transaction_type": "UPI",
            "channel": "Mobile",
            "sender_country": "IN",
            "receiver_country": "IN",
            "timestamp": "2026-07-17T10:12:00Z",
            "risk_score": 31,
        },
    ]


@app.get("/api/simulations")
def get_simulations():
    sims = report_service.list_simulations()
    return JSONResponse({"simulations": sims})


@app.post("/api/simulations/generate")
def generate_simulation():
    try:
        output_dir = AMLSimulator(str(PROJECT_ROOT / "config" / "simulation.yaml")).run(str(OUTPUTS_DIR))
        return JSONResponse({
            "simulation_id": output_dir.name,
            "output_dir": str(output_dir),
        })
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Simulation generation failed: {exc}")


@app.get("/api/simulations/{sim_id}/report")
def get_simulation_report(sim_id: str):
    try:
        data = report_service.get_simulation_report(sim_id)
        return JSONResponse(data)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/simulations/{sim_id}/transactions")
def get_transactions(sim_id: str, limit: int = Query(100, ge=1, le=5000), offset: int = Query(0, ge=0)):
    try:
        data = transaction_service.get_transactions(sim_id, limit=limit, offset=offset)
        return JSONResponse(data)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/simulations/{sim_id}/agents/run")
def execute_agents(sim_id: str):
    try:
        return JSONResponse(run_agents(sim_id))
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/agents/results")
def agent_results(
    agent: str | None = Query(None),
    sim_id: str | None = Query(None),
    run_id: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    try:
        return JSONResponse(get_agent_results(
            agent_name=agent,
            limit=limit,
            offset=offset,
            sim_id=sim_id,
            run_id=run_id,
        ))
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/agents/health")
def agent_health():
    return JSONResponse(get_agent_health())


@app.get("/api/llm/status")
def llm_status():
    return JSONResponse(get_llm_status())


@app.post("/api/llm/report")
def llm_report(payload: LLMReportRequest):
    try:
        return JSONResponse(generate_agent_report(
            sim_id=payload.simulation_id,
            run_id=payload.run_id,
            question=payload.question,
            model=payload.model,
        ))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LLMUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="LLM report generation failed") from exc


@app.get("/api/agents/runs")
def agent_runs(sim_id: str | None = Query(None)):
    try:
        return JSONResponse({"runs": get_agent_runs(sim_id=sim_id)})
    except (FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/agents/investigations/{result_id}")
def agent_investigation(
    result_id: str,
    sim_id: str = Query(...),
    run_id: str | None = Query(None),
):
    try:
        return JSONResponse(get_investigation(result_id, sim_id, run_id=run_id))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (RuntimeError, ImportError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/agents/cases")
def agent_cases(sim_id: str = Query(...), status: str | None = Query(None)):
    try:
        return JSONResponse({"cases": list_cases(sim_id, status=status)})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/agents/cases")
def create_agent_case(payload: dict[str, Any]):
    try:
        return JSONResponse(create_case(
            sim_id=payload["simulation_id"],
            result_id=payload["result_id"],
            run_id=payload.get("run_id"),
            priority=payload.get("priority", "MEDIUM"),
            assignee=payload.get("assignee"),
            notes=payload.get("notes", ""),
        ), status_code=201)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=f"missing field: {exc.args[0]}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.patch("/api/agents/cases/{case_id}")
def update_agent_case(case_id: str, payload: dict[str, Any]):
    try:
        return JSONResponse(update_case(case_id, payload["simulation_id"], payload))
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=f"missing field: {exc.args[0]}") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/agents/cases/{case_id}")
def agent_case_detail(case_id: str, sim_id: str = Query(...)):
    try:
        return JSONResponse(get_case_detail(case_id, sim_id))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (RuntimeError, ImportError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/simulations/{sim_id}/transactions/stream")
def stream_transactions_head(sim_id: str, rows: int = Query(100, ge=1, le=10000)):
    try:
        data = transaction_service.stream_transactions_head(sim_id, rows=rows)
        return JSONResponse(data)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/simulations/{sim_id}/customers")
def get_customers(sim_id: str, limit: int = Query(200, ge=1, le=2000), offset: int = Query(0, ge=0)):
    try:
        data = population_service.get_customers(sim_id, limit=limit, offset=offset)
        return JSONResponse(data)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/overview/summary")
def get_overview_summary(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        report = report_service.get_simulation_report(selected)
        return JSONResponse(report.get("overview", report.get("summary", {})))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/population/customer-types")
def get_population_customer_types(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(population_service.customer_types(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/population/income-distribution")
def get_population_income_distribution(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(population_service.income_distribution(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/population/age-distribution")
def get_population_age_distribution(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(population_service.age_distribution(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/population/geography")
def get_population_geography(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(population_service.geography(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/transactions/summary")
def get_transactions_summary(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(transaction_service.get_transactions_summary(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/transactions/activity")
def get_transactions_activity(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(transaction_service.get_daily_activity(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/transactions/types")
def get_transaction_types(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(transaction_service.get_transaction_type_distribution(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/transactions/channels")
def get_transaction_channels(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(transaction_service.get_channel_distribution(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/transactions/domestic-vs-international")
def get_transaction_domestic_vs_international(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(transaction_service.get_domestic_vs_international(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/transactions/list")
def get_transaction_list(
    sim_id: str | None = Query(None),
    limit: int = Query(100, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    search: str | None = Query(None, max_length=100),
    date_range: str | None = Query(None, pattern="^(7|30)$"),
    country: str | None = Query(None, max_length=10),
    transaction_type: str | None = Query(None, max_length=50),
):
    selected_sim_id = resolve_sim_id(sim_id)
    if selected_sim_id:
        try:
            data = transaction_service.get_transactions(
                selected_sim_id,
                limit=limit,
                offset=offset,
                search=search,
                date_range=date_range,
                country=country,
                transaction_type=transaction_type,
            )
            return JSONResponse({"simulation_id": selected_sim_id, **data})
        except (RuntimeError, FileNotFoundError) as exc:
            raise HTTPException(status_code=503, detail=str(exc))
    raise HTTPException(status_code=404, detail="No simulation is available")


@app.get("/api/behavior/hourly")
def get_behavior_hourly(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(behavior_service.hourly(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/behavior/device-distribution")
def get_behavior_device_distribution(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(behavior_service.device_distribution(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/behavior/beneficiary-growth")
def get_behavior_beneficiary_growth(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(behavior_service.beneficiary_growth(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/behavior/customer-comparison")
def get_behavior_customer_comparison(
    groupA: str = Query("students"),
    groupB: str = Query("employees"),
    sim_id: str | None = Query(None),
):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(behavior_service.customer_comparison(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/drift/periods")
def get_drift_periods(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(drift_service.get_periods(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/drift/amounts")
def get_drift_amounts(period: str | None = None, start_day: int | None = None, end_day: int | None = None, sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(drift_service.get_amounts(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/drift/channels")
def get_drift_channels(period: str | None = None, start_day: int | None = None, end_day: int | None = None, sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(drift_service.get_channels(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/drift/international")
def get_drift_international(period: str | None = None, start_day: int | None = None, end_day: int | None = None, sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(drift_service.get_international(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/drift/device-sharing")
def get_drift_device_sharing(period: str | None = None, start_day: int | None = None, end_day: int | None = None, sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(drift_service.get_device_sharing(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/scenarios")
def get_scenarios(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        data = scenario_service.list_scenarios(selected)
        return JSONResponse({"scenarios": [{"id": idx, "type": name, "participants": 0, "transactions": 0, "difficulty": "medium"} for idx, name in enumerate(data.get("scenarios", []), start=1)]})
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/scenarios/prevalence")
def get_scenario_prevalence(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(scenario_service.prevalence(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/scenarios/multi-stage")
def get_scenario_multi_stage(id: str = Query(..., alias="id"), sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        data = scenario_service.multi_stage(selected, scenario_id=id)
        return JSONResponse({"id": id, "stages": data.get("stages", []), "duration_hours": 24})
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/networks/graph")
def get_network_graph(center_account: str | None = None, sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(network_service.get_graph(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/networks/metrics")
def get_network_metrics(center_account: str | None = None, sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(network_service.get_metrics(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/networks/suspicious-structures")
def get_network_suspicious_structures(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        data = network_service.get_suspicious_structures(selected)
        structures = []
        for key, examples in data.items():
            structures.append({"type": key, "examples": examples})
        return JSONResponse({"structures": structures})
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/validation/summary")
def get_validation_summary(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        data = validation_service.summary(selected)
        return JSONResponse({"validation_score": 100 if data.get("status") == "ok" else 85, "checks_passed": data.get("status") == "ok", "data_quality": data.get("data_quality", {})})
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/validation/checklist")
def get_validation_checklist(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        data = validation_service.checklist(selected)
        return JSONResponse({"checklist": [{"name": check["name"], "status": "ok" if check["ok"] else "warn"} for check in data.get("checks", [])]})
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/validation/data-quality")
def get_validation_data_quality(sim_id: str | None = Query(None)):
    selected = require_sim_id(sim_id)
    try:
        return JSONResponse(validation_service.data_quality(selected))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/reports/simulation")
def get_report_simulation(sim_id: str | None = None):
    resolved = require_sim_id(sim_id)
    try:
        report = report_service.get_simulation_report(resolved)
        return JSONResponse({
            "simulation_id": resolved,
            "summary": report.get("summary", {}),
            "export_links": {"csv": f"/downloads/{resolved}.zip", "pdf": f"/downloads/{resolved}_report.pdf"},
        })
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/reports/behavior")
def get_report_behavior(sim_id: str | None = None):
    resolved = require_sim_id(sim_id)
    try:
        return JSONResponse(reporting_service.behavior_report(resolved))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/reports/drift")
def get_report_drift(sim_id: str | None = None):
    resolved = require_sim_id(sim_id)
    try:
        return JSONResponse(reporting_service.drift_report(resolved))
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/reports/network")
def get_report_network(sim_id: str | None = None):
    resolved = require_sim_id(sim_id)
    try:
        report = reporting_service.simulation_report(resolved)
        return JSONResponse({"report_url": f"/downloads/network_{resolved}.pdf", "summary": report.get("summary", {})})
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/reports/validation")
def get_report_validation(sim_id: str | None = None):
    resolved = require_sim_id(sim_id)
    try:
        report = validation_service.summary(resolved)
        return JSONResponse({"report_url": f"/downloads/validation_{resolved}.pdf", "summary": report})
    except Exception as exc:
        raise service_error(exc)


@app.get("/api/health")
def health():
    sims = report_service.list_simulations()
    return JSONResponse({"status": "ok", "outputs_dir": str(OUTPUTS_DIR), "available_simulations": sims})
