"""Tests for lightweight LLM-generation schemas, domain validation, and mocked Gemini responses."""
from __future__ import annotations

import asyncio
import json
import uuid

import pytest
from pydantic import ValidationError

from app.agents.assignment_generator import AssignmentGenerationRequest, AssignmentGeneratorAgent, AssignmentDraft
from app.agents.curriculum_planner import CurriculumDraft, CurriculumGenerationRequest, CurriculumPlannerAgent
from app.models.enums import Difficulty
from app.services.inference.openai_provider import OpenAIInferenceGateway


def _collect_keys(obj, found: set[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            found.add(k)
            _collect_keys(v, found)
    elif isinstance(obj, list):
        for item in obj:
            _collect_keys(item, found)


def test_draft_schemas_omit_heavy_json_schema_constraints():
    for schema_cls in (CurriculumDraft, AssignmentDraft):
        js = schema_cls.model_json_schema()
        keys: set[str] = set()
        _collect_keys(js, keys)
        for forbidden in ("maxItems", "minItems", "minimum", "maximum", "exclusiveMinimum", "minLength", "maxLength", "format"):
            assert forbidden not in keys, f"{schema_cls.__name__} unexpectedly emitted {forbidden}"


def test_curriculum_planner_attaches_subject_id_and_validates(monkeypatch):
    gw = OpenAIInferenceGateway(api_key="test-key", generation_model="gemini-2.5-flash")
    subject_id = uuid.uuid4()

    async def fake_post_async(path, payload, timeout_s=None):
        assert payload["response_format"]["json_schema"]["name"] == "CurriculumDraft"
        return {
            "model": "gemini-2.5-flash",
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "title": "Physics 101",
                        "description": "Introductory mechanics",
                        "chapters": [{
                            "title": "Kinematics",
                            "summary": "Motion in 1D",
                            "topics": [{
                                "title": "Velocity",
                                "description": "Speed and direction",
                                "estimated_minutes": 45,
                                "difficulty": "beginner",
                                "outcomes": ["Compute average velocity"],
                            }],
                        }],
                    })
                }
            }],
            "usage": {"prompt_tokens": 100, "completion_tokens": 80},
        }, "req-c1"

    monkeypatch.setattr(gw, "_post_async", fake_post_async)
    agent = CurriculumPlannerAgent(gw)
    req = CurriculumGenerationRequest(subject_id=subject_id, subject_name="Physics", grade_level="Grade 11")
    cur, usage = asyncio.run(agent.plan(req))
    assert cur.subject_id == subject_id
    assert cur.title == "Physics 101"
    assert len(cur.chapters) == 1
    assert usage["model"] == "gemini-2.5-flash"


def test_curriculum_planner_rejects_invalid_domain_data(monkeypatch):
    gw = OpenAIInferenceGateway(api_key="test-key", generation_model="gemini-2.5-flash")

    async def fake_invalid(path, payload, timeout_s=None):
        return {
            "model": "gemini-2.5-flash",
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "title": "",  # invalid min_length=1 on CurriculumCreate
                        "chapters": [],
                    })
                }
            }],
        }, "req-c2"

    monkeypatch.setattr(gw, "_post_async", fake_invalid)
    agent = CurriculumPlannerAgent(gw)
    req = CurriculumGenerationRequest(subject_id=uuid.uuid4(), subject_name="Physics")
    with pytest.raises(ValidationError):
        asyncio.run(agent.plan(req))


def test_assignment_generator_attaches_ids_and_validates(monkeypatch):
    gw = OpenAIInferenceGateway(api_key="test-key", generation_model="gemini-2.5-flash")
    topic_id = uuid.uuid4()

    async def fake_post_async(path, payload, timeout_s=None):
        assert payload["response_format"]["json_schema"]["name"] == "AssignmentDraft"
        return {
            "model": "gemini-2.5-flash",
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "title": "Kinematics Quiz",
                        "instructions": "Answer all questions.",
                        "difficulty": "beginner",
                        "questions": [{
                            "question_type": "mcq",
                            "prompt": "What is the SI unit of velocity?",
                            "points": 5.0,
                            "options": [
                                {"text": "m/s", "is_correct": True},
                                {"text": "m/s^2", "is_correct": False},
                            ],
                            "explanation": "Velocity is meters per second.",
                        }],
                    })
                }
            }],
            "usage": {"prompt_tokens": 90, "completion_tokens": 70},
        }, "req-a1"

    monkeypatch.setattr(gw, "_post_async", fake_post_async)
    agent = AssignmentGeneratorAgent(gw)
    req = AssignmentGenerationRequest(topic_id=topic_id, topic_title="Velocity", difficulty=Difficulty.ADVANCED)
    asgn, usage = asyncio.run(agent.generate(req))
    assert asgn.topic_id == topic_id
    assert asgn.difficulty == Difficulty.ADVANCED  # server-enforced over draft
    assert len(asgn.questions) == 1
    assert usage["model"] == "gemini-2.5-flash"


def test_assignment_generator_rejects_invalid_mcq(monkeypatch):
    gw = OpenAIInferenceGateway(api_key="test-key", generation_model="gemini-2.5-flash")

    async def fake_invalid(path, payload, timeout_s=None):
        return {
            "model": "gemini-2.5-flash",
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "title": "Bad Quiz",
                        "questions": [{
                            "question_type": "mcq",
                            "prompt": "Pick one",
                            "points": 2.0,
                            "options": [
                                {"text": "A", "is_correct": False},
                                {"text": "B", "is_correct": False},
                            ],
                        }],
                    })
                }
            }],
        }, "req-a2"

    monkeypatch.setattr(gw, "_post_async", fake_invalid)
    agent = AssignmentGeneratorAgent(gw)
    req = AssignmentGenerationRequest(topic_title="Velocity")
    with pytest.raises(ValidationError):
        asyncio.run(agent.generate(req))
