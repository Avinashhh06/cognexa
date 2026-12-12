"""Thin FastAPI router over the adaptive workflow. PROPOSAL for Account 1 to mount.

Account 1 supplies, via dependency injection (nothing here imports their code):
  * get_deps          -> AdaptiveDeps (access policy, repositories, LLM gateway)
  * get_requester_id  -> authenticated user id taken from THEIR auth layer (never from query/body)
Mount example:  app.include_router(create_adaptive_router(get_deps, get_requester_id), prefix="/api/v1")
"""
from __future__ import annotations

from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel

from app.adaptive_learning.planner import plan_week
from app.adaptive_learning.schemas import AdaptiveReport, WeeklyStudyPlan
from app.agents.workflows.adaptive_learning_workflow import AdaptiveDeps, run_adaptive_learning

LearnerId = Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$")


class AdaptiveReportResponse(BaseModel):
    status: str
    report: AdaptiveReport
    warnings: list[str] = []


class StudyPlanResponse(BaseModel):
    status: str
    plan: WeeklyStudyPlan
    warnings: list[str] = []


_ERRORS = {"forbidden": (403, "forbidden"), "not_found": (404, "learner snapshot not found"), "invalid_report": (500, "report failed safety checks")}


def create_adaptive_router(get_deps: Callable[[], AdaptiveDeps], get_requester_id: Callable[..., str]) -> APIRouter:
    router = APIRouter(tags=["adaptive-learning"])

    async def _run(learner_id: str, requester: str, deps: AdaptiveDeps, topic_id: str | None, include_llm: bool):
        out = await run_adaptive_learning(deps, requester_id=requester, learner_id=learner_id, topic_id=topic_id, use_llm=include_llm)
        if out["status"] in _ERRORS:
            code, msg = _ERRORS[out["status"]]
            raise HTTPException(status_code=code, detail=msg)  # generic detail: no data leaks in errors
        return out

    @router.get("/learners/{learner_id}/adaptive-report", response_model=AdaptiveReportResponse)
    async def adaptive_report(learner_id: str = LearnerId, topic_id: str | None = Query(None, max_length=64), include_llm: bool = False,
                              requester: str = Depends(get_requester_id), deps: AdaptiveDeps = Depends(get_deps)):
        out = await _run(learner_id, requester, deps, topic_id, include_llm)
        return AdaptiveReportResponse(status=out["status"], report=out["report"], warnings=out.get("warnings", []))

    @router.get("/learners/{learner_id}/study-plan", response_model=StudyPlanResponse)
    async def study_plan(learner_id: str = LearnerId, topics: list[str] = Query(default=[], max_length=20),
                         days: list[str] = Query(default=[], max_length=7),
                         requester: str = Depends(get_requester_id), deps: AdaptiveDeps = Depends(get_deps)):
        out = await _run(learner_id, requester, deps, None, False)
        try:
            plan = plan_week(out["report"], topics or None, days or None)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        return StudyPlanResponse(status=out["status"], plan=plan, warnings=out.get("warnings", []))

    return router
