import numpy as np
from pathlib import Path

from fastapi.testclient import TestClient

from app.local_narratives import _best_threshold
from app.gemini import _retryable_gemini_error
from app.main import app
from app.pipeline import prepare_dataset
from app.schemas import AnalystReport, FactItem
from app.strategy import assess_crisis_risk


def test_prepare_real_dataset():
    assert Path("data.xlsx").exists()
    report = prepare_dataset(Path("data.xlsx"))
    assert report["row_count"] == 35396
    assert 6200 <= report["unique_texts"] <= 6350
    assert round(report["retweet_share"], 3) == 0.858
    assert report["duplicate_urls"] == 0
    assert report["text_loss"] == 0


def test_health_and_core_tools():
    client = TestClient(app)
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["database_ready"] is True

    overview = client.post("/tools/get_corpus_overview", json={})
    assert overview.status_code == 200
    assert overview.json()["result"]["summary"]["posts"] == 35396

    peaks = client.post("/tools/detect_peaks", json={"frequency": "day", "unit": "posts"})
    assert peaks.status_code == 200
    assert peaks.json()["result"]["peaks"]

    sources = client.post("/tools/get_top_source_posts", json={"limit": 5})
    assert sources.status_code == 200
    assert len(sources.json()["result"]["sources"]) == 5


def test_coordination_language_is_prudent():
    client = TestClient(app)
    response = client.post(
        "/tools/detect_coordination_signals",
        json={"start": "2026-03-26T00:00:00", "end": "2026-03-28T00:00:00", "limit": 3},
    )
    assert response.status_code == 200
    limitations = " ".join(response.json()["limitations"]).lower()
    assert "ne prouve" in limitations
    assert "automatisation" in limitations


def test_risk_score_is_bounded():
    report = AnalystReport(
        direct_answer="Pic viral avec forte portée, médias et menaces persistantes.",
        scope={},
        computed_facts=[FactItem(statement="Forte accélération", source_tool="detect_peaks")],
    )
    risk = assess_crisis_risk(report)
    assert 0 <= risk["score"] <= 100
    assert risk["level"] in {"LOW", "MODERATE", "HIGH", "CRITICAL"}


def test_writer_is_blocked_without_strategy_approval():
    client = TestClient(app)
    case = client.post(
        "/cases",
        json={"question": "Prépare un communiqué", "requested_output": "draft", "channel": "communique"},
    )
    assert case.status_code == 200
    response = client.post(
        "/agents/write",
        json={
            "question": "Rédiger",
            "case_id": case.json()["case_id"],
            "channel": "communique",
        },
    )
    assert response.status_code == 403


def test_local_narrative_threshold_optimisation():
    target = np.array([0, 0, 0, 1, 1, 1])
    probabilities = np.array([0.1, 0.2, 0.3, 0.55, 0.7, 0.9])
    threshold, score = _best_threshold(target, probabilities)
    assert 0.25 <= threshold <= 0.75
    assert score == 1.0


def test_hybrid_classification_is_the_api_default():
    schema = TestClient(app).get("/openapi.json").json()
    parameters = schema["paths"]["/admin/classify-narratives"]["post"]["parameters"]
    mode = next(parameter for parameter in parameters if parameter["name"] == "mode")
    assert mode["schema"]["default"] == "hybrid"


def test_depleted_gemini_credits_are_not_retried():
    error = RuntimeError("429 RESOURCE_EXHAUSTED: prepayment credits are depleted")
    assert _retryable_gemini_error(error) is False
    assert _retryable_gemini_error(RuntimeError("503 temporary failure")) is True


def test_term_count_finds_spaced_and_compact_author_references():
    client = TestClient(app)
    response = client.post(
        "/tools/count_term_mentions",
        json={"query": "Twitch Gauchiste", "limit": 5},
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["posts"] >= 1600
    assert result["authored_posts"] == 13
    assert {"Twitch Gauchiste", "TwitchGauchiste"}.issubset(result["matched_variants"])
