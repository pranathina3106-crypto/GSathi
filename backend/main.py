"""FastAPI server for GridSathi (serves API endpoints + static frontend files)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.state_service import GridSathiState

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"

_raw_origins = os.getenv("ALLOWED_ORIGINS", "*").strip()
ALLOWED_ORIGINS = [o.strip() for o in _raw_origins.split(",") if o.strip()] or ["*"]

app = FastAPI(
    title="GridSathi API",
    description="AI-Driven Energy Demand Forecasting and Smart Demand-Side Coordination Platform",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

state = GridSathiState(PROJECT_ROOT)


class ScenarioRequest(BaseModel):
    scenario: str


class UncertaintyConfigRequest(BaseModel):
    uncertainty_pct_threshold: float = Field(..., ge=1.0, le=100.0)


class TariffTierModel(BaseModel):
    id: str | None = None
    label: str
    start_hour: int
    end_hour: int
    rate_inr: float


class TariffUpdateRequest(BaseModel):
    tiers: list[TariffTierModel]


class CsvUploadRequest(BaseModel):
    filename: str = "uploaded.csv"
    csv_text: str


class KaggleLoadRequest(BaseModel):
    filename: str | None = None


class ResetRequest(BaseModel):
    reset_data: bool = False


class CopilotRequest(BaseModel):
    question: str


class SchedulerRunRequest(BaseModel):
    preset: str | None = None
    dqn_seed: int | None = None


class PumaTuneRequest(BaseModel):
    preset: str | None = None
    pop_size: int = Field(default=5, ge=3, le=12)
    max_iter: int = Field(default=7, ge=4, le=15)
    seed: int | None = None


class AppliancesUpdateRequest(BaseModel):
    appliances: list[dict[str, Any]]


class DecisionRequest(BaseModel):
    choice: str
    source: str = "dqn"
    edited_starts: dict[str, int] | None = None
    note: str = ""


class ReboundRunRequest(BaseModel):
    peak_penalty_weight: float | None = Field(default=None, ge=0.0, le=100.0)
    transformer_capacity_kw: float | None = Field(default=None, ge=50.0, le=600.0)
    reset_capacity_default: bool = False


class ScadaRelayRequest(BaseModel):
    relay_id: str
    target_state: str


class ScadaSpeedupRequest(BaseModel):
    speedup: float = Field(..., ge=1.0, le=120.0)


class GridConfigRequest(BaseModel):
    num_evs: int | None = Field(default=None, ge=10, le=100)
    pv_kwp: float | None = Field(default=None, ge=0.0, le=25.0)
    battery_kwh: float | None = Field(default=None, ge=1.0, le=50.0)
    round_trip_eff: float | None = Field(default=None, ge=0.60, le=0.99)
    system_cost_inr: float | None = Field(default=None, ge=10000.0)
    battery_cost_inr: float | None = Field(default=None, ge=5000.0)


class BudgetConfigRequest(BaseModel):
    monthly_budget_inr: float = Field(..., ge=500.0, le=200000.0)


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "online",
        "stage": 6,
        "scenario": state.scenario,
        "data_source": state.bundle.source_label,
        "rows": int(len(state.bundle.df)),
    }


@app.get("/api/state")
def get_state() -> dict[str, Any]:
    return state.get_shared_meta()


@app.get("/api/overview")
def get_overview() -> dict[str, Any]:
    return state.get_overview_payload()


@app.get("/api/forecast")
def get_forecast(test_window_hours: int = Query(default=168, ge=24, le=1500)) -> dict[str, Any]:
    return state.get_forecast_payload(test_window_hours=test_window_hours)


@app.post("/api/scenario")
def set_scenario(req: ScenarioRequest) -> dict[str, Any]:
    try:
        return state.set_scenario(req.scenario)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/forecast/config")
def update_forecast_config(req: UncertaintyConfigRequest) -> dict[str, Any]:
    try:
        return state.set_uncertainty_threshold(req.uncertainty_pct_threshold)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/tariff")
def update_tariff(req: TariffUpdateRequest) -> dict[str, Any]:
    try:
        tiers = [t.model_dump() for t in req.tiers]
        return state.update_tariff(tiers)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/data/upload")
def upload_csv(req: CsvUploadRequest) -> dict[str, Any]:
    try:
        return state.upload_csv(csv_text=req.csv_text, filename=req.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/data/datasets")
def list_datasets() -> dict[str, Any]:
    return state.get_datasets_info()


@app.post("/api/data/load-kaggle")
def load_kaggle_dataset(req: KaggleLoadRequest) -> dict[str, Any]:
    try:
        return state.load_kaggle_dataset(filename=req.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/data/sample-csv")
def download_sample_csv() -> PlainTextResponse:
    """Return a valid 600-hour sample CSV slice so users can test CSV upload easily."""
    sample_df = state.bundle.df.iloc[-600:].copy()
    sample_df["timestamp"] = sample_df["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    csv_body = sample_df.to_csv(index=False)
    return PlainTextResponse(
        content=csv_body,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="gridsathi_sample_600h.csv"'},
    )


@app.post("/api/reset")
def reset_state(req: ResetRequest) -> dict[str, Any]:
    return state.reset(reset_data=req.reset_data)


@app.post("/api/copilot/ask")
def copilot_ask(req: CopilotRequest) -> dict[str, Any]:
    return state.answer_copilot(req.question)


@app.get("/api/scheduler")
def get_scheduler() -> dict[str, Any]:
    return state.get_scheduler_payload()


@app.post("/api/scheduler/run")
def run_scheduler(req: SchedulerRunRequest) -> dict[str, Any]:
    try:
        return state.run_scheduler(preset=req.preset, dqn_seed=req.dqn_seed)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/scheduler/puma-tune")
def run_puma_tune(req: PumaTuneRequest) -> dict[str, Any]:
    try:
        return state.run_puma_tuning(
            target_preset=req.preset,
            pop_size=req.pop_size,
            max_iter=req.max_iter,
            seed=req.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/scheduler/appliances")
def update_appliances(req: AppliancesUpdateRequest) -> dict[str, Any]:
    try:
        return state.update_appliances(req.appliances)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/scheduler/decision")
def submit_decision(req: DecisionRequest) -> dict[str, Any]:
    try:
        return state.submit_scheduler_decision(
            choice=req.choice,
            source=req.source,
            edited_starts=req.edited_starts,
            note=req.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/history")
def get_history() -> dict[str, Any]:
    return {"history": state.get_decision_history()}


@app.get("/api/rebound")
def get_rebound() -> dict[str, Any]:
    return state.get_rebound_payload()


@app.post("/api/rebound/run")
def run_rebound(req: ReboundRunRequest) -> dict[str, Any]:
    try:
        return state.run_rebound(
            peak_penalty_weight=req.peak_penalty_weight,
            transformer_capacity_kw=req.transformer_capacity_kw,
            reset_capacity_default=req.reset_capacity_default,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/scada")
def get_scada() -> dict[str, Any]:
    return state.get_scada_payload()


@app.post("/api/scada/relay")
def scada_relay(req: ScadaRelayRequest) -> dict[str, Any]:
    try:
        return state.command_scada_relay(req.relay_id, req.target_state)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/scada/speedup")
def scada_speedup(req: ScadaSpeedupRequest) -> dict[str, Any]:
    try:
        return state.set_scada_speedup(req.speedup)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/grid")
def get_grid() -> dict[str, Any]:
    return state.get_grid_payload()


@app.post("/api/grid/config")
def update_grid_config(req: GridConfigRequest) -> dict[str, Any]:
    try:
        return state.update_grid_config(
            num_evs=req.num_evs,
            pv_kwp=req.pv_kwp,
            battery_kwh=req.battery_kwh,
            round_trip_eff=req.round_trip_eff,
            system_cost_inr=req.system_cost_inr,
            battery_cost_inr=req.battery_cost_inr,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/budget-health")
def get_budget_health() -> dict[str, Any]:
    return state.get_health_payload()


@app.post("/api/budget-health/config")
def update_budget_config(req: BudgetConfigRequest) -> dict[str, Any]:
    try:
        return state.update_budget_config(req.monthly_budget_inr)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/results")
def get_results() -> dict[str, Any]:
    return state.get_results_payload()


@app.get("/api/results/export")
def export_results(fmt: str = Query(default="pdf")) -> Response:
    try:
        data_bytes, media_type, filename = state.export_validation_report(fmt)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        content=data_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# Serve static frontend assets (no build step)
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend index.html not found.")
    return FileResponse(str(index_path))
