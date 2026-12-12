# COGNEXA API Specification (checkpoint 1)
Base: `/api/v1`. Live OpenAPI: `/docs`. Auth: `Authorization: Bearer <access>` unless noted. Errors: see INTEGRATION_CONTRACT §6.

## Implemented & tested [LIVE]
| Method | Path | Auth | Notes |
|---|---|---|---|
| POST | /auth/register | public | body `{email,password(min10, letters+digits),full_name,role: student\|teacher}`; teacher → 403 unless `ALLOW_SELF_REGISTER_TEACHER`; 201 `UserResponse` |
| POST | /auth/login | public | rate limited; → `TokenPair` |
| POST | /auth/refresh | public | rotation; reuse → 401 + family revoked |
| POST | /auth/logout | any | body `{refresh_token}`; 204 |
| GET | /auth/me | any | `UserResponse` |
| GET/PATCH | /users/me | any | PATCH `{full_name}` |
| GET | /users/{id} | self / admin / teacher of enrolled student | else 404 |
| GET/PATCH | /learners/me/profile | student | |
| GET | /learners/me/progress, /learners/me/mastery | student | mastery empty until adaptive module writes |
| GET/POST | /subjects | any / teacher+inst_admin | name/code unique → 409 |
| GET/POST | /curricula | any(visible) / teacher+ | POST accepts nested chapters→topics→outcomes; creates version 1 (draft) |
| GET | /curricula/{id}, /curricula/{id}/topics | owner/admin, or approved | |
| POST/GET | /assignments | teacher+ / role-filtered | POST requires ≥1 question; validated per type |
| GET/PATCH | /assignments/{id} | manager / enrolled student(published) | PATCH draft only (409 otherwise) |
| POST | /assignments/{id}/publish | manager | body `{class_id?, due_at?}` |
| POST | /assignments/{id}/submit | student | validates question/option membership, dup answers, deadline; auto attempt_number |
| GET | /submissions/{id} | owner student / assignment manager | others 404 |
| GET | /health, /ready | public | |

## Pending in core [PLANNED] — contracts fixed, see ID1_PROGRESS.md
`POST /submissions/{id}/evaluate`, `GET /learners/me/results`, study-plan trio, documents + ingestion jobs, `/ai/*` + `GET /ai/runs/{id}`, curriculum approve/review endpoint, admin user/role/institution/class management, teacher/admin dashboards.
