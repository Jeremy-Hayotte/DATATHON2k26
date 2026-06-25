from __future__ import annotations

import json
from typing import Any, Callable

from app import analytics
from app.cases import get_case, update_case
from app.gemini import ModelUnavailable, get_model
from app.narratives import TOOLS as NARRATIVE_TOOLS
from app.schemas import (
    AgentRequest,
    AnalystReport,
    AnalystSynthesis,
    FactItem,
    StrategyOption,
    ToolRequest,
)
from app.strategy import generate_strategy
from app.writing import generate_draft


TOOL_DESCRIPTIONS = {
    "get_corpus_overview": "Taille, période, types de publications et proportions globales du corpus.",
    "search_posts": "Recherche des publications contenant une expression et retourne des exemples.",
    "count_term_mentions": "Compte exhaustivement une expression ou un nom d'auteur dans le corpus. Obligatoire avant d'affirmer une absence.",
    "search_authors": "Recherche les comptes dont le nom correspond totalement ou partiellement à une chaîne.",
    "get_post_details": "Récupère une publication complète par identifiant ou URL.",
    "get_source_post": "Récupère le texte intégral et les métriques d'une publication source.",
    "get_volume_timeseries": "Série temporelle du volume, des textes distincts ou des auteurs.",
    "detect_peaks": "Détecte les pics statistiques de volume.",
    "get_crisis_phases": "Décrit les phases temporelles de la crise.",
    "compare_time_windows": "Compare deux périodes définies.",
    "get_top_source_posts": "Classe les principales sources selon leur nombre de retweets.",
    "find_probable_sources": "Identifie sources initiales, accélérateurs et pivots institutionnels probables.",
    "analyze_cascade": "Analyse la cascade de diffusion d'une publication précise.",
    "detect_viral_event": "Combine chronologie et propagation pour caractériser un événement viral.",
    "get_top_actors": "Classe les auteurs les plus actifs.",
    "analyze_actor": "Produit le profil d'activité d'un auteur précis.",
    "get_early_amplifiers": "Identifie les amplificateurs précoces probables.",
    "get_narrative_distribution": "Mesure la distribution des narratifs classifiés.",
    "get_narrative_examples": "Retourne des exemples probants pour un ou plusieurs narratifs.",
    "track_narrative": "Suit un ou plusieurs narratifs dans le temps.",
    "compare_narratives": "Compare les narratifs entre deux périodes.",
    "get_recurring_phrases": "Calcule les expressions récurrentes et leurs auteurs distincts.",
    "get_sentiment_distribution": "Décrit la distribution du sentiment fourni dans le corpus.",
    "detect_coordination_signals": "Détecte des signaux exploratoires de co-retweet et de synchronie.",
    "get_coordination_evidence": "Retourne les éléments soutenant les signaux de coordination.",
}


def _tool_declarations() -> list[dict[str, Any]]:
    properties = {
        "query": {"type": "string", "description": "Expression ou texte à rechercher."},
        "author": {"type": "string", "description": "Nom ou identifiant d'auteur."},
        "post_id": {"type": "string", "description": "Identifiant interne ou identifiant X."},
        "source_url": {"type": "string", "description": "URL exacte d'une publication source."},
        "start": {"type": "string", "description": "Début ISO 8601 inclus."},
        "end": {"type": "string", "description": "Fin ISO 8601 exclue."},
        "unit": {"type": "string", "enum": ["posts", "unique_texts", "authors"]},
        "frequency": {"type": "string", "enum": ["15min", "hour", "day"]},
        "limit": {"type": "integer", "minimum": 1, "maximum": 20},
        "narrative_ids": {"type": "array", "items": {"type": "string"}},
        "post_types": {"type": "array", "items": {"type": "string"}},
        "window_a_start": {"type": "string"},
        "window_a_end": {"type": "string"},
        "window_b_start": {"type": "string"},
        "window_b_end": {"type": "string"},
        "sensitivity": {"type": "number", "minimum": 0.1, "maximum": 20},
    }
    required = {
        "search_posts": ["query"],
        "count_term_mentions": ["query"],
        "search_authors": ["query"],
        "analyze_actor": ["author"],
        "analyze_cascade": ["post_id"],
        "get_post_details": ["post_id"],
        "get_source_post": ["post_id"],
        "get_narrative_examples": ["narrative_ids"],
        "track_narrative": ["narrative_ids"],
        "compare_narratives": ["window_a_start", "window_a_end", "window_b_start", "window_b_end"],
        "compare_time_windows": ["window_a_start", "window_a_end", "window_b_start", "window_b_end"],
    }
    return [
        {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required.get(name, []),
                "additionalProperties": False,
            },
        }
        for name, description in TOOL_DESCRIPTIONS.items()
    ]


def _evidence_id(item: dict[str, Any]) -> str:
    if item.get("evidence_type") == "aggregate_count" and item.get("query"):
        return f"aggregate:count_term_mentions:{item['query']}"
    for key in ("post_id", "source_native_id", "native_post_id", "author_id", "url", "source_url"):
        if item.get(key):
            return f"{key}:{item[key]}"
    serialized = json.dumps(item, ensure_ascii=False, default=str, sort_keys=True)
    return f"evidence:{abs(hash(serialized)) % 10**12}"


def analyze_question(payload: AgentRequest) -> AnalystReport:
    outputs: list[dict[str, Any]] = []
    evidence_by_id: dict[str, dict[str, Any]] = {}
    limitations: list[str] = []
    selected: list[str] = []

    def execute_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        function: Callable | None = NARRATIVE_TOOLS.get(tool_name) or analytics.TOOLS.get(tool_name)
        if function is None or tool_name not in TOOL_DESCRIPTIONS:
            raise ValueError(f"Outil non autorisé: {tool_name}")
        request = ToolRequest.model_validate(arguments)
        response = function(request)
        selected.append(tool_name)
        limitations.extend(response.limitations)
        local_evidence = []
        for item in response.evidence[:20]:
            evidence_id = _evidence_id(item)
            enriched = {"evidence_id": evidence_id, **item}
            evidence_by_id[evidence_id] = enriched
            local_evidence.append(enriched)
        record = {
            "tool": tool_name,
            "arguments": request.model_dump(mode="json", exclude_none=True),
            "result": response.result,
            "evidence": local_evidence,
            "method": response.method,
            "limitations": response.limitations,
        }
        outputs.append(record)
        return record

    try:
        model = get_model()
        autonomous = model.run_tool_loop(
            payload.question,
            _tool_declarations(),
            execute_tool,
            max_tool_calls=8,
            system_instruction=(
                "Tu es l'Agent Analyste d'une cellule de crise. Choisis et enchaîne toi-même "
                "les outils nécessaires. Utilise au moins un outil. Pour toute question sur la "
                "présence ou l'absence d'un terme, compte, hashtag ou expression, appelle "
                "count_term_mentions avant de conclure. Utilise search_posts pour les exemples, "
                "search_authors puis analyze_actor pour un compte, et get_post_details ou "
                "get_source_post pour lire une preuve intégrale. Ne propose aucune stratégie. "
                "Ne conclus jamais automatiquement à une manipulation. Une succession temporelle "
                "ne prouve pas qu'une publication a causé une décision institutionnelle."
            ),
        )
        if not outputs:
            execute_tool("get_corpus_overview", {})
        compact = json.dumps(outputs, ensure_ascii=False, default=str)[:80000]
        synthesis = model.generate_structured(
            (
                "Produis la réponse finale uniquement à partir des appels d'outils. Chaque fait "
                "doit indiquer source_tool et les evidence_ids exacts qui le prouvent. N'associe "
                "jamais une preuve sans rapport avec le fait. Distingue faits, résultats de modèle "
                "et interprétations. Une absence ne peut être affirmée qu'après un comptage "
                "exhaustif à zéro et vaut uniquement dans le corpus observé. N'affirme aucun lien "
                "causal à partir d'une simple proximité temporelle ; formule-le comme hypothèse.\n\n"
                f"QUESTION: {payload.question}\n"
                f"CONCLUSION PROVISOIRE: {autonomous['final_text']}\n"
                f"APPELS ET RÉSULTATS: {compact}"
            ),
            AnalystSynthesis,
            system_instruction=(
                "Tu es un analyste de crise neutre, sourcé et prudent. "
                "Tu n'inventes aucun fait absent des outils."
            ),
        )
        used_ids = {
            evidence_id
            for fact in synthesis.computed_facts
            for evidence_id in fact.evidence_ids
            if evidence_id in evidence_by_id
        }
        selected_evidence = [evidence_by_id[evidence_id] for evidence_id in used_ids]
        if not selected_evidence:
            selected_evidence = list(evidence_by_id.values())[:10]
        report = AnalystReport(
            direct_answer=synthesis.direct_answer,
            scope={},
            computed_facts=[
                FactItem(
                    statement=fact.statement,
                    value=fact.value,
                    source_tool=fact.source_tool,
                    evidence_ids=[
                        evidence_id for evidence_id in fact.evidence_ids
                        if evidence_id in evidence_by_id
                    ],
                )
                for fact in synthesis.computed_facts
            ],
            model_results=[
                {
                    "tool": record["tool"],
                    "arguments": record["arguments"],
                    "method": record["method"],
                }
                for record in outputs
            ],
            interpretations=synthesis.interpretations,
            evidence=selected_evidence[:20],
            limitations=list(dict.fromkeys(synthesis.limitations + limitations))[:10],
            tools_used=list(dict.fromkeys(selected)),
        )
    except ModelUnavailable:
        execute_tool("get_corpus_overview", {})
        report = AnalystReport(
            direct_answer=(
                "Les outils analytiques sont disponibles, mais Gemini n'est pas configuré "
                "pour sélectionner et synthétiser leurs résultats."
            ),
            scope={},
            computed_facts=[
                FactItem(
                    statement=f"Résultat disponible pour {record['tool']}",
                    source_tool=record["tool"],
                )
                for record in outputs
            ],
            model_results=outputs,
            evidence=list(evidence_by_id.values())[:10],
            limitations=list(dict.fromkeys(limitations))[:10],
            tools_used=list(dict.fromkeys(selected)),
        )

    if payload.case_id:
        update_case(
            payload.case_id,
            status="ANALYSIS_COMPLETE",
            field="analyst_report",
            value=report.model_dump(mode="json"),
        )
    return report


def strategize(payload: AgentRequest):
    if not payload.case_id:
        raise ValueError("case_id est requis.")
    case = get_case(payload.case_id)
    if not case.get("analyst_report"):
        analyze_question(AgentRequest(question=case["question"], case_id=payload.case_id))
        case = get_case(payload.case_id)
    report = AnalystReport.model_validate(case["analyst_report"])
    strategy = generate_strategy(report)
    update_case(
        payload.case_id,
        status="AWAITING_STRATEGY_APPROVAL",
        field="strategy",
        value=strategy.model_dump(mode="json"),
    )
    return strategy


def write(payload: AgentRequest):
    if not payload.case_id:
        raise ValueError("case_id est requis.")
    case = get_case(payload.case_id)
    if case["status"] != "STRATEGY_APPROVED":
        raise PermissionError("La stratégie doit être approuvée avant la rédaction.")
    selected = next(
        (
            approval["selected_option"]
            for approval in reversed(case["approvals"])
            if approval["stage"] == "strategy"
        ),
        None,
    )
    options = case["strategy"]["options"]
    option_data = next((item for item in options if item["option_id"] == selected), options[0])
    option = StrategyOption.model_validate(option_data)
    report = AnalystReport.model_validate(case["analyst_report"])
    channel = payload.channel or case.get("channel") or "communique"
    draft = generate_draft(option, report, channel)
    update_case(
        payload.case_id,
        status="AWAITING_FINAL_APPROVAL",
        field="draft",
        value=draft.model_dump(mode="json"),
    )
    return draft
