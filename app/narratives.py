from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from app.config import get_settings
from app.db import connection, table_exists
from app.gemini import ModelUnavailable, get_model
from app.schemas import NarrativeBatch, ToolRequest, ToolResponse, Scope


def _taxonomy() -> list[dict]:
    return json.loads(Path("config/narratives.json").read_text(encoding="utf-8"))


def _ensure_tables() -> None:
    with connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS text_classification_status (
                text_id VARCHAR PRIMARY KEY,
                status VARCHAR,
                attempts INTEGER DEFAULT 0,
                error VARCHAR,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS post_narratives (
                text_id VARCHAR,
                narrative_id VARCHAR,
                confidence DOUBLE,
                uncertain BOOLEAN,
                justification VARCHAR,
                method VARCHAR,
                model_version VARCHAR,
                classified_at TIMESTAMP,
                PRIMARY KEY (text_id, narrative_id)
            );
            """
        )


def classify_pending_texts(resume: bool = False, limit: int | None = None) -> dict:
    _ensure_tables()
    settings = get_settings()
    taxonomy = _taxonomy()
    allowed = {item["id"] for item in taxonomy}
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO text_classification_status (text_id, status)
            SELECT text_id, 'pending' FROM unique_texts
            ON CONFLICT (text_id) DO NOTHING
            """
        )
        status_clause = "status IN ('pending','failed')" if resume else "status='pending'"
        query = f"""
            SELECT u.text_id, u.text
            FROM unique_texts u JOIN text_classification_status s USING(text_id)
            WHERE {status_clause}
            ORDER BY u.first_seen
        """
        if limit:
            query += f" LIMIT {int(limit)}"
        pending = conn.execute(query).fetch_df()
    if pending.empty:
        return {"status": "complete", "processed": 0, "remaining": 0}

    model = get_model()
    processed, failed = 0, 0
    taxonomy_text = "\n".join(
        f"- {item['id']}: {item['name']} — {item['description']}" for item in taxonomy
    )
    for start in range(0, len(pending), settings.gemini_batch_size):
        batch = pending.iloc[start : start + settings.gemini_batch_size]
        inputs = [{"text_id": row.text_id, "text": row.text[:3000]} for row in batch.itertuples()]
        prompt = (
            "Classe chaque texte français dans un ou plusieurs narratifs de la taxonomie. "
            "N'utilise que les identifiants autorisés. Choisis autre_incertain si nécessaire. "
            "La justification doit faire moins de 25 mots.\n\n"
            f"TAXONOMIE:\n{taxonomy_text}\n\nTEXTES:\n"
            f"{json.dumps(inputs, ensure_ascii=False)}"
        )
        try:
            output = model.generate_structured(
                prompt,
                NarrativeBatch,
                system_instruction=(
                    "Tu es un classifieur multi-label neutre. Tu classes des récits, "
                    "sans décider si les affirmations sont vraies."
                ),
            )
            returned = {item.text_id: item for item in output.items}
            with connection() as conn:
                for row in batch.itertuples():
                    item = returned.get(row.text_id)
                    if not item:
                        raise ValueError(f"Classification absente pour {row.text_id}")
                    labels = [label for label in item.labels if label in allowed] or ["autre_incertain"]
                    conn.execute("DELETE FROM post_narratives WHERE text_id=?", [row.text_id])
                    for label in labels:
                        conn.execute(
                            """
                            INSERT INTO post_narratives VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            [
                                row.text_id, label, 0.5 if item.uncertain else 1.0,
                                item.uncertain, item.justification_short, "gemini_multilabel",
                                settings.gemini_model, datetime.now(timezone.utc),
                            ],
                        )
                    conn.execute(
                        """
                        UPDATE text_classification_status
                        SET status=?, attempts=attempts+1, error=NULL, updated_at=CURRENT_TIMESTAMP
                        WHERE text_id=?
                        """,
                        ["uncertain" if item.uncertain else "success", row.text_id],
                    )
                    processed += 1
        except Exception as exc:
            failed += len(batch)
            with connection() as conn:
                for row in batch.itertuples():
                    conn.execute(
                        """
                        UPDATE text_classification_status
                        SET status='failed', attempts=attempts+1, error=?, updated_at=CURRENT_TIMESTAMP
                        WHERE text_id=?
                        """,
                        [str(exc)[:1000], row.text_id],
                    )
    with connection(read_only=True) as conn:
        remaining = conn.execute(
            "SELECT COUNT(*) FROM text_classification_status WHERE status IN ('pending','failed')"
        ).fetchone()[0]
    return {"status": "complete" if remaining == 0 else "partial", "processed": processed, "failed": failed, "remaining": remaining}


def _where(request: ToolRequest) -> tuple[str, list]:
    clauses, params = [], []
    if request.start:
        clauses.append("p.created_at >= ?")
        params.append(request.start)
    if request.end:
        clauses.append("p.created_at < ?")
        params.append(request.end)
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def _response(request: ToolRequest, result: dict, evidence: list[dict], method: str) -> ToolResponse:
    return ToolResponse(
        scope=Scope(start=request.start, end=request.end, unit=request.unit),
        result=result,
        evidence=evidence[:20],
        method={"name": method, "version": "1.0"},
        limitations=[
            "Les narratifs sont des résultats de modèle et doivent être confrontés à des exemples.",
            "Les retweets héritent de la classification du texte distinct et ne représentent pas des opinions indépendantes.",
            "Les prédictions locales peu confiantes sont signalées pour faciliter la revue humaine.",
        ],
    )


def get_narrative_distribution(request: ToolRequest) -> ToolResponse:
    _ensure_tables()
    where, params = _where(request)
    unit = {"posts": "COUNT(*)", "unique_texts": "COUNT(DISTINCT p.text_id)", "authors": "COUNT(DISTINCT p.author_id)"}[request.unit]
    narrative_clause = ""
    if request.narrative_ids:
        placeholders = ",".join(["?"] * len(request.narrative_ids))
        narrative_clause = (" AND " if where else " WHERE ") + f"pn.narrative_id IN ({placeholders})"
        params.extend(request.narrative_ids)
    with connection(read_only=True) as conn:
        frame = conn.execute(
            f"""
            SELECT pn.narrative_id, n.name, {unit} AS count,
                   COUNT(DISTINCT p.author_id) AS distinct_authors,
                   COUNT(DISTINCT p.text_id) AS distinct_texts,
                   COUNT(DISTINCT CASE WHEN pn.uncertain THEN p.text_id END) AS uncertain_texts,
                   AVG(pn.confidence) AS avg_confidence
            FROM posts p
            JOIN post_narratives pn USING(text_id)
            JOIN narratives n USING(narrative_id)
            {where}{narrative_clause}
            GROUP BY pn.narrative_id, n.name
            ORDER BY count DESC
            """,
            params,
        ).fetch_df()
    total = frame["count"].sum() if len(frame) else 0
    if total:
        frame["share"] = frame["count"] / total
    return _response(request, {"narratives": frame.to_dict("records")}, [], "classified_narrative_distribution")


def get_narrative_examples(request: ToolRequest) -> ToolResponse:
    _ensure_tables()
    if not request.narrative_ids:
        raise ValueError("narrative_ids doit contenir au moins un narratif.")
    with connection(read_only=True) as conn:
        placeholders = ",".join(["?"] * len(request.narrative_ids))
        frame = conn.execute(
            f"""
            SELECT p.post_id, p.url, p.created_at, p.author_name,
                   LEFT(p.text, 500) AS excerpt, p.observed_engagement,
                   pn.narrative_id, pn.uncertain
            FROM posts p JOIN post_narratives pn USING(text_id)
            WHERE pn.narrative_id IN ({placeholders})
            ORDER BY p.observed_engagement DESC, p.created_at ASC
            LIMIT ?
            """,
            request.narrative_ids + [request.limit],
        ).fetch_df()
    records = frame.to_dict("records")
    return _response(request, {"examples": records}, records, "narrative_example_selection")


def track_narrative(request: ToolRequest) -> ToolResponse:
    _ensure_tables()
    if not request.narrative_ids:
        raise ValueError("narrative_ids doit contenir au moins un narratif.")
    where, params = _where(request)
    connector = " AND " if where else " WHERE "
    placeholders = ",".join(["?"] * len(request.narrative_ids))
    params.extend(request.narrative_ids)
    with connection(read_only=True) as conn:
        frame = conn.execute(
            f"""
            SELECT date_trunc('day', p.created_at) AS day, pn.narrative_id,
                   COUNT(*) AS posts, COUNT(DISTINCT p.text_id) AS unique_texts,
                   COUNT(DISTINCT p.author_id) AS authors
            FROM posts p JOIN post_narratives pn USING(text_id)
            {where}{connector}pn.narrative_id IN ({placeholders})
            GROUP BY day, pn.narrative_id ORDER BY day
            """,
            params,
        ).fetch_df()
    return _response(request, {"series": frame.to_dict("records")}, [], "daily_narrative_tracking")


def compare_narratives(request: ToolRequest) -> ToolResponse:
    if not all([request.window_a_start, request.window_a_end, request.window_b_start, request.window_b_end]):
        raise ValueError("Les deux fenêtres sont requises.")
    a_req = request.model_copy(update={"start": request.window_a_start, "end": request.window_a_end})
    b_req = request.model_copy(update={"start": request.window_b_start, "end": request.window_b_end})
    a = pd.DataFrame(get_narrative_distribution(a_req).result["narratives"])
    b = pd.DataFrame(get_narrative_distribution(b_req).result["narratives"])
    if a.empty and b.empty:
        merged = pd.DataFrame()
    else:
        merged = a[["narrative_id", "name", "share"]].merge(
            b[["narrative_id", "name", "share"]],
            on=["narrative_id", "name"],
            how="outer",
            suffixes=("_a", "_b"),
        ).fillna(0)
        merged["share_delta"] = merged["share_b"] - merged["share_a"]
        merged = merged.sort_values("share_delta", ascending=False)
    return _response(request, {"comparison": merged.to_dict("records")}, [], "narrative_window_comparison")


TOOLS = {
    "get_narrative_distribution": get_narrative_distribution,
    "get_narrative_examples": get_narrative_examples,
    "track_narrative": track_narrative,
    "compare_narratives": compare_narratives,
}
