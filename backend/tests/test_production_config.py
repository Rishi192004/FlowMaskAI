"""
Tests for production configuration, security headers, health aliases, and LLM providers.
"""
from __future__ import annotations

import json

import httpx
from fastapi.testclient import TestClient

from app.ai.llm import generate_grounded_answer
from app.core.config import Settings, settings
from app.schemas.ai import AssistantMetricFact


def test_database_url_normalization():
    s1 = Settings(DATABASE_URL="postgres://user:pass@host:5432/db")
    assert s1.DATABASE_URL == "postgresql+psycopg2://user:pass@host:5432/db"

    s2 = Settings(DATABASE_URL="postgresql://user:pass@host:5432/db")
    assert s2.DATABASE_URL == "postgresql+psycopg2://user:pass@host:5432/db"


def test_health_aliases_and_security_headers(client: TestClient):
    for path in ("/health", "/api/health", "/api/v1/health"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert resp.headers.get("X-Frame-Options") == "DENY"
        assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_openai_compatible_llm_provider(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == httpx.URL("https://api.example.com/v1/chat/completions")
        assert request.headers["Authorization"] == "Bearer test-key"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"answer": "Approval delays represent the primary bottleneck."}
                            )
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(settings, "LLM_PROVIDER", "openai_compatible")
    monkeypatch.setattr(settings, "LLM_API_BASE_URL", "https://api.example.com/v1")
    monkeypatch.setattr(settings, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(settings, "LLM_MODEL", "llama-3.3-70b-versatile")

    with httpx.Client(transport=httpx.MockTransport(handler)) as mock_client:
        answer = generate_grounded_answer(
            question="What is our biggest bottleneck?",
            intent="BOTTLENECK",
            measured_facts=[
                AssistantMetricFact(
                    key="bottleneck.1.activity",
                    label="Rank 1 activity",
                    value="Manager Approval",
                    display_value="Manager Approval",
                    source="analytics.bottlenecks",
                )
            ],
            configured_baselines=[],
            recommendations=[],
            client=mock_client,
        )

    assert answer == "Approval delays represent the primary bottleneck."
