from __future__ import annotations

import json
import re
from pathlib import Path

from app.gemini import get_model
from app.schemas import AnalystReport, DraftReport, StrategyOption


def _guidelines() -> dict:
    return json.loads(Path("config/editorial_guidelines.json").read_text(encoding="utf-8"))


def check_claims_against_facts(content: str, analyst_report: AnalystReport) -> dict:
    allowed_numbers = {
        str(match)
        for fact in analyst_report.computed_facts
        for match in re.findall(r"\d+(?:[.,]\d+)?", f"{fact.statement} {fact.value}")
    }
    used_numbers = set(re.findall(r"\d+(?:[.,]\d+)?", content))
    unsupported = sorted(used_numbers - allowed_numbers)
    return {
        "status": "PASS" if not unsupported else "FAIL",
        "unsupported_numbers": unsupported,
        "allowed_numbers": sorted(allowed_numbers),
    }


def check_tone_and_risk(content: str) -> dict:
    forbidden = ["bots coordonnés", "attaque artificielle", "manipulation prouvée", "comptes suspects"]
    found = [term for term in forbidden if term in content.lower()]
    return {
        "status": "PASS" if not found else "FAIL",
        "forbidden_phrases": found,
    }


def generate_draft(
    strategy: StrategyOption,
    analyst_report: AnalystReport,
    channel: str,
) -> DraftReport:
    guidelines = _guidelines()
    facts = [fact.model_dump() for fact in analyst_report.computed_facts]
    prompt = (
        f"Rédige un contenu au format {channel}. Respecte strictement la stratégie approuvée, "
        "la charte et les faits. N'ajoute aucun chiffre ou fait. N'accuse aucun compte. "
        "Le texte doit être prêt pour une validation humaine.\n\n"
        f"STRATÉGIE: {strategy.model_dump_json()}\n"
        f"FAITS: {json.dumps(facts, ensure_ascii=False)}\n"
        f"CHARTE: {json.dumps(guidelines, ensure_ascii=False)}"
    )
    draft = get_model().generate_structured(
        prompt,
        DraftReport,
        system_instruction="Tu es un rédacteur institutionnel français, factuel, neutre et prudent.",
    )
    draft.channel = channel
    fact_check = check_claims_against_facts(draft.content, analyst_report)
    tone_check = check_tone_and_risk(draft.content)
    warnings = list(draft.warnings)
    if fact_check["status"] == "FAIL":
        warnings.append(f"Nombres non validés: {fact_check['unsupported_numbers']}")
    if tone_check["status"] == "FAIL":
        warnings.append(f"Formulations à risque: {tone_check['forbidden_phrases']}")
    limit = guidelines["channel_limits"].get(channel)
    if limit and channel != "x_thread" and len(draft.content) > limit:
        warnings.append(f"Longueur {len(draft.content)} supérieure à la limite {limit}.")
    draft.warnings = warnings
    draft.claim_check_status = "PASS" if not warnings else "FAIL" if fact_check["status"] == "FAIL" else "PASS_WITH_WARNINGS"
    draft.requires_human_approval = True
    return draft
