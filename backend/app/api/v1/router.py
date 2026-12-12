from fastapi import APIRouter

from app.api.v1 import (
    adaptive,
    admin,
    ai,
    assignments,
    auth,
    curricula,
    documents,
    evaluations,
    learners,
    notifications,
    study_plans,
    users,
)

api_router = APIRouter(prefix="/api/v1")
for r in (
    auth.router,
    users.router,
    learners.router,
    curricula.subjects_router,
    curricula.router,
    assignments.router,
    assignments.submissions_router,
    evaluations.router,
    documents.router,
    ai.router,
    adaptive.router,
    study_plans.router,
    notifications.router,
    admin.router,
):
    api_router.include_router(r)
