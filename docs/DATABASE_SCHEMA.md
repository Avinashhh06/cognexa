# COGNEXA Database Schema

Generated from SQLAlchemy metadata (`app/models/`). Source of truth: PostgreSQL. Migration: `alembic/versions/0001_initial_schema.py`.

Conventions: UUID PKs (`id`), `created_at`/`updated_at` timestamptz on mutable entities, FK `ON DELETE` explicit, JSONB only for flexible metadata (`meta`, `extra`, `details`, payloads, `criteria`), enums stored as VARCHAR. **No embeddings in PostgreSQL** (Qdrant); `document_chunks.vector_id` is the Qdrant point id.

Tables: 43

## agent_events

| column | type | null | key / notes |
|---|---|---|---|
| run_id | CHAR | no | FK→agent_runs.id (CASCADE), indexed |
| sequence | INTEGER | no |  |
| event_type | VARCHAR | no |  |
| data | JSONB | no |  |
| created_at | DATETIME | no |  |
| id | CHAR | no | PK |

## agent_runs

| column | type | null | key / notes |
|---|---|---|---|
| agent_name | VARCHAR | no | indexed |
| requested_by | CHAR | yes | FK→users.id (SET NULL), indexed |
| status | VARCHAR | no | indexed |
| input_payload | JSONB | no |  |
| output_payload | JSONB | yes |  |
| model | VARCHAR | yes |  |
| prompt_tokens | INTEGER | no |  |
| completion_tokens | INTEGER | no |  |
| error | TEXT | yes |  |
| started_at | DATETIME | yes |  |
| finished_at | DATETIME | yes |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## answer_keys

| column | type | null | key / notes |
|---|---|---|---|
| question_id | CHAR | no | FK→assignment_questions.id (CASCADE), unique |
| correct_option_ids | JSONB | no |  |
| reference_answer | TEXT | yes |  |
| id | CHAR | no | PK |

## assignment_publications

| column | type | null | key / notes |
|---|---|---|---|
| assignment_id | CHAR | no | FK→assignments.id (CASCADE), indexed |
| class_id | CHAR | yes | FK→classes.id (CASCADE), indexed |
| published_by | CHAR | no | FK→users.id (RESTRICT) |
| published_at | DATETIME | no |  |
| due_at | DATETIME | yes |  |
| is_active | BOOLEAN | no |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## assignment_questions

| column | type | null | key / notes |
|---|---|---|---|
| assignment_id | CHAR | no | FK→assignments.id (CASCADE), indexed |
| position | INTEGER | no |  |
| question_type | VARCHAR | no |  |
| prompt | TEXT | no |  |
| points | FLOAT | no |  |
| topic_id | CHAR | yes | FK→topics.id (SET NULL), indexed |
| explanation | TEXT | yes |  |
| id | CHAR | no | PK |

Composite unique: (assignment_id, position)

## assignments

| column | type | null | key / notes |
|---|---|---|---|
| title | VARCHAR | no |  |
| instructions | TEXT | yes |  |
| created_by | CHAR | no | FK→users.id (RESTRICT), indexed |
| class_id | CHAR | yes | FK→classes.id (SET NULL), indexed |
| curriculum_id | CHAR | yes | FK→curricula.id (SET NULL), indexed |
| topic_id | CHAR | yes | FK→topics.id (SET NULL), indexed |
| status | VARCHAR | no | indexed |
| difficulty | VARCHAR | no |  |
| max_score | FLOAT | no |  |
| generated_by_run_id | CHAR | yes | FK→agent_runs.id (SET NULL) |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## audit_logs

| column | type | null | key / notes |
|---|---|---|---|
| actor_id | CHAR | yes | FK→users.id (SET NULL), indexed |
| action | VARCHAR | no | indexed |
| resource_type | VARCHAR | yes |  |
| resource_id | VARCHAR | yes |  |
| request_id | VARCHAR | yes |  |
| ip_address | VARCHAR | yes |  |
| details | JSONB | no |  |
| created_at | DATETIME | no |  |
| id | CHAR | no | PK |

## chapters

| column | type | null | key / notes |
|---|---|---|---|
| version_id | CHAR | no | FK→curriculum_versions.id (CASCADE), indexed |
| title | VARCHAR | no |  |
| summary | TEXT | yes |  |
| position | INTEGER | no |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Composite unique: (version_id, position)

## class_enrollments

| column | type | null | key / notes |
|---|---|---|---|
| class_id | CHAR | no | PK, FK→classes.id (CASCADE) |
| student_id | CHAR | no | PK, FK→users.id (CASCADE), indexed |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## classes

| column | type | null | key / notes |
|---|---|---|---|
| institution_id | CHAR | no | FK→institutions.id (CASCADE), indexed |
| name | VARCHAR | no |  |
| teacher_id | CHAR | yes | FK→users.id (SET NULL), indexed |
| academic_year | VARCHAR | yes |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## curricula

| column | type | null | key / notes |
|---|---|---|---|
| subject_id | CHAR | no | FK→subjects.id (RESTRICT), indexed |
| institution_id | CHAR | yes | FK→institutions.id (SET NULL), indexed |
| class_id | CHAR | yes | FK→classes.id (SET NULL), indexed |
| owner_id | CHAR | no | FK→users.id (RESTRICT), indexed |
| title | VARCHAR | no |  |
| description | TEXT | yes |  |
| status | VARCHAR | no | indexed |
| current_version_id | CHAR | yes | FK→curriculum_versions.id (SET NULL) |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## curriculum_versions

| column | type | null | key / notes |
|---|---|---|---|
| curriculum_id | CHAR | no | FK→curricula.id (CASCADE), indexed |
| version_number | INTEGER | no |  |
| generated_by_run_id | CHAR | yes | FK→agent_runs.id (SET NULL) |
| created_by | CHAR | yes | FK→users.id (SET NULL) |
| change_note | TEXT | yes |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Composite unique: (curriculum_id, version_number)

## document_chunks

| column | type | null | key / notes |
|---|---|---|---|
| version_id | CHAR | no | FK→document_versions.id (CASCADE), indexed |
| chunk_index | INTEGER | no |  |
| text | TEXT | no |  |
| token_count | INTEGER | yes |  |
| page_number | INTEGER | yes |  |
| vector_id | VARCHAR | yes | indexed |
| meta | JSONB | no |  |
| id | CHAR | no | PK |

Composite unique: (version_id, chunk_index)

## document_versions

| column | type | null | key / notes |
|---|---|---|---|
| document_id | CHAR | no | FK→documents.id (CASCADE), indexed |
| version_number | INTEGER | no |  |
| filename | VARCHAR | no |  |
| mime_type | VARCHAR | no |  |
| size_bytes | BIGINT | no |  |
| sha256 | VARCHAR | no | indexed |
| storage_uri | VARCHAR | no |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Composite unique: (document_id, version_number)

## documents

| column | type | null | key / notes |
|---|---|---|---|
| owner_id | CHAR | no | FK→users.id (RESTRICT), indexed |
| institution_id | CHAR | yes | FK→institutions.id (SET NULL), indexed |
| subject_id | CHAR | yes | FK→subjects.id (SET NULL), indexed |
| title | VARCHAR | no |  |
| doc_type | VARCHAR | no |  |
| status | VARCHAR | no | indexed |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## evaluation_feedback

| column | type | null | key / notes |
|---|---|---|---|
| evaluation_id | CHAR | no | FK→evaluations.id (CASCADE), indexed |
| question_id | CHAR | yes | FK→assignment_questions.id (SET NULL) |
| points_awarded | FLOAT | no |  |
| is_correct | BOOLEAN | yes |  |
| comment | TEXT | yes |  |
| id | CHAR | no | PK |

## evaluations

| column | type | null | key / notes |
|---|---|---|---|
| submission_id | CHAR | no | FK→submissions.id (CASCADE), unique |
| score | FLOAT | no |  |
| max_score | FLOAT | no |  |
| evaluator | VARCHAR | no |  |
| agent_run_id | CHAR | yes | FK→agent_runs.id (SET NULL) |
| summary | TEXT | yes |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## ingestion_jobs

| column | type | null | key / notes |
|---|---|---|---|
| document_version_id | CHAR | no | FK→document_versions.id (CASCADE), indexed |
| requested_by | CHAR | no | FK→users.id (RESTRICT) |
| status | VARCHAR | no | indexed |
| celery_task_id | VARCHAR | yes |  |
| attempts | INTEGER | no |  |
| chunks_created | INTEGER | no |  |
| error | TEXT | yes |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## institutions

| column | type | null | key / notes |
|---|---|---|---|
| name | VARCHAR | no | unique |
| slug | VARCHAR | no | unique |
| is_active | BOOLEAN | no |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## learner_goals

| column | type | null | key / notes |
|---|---|---|---|
| learner_id | CHAR | no | FK→learner_profiles.id (CASCADE), indexed |
| subject_id | CHAR | yes | FK→subjects.id (SET NULL) |
| description | TEXT | no |  |
| target_date | DATE | yes |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## learner_preferences

| column | type | null | key / notes |
|---|---|---|---|
| learner_id | CHAR | no | FK→learner_profiles.id (CASCADE), unique |
| preferred_difficulty | VARCHAR | no |  |
| learning_style | VARCHAR | yes |  |
| language | VARCHAR | no |  |
| extra | JSONB | no |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## learner_profiles

| column | type | null | key / notes |
|---|---|---|---|
| user_id | CHAR | no | FK→users.id (CASCADE), unique |
| grade_level | VARCHAR | yes |  |
| bio | TEXT | yes |  |
| timezone | VARCHAR | no |  |
| weekly_study_minutes | INTEGER | no |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## learner_skills

| column | type | null | key / notes |
|---|---|---|---|
| learner_id | CHAR | no | FK→learner_profiles.id (CASCADE), indexed |
| name | VARCHAR | no |  |
| self_rated_level | FLOAT | no |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Composite unique: (learner_id, name)

## learning_outcomes

| column | type | null | key / notes |
|---|---|---|---|
| topic_id | CHAR | no | FK→topics.id (CASCADE), indexed |
| description | TEXT | no |  |
| bloom_level | VARCHAR | yes |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## learning_recommendations

| column | type | null | key / notes |
|---|---|---|---|
| learner_id | CHAR | no | FK→users.id (CASCADE), indexed |
| topic_id | CHAR | yes | FK→topics.id (SET NULL) |
| kind | VARCHAR | no |  |
| rationale | TEXT | no |  |
| priority | INTEGER | no |  |
| is_dismissed | BOOLEAN | no |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## mastery_records

| column | type | null | key / notes |
|---|---|---|---|
| learner_id | CHAR | no | FK→users.id (CASCADE), indexed |
| topic_id | CHAR | no | FK→topics.id (CASCADE), indexed |
| mastery | FLOAT | no |  |
| confidence | FLOAT | no |  |
| attempts | INTEGER | no |  |
| last_assessed_at | DATETIME | yes |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Composite unique: (learner_id, topic_id)

## memberships

| column | type | null | key / notes |
|---|---|---|---|
| user_id | CHAR | no | FK→users.id (CASCADE), indexed |
| institution_id | CHAR | no | FK→institutions.id (CASCADE), indexed |
| role | VARCHAR | no |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Composite unique: (user_id, institution_id)

## prerequisites

| column | type | null | key / notes |
|---|---|---|---|
| topic_id | CHAR | no | PK, FK→topics.id (CASCADE) |
| prerequisite_topic_id | CHAR | no | PK, FK→topics.id (CASCADE), indexed |
| is_hard | BOOLEAN | no |  |

## question_options

| column | type | null | key / notes |
|---|---|---|---|
| question_id | CHAR | no | FK→assignment_questions.id (CASCADE), indexed |
| position | INTEGER | no |  |
| text | TEXT | no |  |
| id | CHAR | no | PK |

## refresh_tokens

| column | type | null | key / notes |
|---|---|---|---|
| user_id | CHAR | no | FK→users.id (CASCADE), indexed |
| token_hash | VARCHAR | no | unique |
| expires_at | DATETIME | no |  |
| revoked_at | DATETIME | yes |  |
| created_at | DATETIME | no |  |
| id | CHAR | no | PK |

## roles

| column | type | null | key / notes |
|---|---|---|---|
| name | VARCHAR | no | unique |
| description | VARCHAR | yes |  |
| id | CHAR | no | PK |

## rubrics

| column | type | null | key / notes |
|---|---|---|---|
| question_id | CHAR | no | FK→assignment_questions.id (CASCADE), unique |
| criteria | JSONB | no |  |
| id | CHAR | no | PK |

## study_plan_items

| column | type | null | key / notes |
|---|---|---|---|
| plan_id | CHAR | no | FK→study_plans.id (CASCADE), indexed |
| topic_id | CHAR | yes | FK→topics.id (SET NULL) |
| position | INTEGER | no |  |
| title | VARCHAR | no |  |
| scheduled_for | DATE | yes |  |
| estimated_minutes | INTEGER | yes |  |
| status | VARCHAR | no |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## study_plans

| column | type | null | key / notes |
|---|---|---|---|
| learner_id | CHAR | no | FK→users.id (CASCADE), indexed |
| curriculum_id | CHAR | yes | FK→curricula.id (SET NULL) |
| is_active | BOOLEAN | no | indexed |
| generated_by_run_id | CHAR | yes | FK→agent_runs.id (SET NULL) |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## subjects

| column | type | null | key / notes |
|---|---|---|---|
| name | VARCHAR | no | unique |
| code | VARCHAR | yes | unique |
| description | TEXT | yes |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## submission_answers

| column | type | null | key / notes |
|---|---|---|---|
| submission_id | CHAR | no | FK→submissions.id (CASCADE), indexed |
| question_id | CHAR | no | FK→assignment_questions.id (CASCADE), indexed |
| selected_option_ids | JSONB | no |  |
| answer_text | TEXT | yes |  |
| id | CHAR | no | PK |

Composite unique: (submission_id, question_id)

## submissions

| column | type | null | key / notes |
|---|---|---|---|
| assignment_id | CHAR | no | FK→assignments.id (CASCADE), indexed |
| student_id | CHAR | no | FK→users.id (CASCADE), indexed |
| attempt_number | INTEGER | no |  |
| status | VARCHAR | no | indexed |
| submitted_at | DATETIME | yes |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Composite unique: (assignment_id, student_id, attempt_number)

## teacher_reviews

| column | type | null | key / notes |
|---|---|---|---|
| reviewer_id | CHAR | no | FK→users.id (RESTRICT), indexed |
| target_type | VARCHAR | no | indexed |
| target_id | CHAR | no | indexed |
| decision | VARCHAR | no |  |
| comment | TEXT | yes |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## topics

| column | type | null | key / notes |
|---|---|---|---|
| chapter_id | CHAR | no | FK→chapters.id (CASCADE), indexed |
| title | VARCHAR | no |  |
| description | TEXT | yes |  |
| position | INTEGER | no |  |
| estimated_minutes | INTEGER | yes |  |
| difficulty | VARCHAR | no |  |
| source_chunk_ids | JSONB | no |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Composite unique: (chapter_id, position)

## tutor_messages

| column | type | null | key / notes |
|---|---|---|---|
| session_id | CHAR | no | FK→tutor_sessions.id (CASCADE), indexed |
| role | VARCHAR | no |  |
| content | TEXT | no |  |
| citations | JSONB | no |  |
| agent_run_id | CHAR | yes | FK→agent_runs.id (SET NULL) |
| created_at | DATETIME | no |  |
| id | CHAR | no | PK |

## tutor_sessions

| column | type | null | key / notes |
|---|---|---|---|
| student_id | CHAR | no | FK→users.id (CASCADE), indexed |
| topic_id | CHAR | yes | FK→topics.id (SET NULL) |
| title | VARCHAR | yes |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## user_roles

| column | type | null | key / notes |
|---|---|---|---|
| user_id | CHAR | no | PK, FK→users.id (CASCADE) |
| role_id | CHAR | no | PK, FK→roles.id (RESTRICT) |

## users

| column | type | null | key / notes |
|---|---|---|---|
| email | VARCHAR | no | unique, indexed |
| full_name | VARCHAR | no |  |
| password_hash | VARCHAR | no |  |
| is_active | BOOLEAN | no |  |
| last_login_at | DATETIME | yes |  |
| id | CHAR | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |
