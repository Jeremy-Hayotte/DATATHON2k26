from __future__ import annotations

import json
from pathlib import Path

from app.schemas import AnalystReport, StrategyReport, ToolRequest, ToolResponse, Scope
from app.gemini import get_model


def _playbook() -> list[dict]:
    return json.loads(Path("config/response_playbook.json").read_text(encoding="utf-8"))


def assess_crisis_risk(report: AnalystReport) -> dict:
    text = json.dumps(report.model_dump(), ensure_ascii=False).lower()
    score = 0
    drivers = []
    dimensions = {
        "velocity": (25, ["pic", "accélération", "viral", "anomaly", "vitesse"]),
        "reach": (15, ["reach", "portée", "audience", "followers"]),
        "persistence": (15, ["persistance", "longue traîne", "seconde vague", "résurgence"]),
        "community_crossing": (15, ["communauté", "média", "politique", "pont"]),
        "media_politics": (10, ["média", "politique", "député", "journaliste"]),
        "negativity": (10, ["négatif", "agressif", "hostile", "insulte"]),
        "safety": (10, ["menace", "harcèlement", "sécurité"]),
    }
    for dimension, (weight, keywords) in dimensions.items():
        matches = sum(keyword in text for keyword in keywords)
        contribution = min(weight, round(weight * min(matches / 2, 1)))
        score += contribution
        if contribution:
            drivers.append(f"{dimension}: {contribution}/{weight}")
    level = "LOW" if score < 25 else "MODERATE" if score < 50 else "HIGH" if score < 75 else "CRITICAL"
    return {"score": score, "level": level, "drivers": drivers}


def get_response_playbook(_: ToolRequest) -> ToolResponse:
    return ToolResponse(
        scope=Scope(),
        result={"options": _playbook()},
        method={"name": "validated_response_playbook", "version": "1.0"},
        limitations=["Le playbook aide à structurer la décision mais ne remplace pas l'expertise de la cellule de crise."],
    )


def generate_strategy(report: AnalystReport) -> StrategyReport:
    risk = assess_crisis_risk(report)
    prompt = (
        "À partir du diagnostic JSON et du playbook, propose exactement trois options : "
        "surveillance/silence, clarification ciblée et prise de parole structurée. "
        "Chaque option doit préciser bénéfices, risques, timing, public, canal, preuves et suivi. "
        "Ne propose aucune publication automatique.\n\n"
        f"RISQUE DÉTERMINISTE: {json.dumps(risk, ensure_ascii=False)}\n"
        f"PLAYBOOK: {json.dumps(_playbook(), ensure_ascii=False)}\n"
        f"DIAGNOSTIC: {report.model_dump_json()}"
    )
    model = get_model()
    strategy = model.generate_structured(
        prompt,
        StrategyReport,
        system_instruction=(
            "Tu es un stratège de communication de crise neutre. "
            "Tu proposes plusieurs options proportionnées, sans transformer une hypothèse en fait."
        ),
    )
    strategy.risk_score = risk["score"]
    strategy.risk_level = risk["level"]
    strategy.risk_drivers = risk["drivers"]
    strategy.requires_human_approval = True
    return strategy


def get_validated_facts(report: AnalystReport) -> list[dict]:
    return [fact.model_dump() for fact in report.computed_facts]


def compare_response_options(strategy: StrategyReport) -> list[dict]:
    return [
        {
            "option_id": option.option_id,
            "name": option.name,
            "benefit_count": len(option.benefits),
            "risk_count": len(option.risks),
            "timing": option.timing,
            "channel": option.channel,
        }
        for option in strategy.options
    ]

