import uuid

from fastapi import APIRouter, Depends, status

from app.models.enums import RoleName
from app.schemas.assignment import (AssignmentCreate, AssignmentResponse, AssignmentUpdate, PublishRequest,
                                    SubmissionCreate, SubmissionResponse)
from app.security.deps import CurrentUser, DbSession, require_roles
from app.services.assignments import AssignmentService, to_response

router = APIRouter(prefix="/assignments", tags=["assignments"])
submissions_router = APIRouter(prefix="/submissions", tags=["submissions"])
Author = Depends(require_roles(RoleName.TEACHER, RoleName.INSTITUTION_ADMIN))
Student = Depends(require_roles(RoleName.STUDENT))


@router.post("", response_model=AssignmentResponse, status_code=status.HTTP_201_CREATED)
def create(body: AssignmentCreate, db: DbSession, user=Author):
    return to_response(AssignmentService(db).create(body, user), True)


@router.get("", response_model=list[AssignmentResponse])
def list_assignments(user: CurrentUser, db: DbSession):
    return [to_response(a, k) for a, k in AssignmentService(db).list_for(user)]


@router.get("/{assignment_id}", response_model=AssignmentResponse)
def get(assignment_id: uuid.UUID, user: CurrentUser, db: DbSession):
    a, keys = AssignmentService(db).get_for(assignment_id, user)
    return to_response(a, keys)


@router.patch("/{assignment_id}", response_model=AssignmentResponse)
def patch(assignment_id: uuid.UUID, body: AssignmentUpdate, db: DbSession, user=Author):
    return to_response(AssignmentService(db).update(assignment_id, body, user), True)


@router.post("/{assignment_id}/publish", response_model=AssignmentResponse)
def publish(assignment_id: uuid.UUID, body: PublishRequest, db: DbSession, user=Author):
    return to_response(AssignmentService(db).publish(assignment_id, body, user), True)


@router.post("/{assignment_id}/submit", response_model=SubmissionResponse, status_code=status.HTTP_201_CREATED)
def submit(assignment_id: uuid.UUID, body: SubmissionCreate, db: DbSession, user=Student):
    return AssignmentService(db).submit(assignment_id, body, user)


@submissions_router.get("/{submission_id}", response_model=SubmissionResponse)
def get_submission(submission_id: uuid.UUID, user: CurrentUser, db: DbSession):
    return AssignmentService(db).get_submission(submission_id, user)
