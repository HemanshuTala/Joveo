from __future__ import annotations

from typing import Any, Dict

from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import make_mock_postings


def test_api_health_and_validation_errors():
    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok"
        assert body["database_connected"] is True

        # Invalid empty request
        bad = client.post("/api/analysis/start", json={})
        assert bad.status_code == 422

        # Unknown thread resume
        unknown = client.post("/api/analysis/thr_does_not_exist/resume", json={"answers": {}})
        assert unknown.status_code == 404


def test_api_full_hitl_flow_and_exports(monkeypatch):
    mock_posts = make_mock_postings(16)

    def fake_search_invoke(args: Dict[str, Any]):
        return {
            "provider": "Adzuna",
            "total_available": len(mock_posts),
            "postings": mock_posts,
            "page": 1,
            "results_per_page": 25,
            "country": "in",
        }

    monkeypatch.setattr("app.agents.nodes.search_jobs", type("T", (), {"invoke": staticmethod(fake_search_invoke)})())

    with TestClient(app) as client:
        # 1. Start ambiguous request synchronously (sync=true)
        start_resp = client.post(
            "/api/analysis/start?sync=true",
            json={"prompt": "Need a senior developer"},
        )
        assert start_resp.status_code == 202
        data = start_resp.json()
        thread_id = data["thread_id"]
        assert data["status"] == "waiting_for_clarification"
        assert len(data["clarification_questions"]) >= 2

        # 2. Resume same thread with answers
        resume_resp = client.post(
            f"/api/analysis/{thread_id}/resume?sync=true",
            json={
                "answers": {
                    "q_role": "Senior React Developer",
                    "q_location": "Bangalore, India",
                    "q_experience": "3-5 years",
                }
            },
        )
        assert resume_resp.status_code == 200
        resumed = resume_resp.json()
        assert resumed["status"] == "completed"

        # 3. Fetch result, postings, history, overview
        result_resp = client.get(f"/api/analysis/{thread_id}/result")
        assert result_resp.status_code == 200
        result_json = result_resp.json()
        assert result_json["market_brief"]["demand"]["total_postings"] == 16
        assert "Senior React Developer" in result_json["markdown_report"]

        postings_resp = client.get(f"/api/analysis/{thread_id}/postings")
        assert postings_resp.status_code == 200
        assert postings_resp.json()["total_count"] == 16

        overview_resp = client.get("/api/analysis/overview")
        assert overview_resp.status_code == 200
        assert overview_resp.json()["completed_analyses"] == 1
        assert overview_resp.json()["job_postings_analysed"] == 16

        # 4. Exports (JSON, Markdown, PDF)
        assert client.get(f"/api/analysis/{thread_id}/export/json").status_code == 200
        assert client.get(f"/api/analysis/{thread_id}/export/markdown").status_code == 200
        pdf_resp = client.get(f"/api/analysis/{thread_id}/export/pdf")
        assert pdf_resp.status_code == 200
        assert pdf_resp.headers["content-type"] == "application/pdf"
        assert pdf_resp.content[:4] == b"%PDF"
