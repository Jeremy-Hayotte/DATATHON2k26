from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import MiniBatchKMeans
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from app.config import get_settings
from app.db import connection
from app.gemini import get_model
from app.schemas import NarrativeBatch


def _taxonomy() -> list[dict]:
    return json.loads(Path("config/narratives.json").read_text(encoding="utf-8"))


def _ensure_tables() -> None:
    with connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS narrative_annotation_sample (
                text_id VARCHAR PRIMARY KEY,
                sample_order INTEGER,
                sampling_stratum VARCHAR,
                status VARCHAR DEFAULT 'pending',
                attempts INTEGER DEFAULT 0,
                error VARCHAR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS narrative_training_labels (
                text_id VARCHAR,
                narrative_id VARCHAR,
                source VARCHAR,
                confidence DOUBLE,
                validated_by_human BOOLEAN DEFAULT FALSE,
                justification VARCHAR,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (text_id, narrative_id)
            );
            CREATE TABLE IF NOT EXISTS narrative_model_runs (
                model_run_id VARCHAR PRIMARY KEY,
                model_type VARCHAR,
                embedding_model VARCHAR,
                training_rows INTEGER,
                metrics JSON,
                artifact_path VARCHAR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        columns = {
            row[0]
            for row in conn.execute("DESCRIBE narrative_annotation_sample").fetchall()
        }
        if "annotation_wave" not in columns:
            conn.execute(
                "ALTER TABLE narrative_annotation_sample ADD COLUMN annotation_wave INTEGER DEFAULT 1"
            )
        if "selection_score" not in columns:
            conn.execute(
                "ALTER TABLE narrative_annotation_sample ADD COLUMN selection_score DOUBLE"
            )


def _embedding_assets() -> tuple[np.ndarray, pd.DataFrame]:
    from app.pipeline import compute_embeddings

    settings = get_settings()
    embedding_path = settings.artifacts_path / "text_embeddings.npy"
    ids_path = settings.artifacts_path / "text_embedding_ids.parquet"
    if not embedding_path.exists() or not ids_path.exists():
        compute_embeddings()
    embeddings = np.load(embedding_path)
    ids = pd.read_parquet(ids_path)
    if len(ids) != len(embeddings):
        raise RuntimeError("Les identifiants et les embeddings ne sont pas alignés.")
    return embeddings, ids


def create_training_sample(size: int | None = None, force: bool = False) -> dict:
    """Select a reproducible mix of high-impact and semantically diverse texts."""
    _ensure_tables()
    settings = get_settings()
    size = size or settings.narrative_training_sample_size
    with connection(read_only=True) as conn:
        existing = conn.execute("SELECT COUNT(*) FROM narrative_annotation_sample").fetchone()[0]
    if existing and not force:
        return {
            "status": "cached",
            "rows": int(existing),
            "message": "Utilisez --force pour reconstruire l'échantillon.",
        }

    embeddings, ids = _embedding_assets()
    with connection(read_only=True) as conn:
        texts = conn.execute(
            """
            SELECT text_id, text, first_seen, post_count, author_count
            FROM unique_texts
            ORDER BY text_id
            """
        ).fetch_df()
    frame = ids.merge(texts, on="text_id", how="left")
    if frame["text"].isna().any():
        raise RuntimeError("Certains embeddings ne correspondent plus à la table unique_texts.")
    size = min(size, len(frame))
    impact_count = min(max(size // 6, 1), size)
    impact_indices = frame.nlargest(impact_count, ["post_count", "author_count"]).index.to_numpy()

    remaining_indices = np.setdiff1d(np.arange(len(frame)), impact_indices)
    diversity_count = size - len(impact_indices)
    diverse_indices: list[int] = []
    if diversity_count:
        model = MiniBatchKMeans(
            n_clusters=diversity_count,
            random_state=42,
            batch_size=min(1024, len(remaining_indices)),
            n_init=5,
        )
        matrix = embeddings[remaining_indices]
        clusters = model.fit_predict(matrix)
        distances = model.transform(matrix)
        for cluster_id in range(diversity_count):
            members = np.where(clusters == cluster_id)[0]
            if not len(members):
                continue
            closest = members[np.argmin(distances[members, cluster_id])]
            diverse_indices.append(int(remaining_indices[closest]))
    chosen = list(dict.fromkeys(impact_indices.tolist() + diverse_indices))
    if len(chosen) < size:
        missing = np.setdiff1d(np.arange(len(frame)), np.asarray(chosen, dtype=int))
        rng = np.random.default_rng(42)
        chosen.extend(rng.choice(missing, size=size - len(chosen), replace=False).tolist())

    records = []
    impact_set = set(impact_indices.tolist())
    for order, index in enumerate(chosen[:size], start=1):
        records.append(
            {
                "text_id": frame.iloc[index]["text_id"],
                "sample_order": order,
                "sampling_stratum": "high_impact" if index in impact_set else "semantic_diversity",
                "status": "pending",
                "annotation_wave": 1,
                "selection_score": None,
            }
        )
    sample = pd.DataFrame(records)
    with connection() as conn:
        if force:
            conn.execute("DELETE FROM narrative_annotation_sample")
        conn.register("_sample", sample)
        conn.execute(
            """
            INSERT INTO narrative_annotation_sample
                (text_id, sample_order, sampling_stratum, status, annotation_wave, selection_score)
            SELECT text_id, sample_order, sampling_stratum, status, annotation_wave, selection_score
            FROM _sample
            ON CONFLICT (text_id) DO UPDATE SET
                sample_order=excluded.sample_order,
                sampling_stratum=excluded.sampling_stratum,
                annotation_wave=excluded.annotation_wave,
                selection_score=excluded.selection_score,
                status='pending',
                attempts=0,
                error=NULL,
                updated_at=now()
            """
        )
        conn.unregister("_sample")
    return {
        "status": "complete",
        "rows": len(sample),
        "high_impact": int((sample["sampling_stratum"] == "high_impact").sum()),
        "semantic_diversity": int((sample["sampling_stratum"] == "semantic_diversity").sum()),
    }


def create_active_learning_sample(size: int = 300, new_wave: bool = False) -> dict:
    """Add a new annotation wave from uncertain, rare and semantically diverse predictions."""
    _ensure_tables()
    embeddings, ids = _embedding_assets()
    artifact_path = get_settings().artifacts_path / "narrative_local_classifier.joblib"
    if not artifact_path.exists():
        raise RuntimeError("Entraînez et exécutez d'abord un premier classifieur local.")
    artifact = joblib.load(artifact_path)
    with connection(read_only=True) as conn:
        latest_wave = conn.execute(
            "SELECT coalesce(max(annotation_wave), 1) FROM narrative_annotation_sample"
        ).fetchone()[0]
        if latest_wave > 1 and not new_wave:
            latest = conn.execute(
                """
                SELECT COUNT(*), count_if(status IN ('pending','failed'))
                FROM narrative_annotation_sample
                WHERE annotation_wave=?
                """,
                [latest_wave],
            ).fetchone()
            return {
                "status": "cached",
                "rows": int(latest[0]),
                "annotation_wave": int(latest_wave),
                "remaining_preannotations": int(latest[1]),
                "message": "Utilisez new_wave=True pour créer une vague supplémentaire.",
            }
        existing = set(
            conn.execute("SELECT text_id FROM narrative_annotation_sample").fetch_df()["text_id"]
        )
        candidates = conn.execute(
            """
            SELECT pn.text_id,
                   max(pn.confidence) AS max_confidence,
                   string_agg(pn.narrative_id, ';' ORDER BY pn.confidence DESC) AS predicted_labels,
                   max(u.post_count) AS post_count,
                   max(u.author_count) AS author_count
            FROM post_narratives pn
            JOIN unique_texts u USING(text_id)
            WHERE pn.uncertain=TRUE
            GROUP BY pn.text_id
            """
        ).fetch_df()
        label_counts = dict(
            conn.execute(
                """
                SELECT narrative_id, COUNT(DISTINCT text_id)
                FROM narrative_training_labels
                GROUP BY narrative_id
                """
            ).fetchall()
        )
        next_order = conn.execute(
            "SELECT coalesce(max(sample_order), 0) + 1 FROM narrative_annotation_sample"
        ).fetchone()[0]
        next_wave = conn.execute(
            "SELECT coalesce(max(annotation_wave), 0) + 1 FROM narrative_annotation_sample"
        ).fetchone()[0]
    candidates = candidates[~candidates["text_id"].isin(existing)].copy()
    if candidates.empty:
        return {"status": "complete", "rows": 0, "message": "Aucun texte incertain inédit."}
    size = min(size, len(candidates))

    labels = artifact["labels"]
    max_label_count = max(label_counts.values(), default=1)

    def rarity_score(value: str) -> float:
        predicted = [label for label in str(value).split(";") if label]
        if not predicted:
            return 1.0
        return max(
            1.0 - (label_counts.get(label, 0) / max_label_count) ** 0.5
            for label in predicted
        )

    candidates["uncertainty_score"] = 1.0 - candidates["max_confidence"].clip(0, 1)
    candidates["rarity_score"] = candidates["predicted_labels"].map(rarity_score)
    candidates["impact_score"] = np.log1p(candidates["post_count"]).rank(pct=True)
    candidates["selection_score"] = (
        0.55 * candidates["uncertainty_score"]
        + 0.35 * candidates["rarity_score"]
        + 0.10 * candidates["impact_score"]
    )

    id_to_index = {text_id: index for index, text_id in enumerate(ids["text_id"])}
    candidates = candidates[candidates["text_id"].isin(id_to_index)].copy()
    prefilter_size = min(len(candidates), max(size * 5, size))
    pool = candidates.nlargest(prefilter_size, "selection_score").reset_index(drop=True)
    matrix = embeddings[[id_to_index[text_id] for text_id in pool["text_id"]]]
    cluster_count = min(size, len(pool))
    model = MiniBatchKMeans(
        n_clusters=cluster_count,
        random_state=43 + int(next_wave),
        batch_size=min(1024, len(pool)),
        n_init=5,
    )
    pool["cluster_id"] = model.fit_predict(matrix)
    selected_indices = (
        pool.sort_values(["selection_score", "post_count"], ascending=False)
        .groupby("cluster_id", as_index=False)
        .head(1)
        .index.tolist()
    )
    selected = pool.loc[selected_indices].nlargest(size, "selection_score").copy()
    if len(selected) < size:
        remaining = pool.drop(selected_indices).nlargest(size - len(selected), "selection_score")
        selected = pd.concat([selected, remaining], ignore_index=True)
    selected = selected.head(size).reset_index(drop=True)
    selected["sample_order"] = np.arange(next_order, next_order + len(selected))
    selected["sampling_stratum"] = "active_uncertain_diverse"
    selected["status"] = "pending"
    selected["annotation_wave"] = int(next_wave)

    insert = selected[
        [
            "text_id",
            "sample_order",
            "sampling_stratum",
            "status",
            "annotation_wave",
            "selection_score",
        ]
    ]
    with connection() as conn:
        conn.register("_active_sample", insert)
        conn.execute(
            """
            INSERT INTO narrative_annotation_sample
                (text_id, sample_order, sampling_stratum, status, annotation_wave, selection_score)
            SELECT text_id, sample_order, sampling_stratum, status, annotation_wave, selection_score
            FROM _active_sample
            ON CONFLICT (text_id) DO NOTHING
            """
        )
        conn.unregister("_active_sample")
    return {
        "status": "complete",
        "rows": len(insert),
        "annotation_wave": int(next_wave),
        "candidate_pool": len(candidates),
        "average_selection_score": float(insert["selection_score"].mean()),
        "strategy": "55% incertitude, 35% rareté, 10% impact, puis diversité par clustering",
        "known_labels": labels,
    }


def _export_review_file() -> Path:
    settings = get_settings()
    with connection(read_only=True) as conn:
        frame = conn.execute(
            """
            SELECT s.sample_order, s.annotation_wave, s.text_id, u.text, u.first_seen, u.post_count,
                   u.author_count, s.sampling_stratum, s.selection_score, s.status,
                   string_agg(l.narrative_id, ';' ORDER BY l.narrative_id) AS labels,
                   string_agg(l.justification, ' | ' ORDER BY l.narrative_id) AS justifications,
                   bool_or(coalesce(l.validated_by_human, FALSE)) AS validated_by_human
            FROM narrative_annotation_sample s
            JOIN unique_texts u USING(text_id)
            LEFT JOIN narrative_training_labels l USING(text_id)
            GROUP BY ALL
            ORDER BY s.sample_order
            """
        ).fetch_df()
    frame["labels"] = frame["labels"].fillna("")
    frame["justifications"] = frame["justifications"].fillna("")
    frame["validated_by_human"] = frame["validated_by_human"].fillna(False)
    output = settings.artifacts_path / "narrative_preannotations_review.csv"
    frame.to_csv(output, index=False, encoding="utf-8-sig")
    return output


def preannotate_training_sample(size: int | None = None, resume: bool = True, limit: int | None = None) -> dict:
    """Pre-annotate the representative sample with Gemini, in cached resumable batches."""
    _ensure_tables()
    settings = get_settings()
    create_training_sample(size=size)
    taxonomy = _taxonomy()
    allowed = {item["id"] for item in taxonomy}
    status_clause = "s.status IN ('pending','failed')" if resume else "s.status='pending'"
    query = f"""
        SELECT s.text_id, u.text
        FROM narrative_annotation_sample s
        JOIN unique_texts u USING(text_id)
        WHERE {status_clause}
        ORDER BY s.sample_order
    """
    if limit:
        query += f" LIMIT {int(limit)}"
    with connection(read_only=True) as conn:
        pending = conn.execute(query).fetch_df()
    if pending.empty:
        output = _export_review_file()
        return {"status": "complete", "processed": 0, "remaining": 0, "review_file": str(output)}

    taxonomy_text = "\n".join(
        f"- {item['id']}: {item['name']} — {item['description']}" for item in taxonomy
    )
    model = get_model()
    processed = failed = 0
    quota_exhausted = False
    for start in range(0, len(pending), settings.gemini_batch_size):
        batch = pending.iloc[start : start + settings.gemini_batch_size]
        inputs = [{"text_id": row.text_id, "text": row.text[:3000]} for row in batch.itertuples()]
        prompt = (
            "Préannote chaque texte français avec un ou plusieurs narratifs. "
            "N'utilise que les identifiants de la taxonomie. Choisis autre_incertain uniquement "
            "si aucun narratif précis ne convient. La justification doit faire moins de 25 mots.\n\n"
            f"TAXONOMIE:\n{taxonomy_text}\n\nTEXTES:\n"
            f"{json.dumps(inputs, ensure_ascii=False)}"
        )
        try:
            output = model.generate_structured(
                prompt,
                NarrativeBatch,
                system_instruction=(
                    "Tu produis des préannotations multi-label neutres pour entraîner un classifieur local. "
                    "Tu identifies le récit exprimé sans décider si les affirmations sont vraies."
                ),
            )
            returned = {item.text_id: item for item in output.items}
            missing = [row.text_id for row in batch.itertuples() if row.text_id not in returned]
            if missing:
                raise ValueError(f"Préannotations absentes pour {missing}")
            with connection() as conn:
                for row in batch.itertuples():
                    item = returned[row.text_id]
                    labels = [label for label in item.labels if label in allowed] or ["autre_incertain"]
                    conn.execute(
                        "DELETE FROM narrative_training_labels WHERE text_id=? AND source='gemini_preannotation'",
                        [row.text_id],
                    )
                    for label in labels:
                        conn.execute(
                            """
                            INSERT INTO narrative_training_labels
                                (text_id, narrative_id, source, confidence, validated_by_human, justification)
                            VALUES (?, ?, 'gemini_preannotation', ?, FALSE, ?)
                            ON CONFLICT (text_id, narrative_id) DO UPDATE SET
                                source=excluded.source,
                                confidence=excluded.confidence,
                                validated_by_human=excluded.validated_by_human,
                                justification=excluded.justification,
                                updated_at=now()
                            """,
                            [
                                row.text_id,
                                label,
                                0.6 if item.uncertain else 1.0,
                                item.justification_short,
                            ],
                        )
                    conn.execute(
                        """
                        UPDATE narrative_annotation_sample
                        SET status=?, attempts=attempts+1, error=NULL, updated_at=CURRENT_TIMESTAMP
                        WHERE text_id=?
                        """,
                        ["uncertain" if item.uncertain else "success", row.text_id],
                    )
                    processed += 1
        except Exception as exc:
            failed += len(batch)
            error_message = str(exc)
            quota_exhausted = (
                "RESOURCE_EXHAUSTED" in error_message
                or "prepayment credits are depleted" in error_message.lower()
            )
            with connection() as conn:
                for row in batch.itertuples():
                    conn.execute(
                        """
                        UPDATE narrative_annotation_sample
                        SET status='failed', attempts=attempts+1, error=?, updated_at=CURRENT_TIMESTAMP
                        WHERE text_id=?
                        """,
                        [error_message[:1000], row.text_id],
                    )
            if quota_exhausted:
                break
    with connection(read_only=True) as conn:
        remaining = conn.execute(
            "SELECT COUNT(*) FROM narrative_annotation_sample WHERE status IN ('pending','failed')"
        ).fetchone()[0]
    review_file = _export_review_file()
    return {
        "status": "complete" if remaining == 0 else ("quota_exhausted" if quota_exhausted else "partial"),
        "processed": processed,
        "failed": failed,
        "remaining": int(remaining),
        "estimated_gemini_requests": int(np.ceil(len(pending) / settings.gemini_batch_size)),
        "review_file": str(review_file),
        "quota_exhausted": quota_exhausted,
    }


def import_reviewed_annotations(path: Path) -> dict:
    """Import a human-reviewed CSV; labels are semicolon-separated taxonomy identifiers."""
    _ensure_tables()
    frame = pd.read_csv(path, encoding="utf-8-sig").fillna("")
    required = {"text_id", "labels"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Colonnes requises: {sorted(required)}")
    allowed = {item["id"] for item in _taxonomy()}
    imported = 0
    with connection() as conn:
        for row in frame.itertuples():
            labels = [label.strip() for label in str(row.labels).split(";") if label.strip()]
            invalid = sorted(set(labels) - allowed)
            if invalid:
                raise ValueError(f"Labels inconnus pour {row.text_id}: {invalid}")
            if not labels:
                continue
            conn.execute("DELETE FROM narrative_training_labels WHERE text_id=?", [row.text_id])
            for label in labels:
                conn.execute(
                    """
                    INSERT INTO narrative_training_labels
                        (text_id, narrative_id, source, confidence, validated_by_human, justification)
                    VALUES (?, ?, 'human_review', 1.0, TRUE, ?)
                    """,
                    [row.text_id, label, str(getattr(row, "notes", ""))[:1000]],
                )
            conn.execute(
                """
                UPDATE narrative_annotation_sample
                SET status='reviewed', updated_at=CURRENT_TIMESTAMP WHERE text_id=?
                """,
                [row.text_id],
            )
            imported += 1
    return {"status": "complete", "imported_texts": imported}


def _best_threshold(y_true: np.ndarray, probabilities: np.ndarray) -> tuple[float, float]:
    best_threshold, best_f1 = 0.5, -1.0
    for threshold in np.arange(0.10, 0.91, 0.025):
        score = f1_score(y_true, probabilities >= threshold, zero_division=0)
        if score > best_f1:
            best_threshold, best_f1 = float(round(threshold, 3)), float(score)
    return best_threshold, best_f1


def train_local_classifier(require_reviewed: bool = False) -> dict:
    _ensure_tables()
    settings = get_settings()
    embeddings, ids = _embedding_assets()
    labels = [item["id"] for item in _taxonomy()]
    review_filter = "AND l.validated_by_human=TRUE" if require_reviewed else ""
    with connection(read_only=True) as conn:
        training = conn.execute(
            f"""
            SELECT l.text_id, l.narrative_id
            FROM narrative_training_labels l
            JOIN narrative_annotation_sample s USING(text_id)
            WHERE s.status IN ('success','uncertain','reviewed') {review_filter}
            """
        ).fetch_df()
        reviewed_rows = conn.execute(
            """
            SELECT COUNT(DISTINCT text_id)
            FROM narrative_training_labels
            WHERE validated_by_human=TRUE
            """
        ).fetchone()[0]
    if training.empty:
        raise RuntimeError("Aucune préannotation disponible pour entraîner le modèle local.")
    grouped = training.groupby("text_id")["narrative_id"].agg(set)
    training_ids = ids[ids["text_id"].isin(grouped.index)].copy()
    if len(training_ids) < 50:
        raise RuntimeError("Au moins 50 textes préannotés sont requis pour entraîner le modèle local.")
    id_to_index = {text_id: index for index, text_id in enumerate(ids["text_id"])}
    indices = np.asarray([id_to_index[text_id] for text_id in training_ids["text_id"]])
    x_train = embeddings[indices]
    y_matrix = np.asarray(
        [[int(label in grouped[text_id]) for label in labels] for text_id in training_ids["text_id"]],
        dtype=np.int8,
    )

    estimators: dict[str, LogisticRegression | None] = {}
    constants: dict[str, float] = {}
    thresholds: dict[str, float] = {}
    metrics: dict[str, dict] = {}
    for column, label in enumerate(labels):
        target = y_matrix[:, column]
        positives = int(target.sum())
        negatives = int(len(target) - positives)
        if positives == 0 or negatives == 0:
            estimators[label] = None
            constants[label] = float(positives / len(target))
            thresholds[label] = 0.5
            metrics[label] = {
                "positives": positives,
                "negatives": negatives,
                "cv_f1": None,
                "threshold": 0.5,
            }
            continue
        folds = min(5, positives, negatives)
        threshold, cv_f1 = 0.5, None
        best_class_weight: str | None = "balanced"
        best_c = 1.0
        if folds >= 2:
            splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=42)
            for class_weight in (None, "balanced"):
                for c_value in (0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0):
                    candidate = LogisticRegression(
                        max_iter=2000,
                        class_weight=class_weight,
                        C=c_value,
                        random_state=42,
                        solver="liblinear",
                    )
                    probabilities = cross_val_predict(
                        candidate,
                        x_train,
                        target,
                        cv=splitter,
                        method="predict_proba",
                    )[:, 1]
                    candidate_threshold, candidate_f1 = _best_threshold(target, probabilities)
                    if cv_f1 is None or candidate_f1 > cv_f1:
                        threshold = candidate_threshold
                        cv_f1 = candidate_f1
                        best_class_weight = class_weight
                        best_c = c_value
        estimator = LogisticRegression(
            max_iter=2000,
            class_weight=best_class_weight,
            C=best_c,
            random_state=42,
            solver="liblinear",
        )
        estimator.fit(x_train, target)
        estimators[label] = estimator
        constants[label] = float(positives / len(target))
        thresholds[label] = threshold
        metrics[label] = {
            "positives": positives,
            "negatives": negatives,
            "cv_f1": cv_f1,
            "threshold": threshold,
            "class_weight": best_class_weight,
            "C": best_c,
        }

    artifact = {
        "version": 1,
        "model_type": "embedding_logistic_regression_multilabel",
        "embedding_model": settings.embedding_model,
        "labels": labels,
        "estimators": estimators,
        "constants": constants,
        "thresholds": thresholds,
        "training_text_ids": training_ids["text_id"].tolist(),
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    artifact_path = settings.artifacts_path / "narrative_local_classifier.joblib"
    joblib.dump(artifact, artifact_path)
    metrics_path = settings.artifacts_path / "narrative_local_metrics.json"
    summary = {
        "training_rows": len(training_ids),
        "human_reviewed_rows": int(reviewed_rows),
        "labels": metrics,
        "macro_tuning_cv_f1_available_labels": float(
            np.mean([item["cv_f1"] for item in metrics.values() if item["cv_f1"] is not None])
        ) if any(item["cv_f1"] is not None for item in metrics.values()) else None,
        "pseudo_labels_used": not require_reviewed,
        "evaluation_warning": (
            "Ce score sert au réglage interne sur des préannotations Gemini. "
            "Il ne remplace pas une évaluation sur un jeu humain séparé."
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    metrics_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    model_run_id = f"local-{uuid.uuid4()}"
    with connection() as conn:
        conn.execute(
            "INSERT INTO narrative_model_runs VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
            [
                model_run_id,
                artifact["model_type"],
                settings.embedding_model,
                len(training_ids),
                json.dumps(summary, ensure_ascii=False),
                str(artifact_path),
            ],
        )
    return {
        "status": "complete",
        "training_rows": len(training_ids),
        "model_path": str(artifact_path),
        "metrics_path": str(metrics_path),
        "macro_tuning_cv_f1": summary["macro_tuning_cv_f1_available_labels"],
    }


def _predict_probabilities(artifact: dict, matrix: np.ndarray) -> np.ndarray:
    columns = []
    for label in artifact["labels"]:
        estimator = artifact["estimators"][label]
        if estimator is None:
            columns.append(np.full(len(matrix), artifact["constants"][label], dtype=float))
        else:
            columns.append(estimator.predict_proba(matrix)[:, 1])
    return np.column_stack(columns)


def classify_with_local_model(
    resume: bool = True,
    limit: int | None = None,
    force: bool = False,
) -> dict:
    from app.narratives import _ensure_tables as ensure_output_tables

    _ensure_tables()
    ensure_output_tables()
    settings = get_settings()
    artifact_path = settings.artifacts_path / "narrative_local_classifier.joblib"
    if not artifact_path.exists():
        raise RuntimeError("Entraînez d'abord le classifieur local.")
    artifact = joblib.load(artifact_path)
    embeddings, ids = _embedding_assets()
    id_to_index = {text_id: index for index, text_id in enumerate(ids["text_id"])}
    status_clause = "status IN ('pending','failed')" if resume else "status='pending'"
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO text_classification_status (text_id, status)
            SELECT text_id, 'pending' FROM unique_texts
            ON CONFLICT (text_id) DO NOTHING
            """
        )
        if force:
            conn.execute("DELETE FROM post_narratives")
            conn.execute(
                """
                UPDATE text_classification_status
                SET status='pending', error=NULL, updated_at=CURRENT_TIMESTAMP
                """
            )
        query = f"""
            SELECT u.text_id
            FROM unique_texts u
            JOIN text_classification_status s USING(text_id)
            WHERE {status_clause}
            ORDER BY u.first_seen
        """
        if limit:
            query += f" LIMIT {int(limit)}"
        pending = conn.execute(query).fetch_df()
    if pending.empty:
        return {"status": "complete", "processed": 0, "remaining": 0}

    indices = np.asarray([id_to_index[text_id] for text_id in pending["text_id"]])
    probabilities = _predict_probabilities(artifact, embeddings[indices])
    labels = artifact["labels"]
    thresholds = artifact["thresholds"]
    processed = uncertain_count = 0
    with connection() as conn:
        for row_index, text_id in enumerate(pending["text_id"]):
            scores = {label: float(probabilities[row_index, column]) for column, label in enumerate(labels)}
            selected = [
                label for label in labels
                if label != "autre_incertain" and scores[label] >= thresholds[label]
            ]
            selected.sort(key=lambda label: scores[label], reverse=True)
            selected = selected[: settings.narrative_local_max_labels]
            decision_score = max((scores[label] for label in selected), default=max(scores.values()))
            uncertain = not selected or decision_score < settings.narrative_local_uncertainty_threshold
            if not selected:
                selected = ["autre_incertain"]
            conn.execute("DELETE FROM post_narratives WHERE text_id=?", [text_id])
            for label in selected:
                conn.execute(
                    """
                    INSERT INTO post_narratives VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        text_id,
                        label,
                        scores[label],
                        uncertain,
                        "Prédiction locale à partir des embeddings E5 et des préannotations.",
                        "local_embedding_logreg",
                        f"{settings.embedding_model}+logreg-v1",
                        datetime.now(timezone.utc),
                    ],
                )
            conn.execute(
                """
                UPDATE text_classification_status
                SET status=?, attempts=attempts+1, error=NULL, updated_at=CURRENT_TIMESTAMP
                WHERE text_id=?
                """,
                ["uncertain" if uncertain else "success", text_id],
            )
            processed += 1
            uncertain_count += int(uncertain)
    with connection(read_only=True) as conn:
        remaining = conn.execute(
            "SELECT COUNT(*) FROM text_classification_status WHERE status IN ('pending','failed')"
        ).fetchone()[0]
    return {
        "status": "complete" if remaining == 0 else "partial",
        "processed": processed,
        "uncertain": uncertain_count,
        "uncertain_share": uncertain_count / processed if processed else 0.0,
        "remaining": int(remaining),
        "method": "local_embedding_logreg",
    }


def run_active_learning_wave(
    size: int = 300,
    resume: bool = True,
    new_wave: bool = False,
) -> dict:
    with connection(read_only=True) as conn:
        before_uncertain = conn.execute(
            "SELECT COUNT(*) FROM text_classification_status WHERE status='uncertain'"
        ).fetchone()[0]
    selection = create_active_learning_sample(size=size, new_wave=new_wave)
    preannotations = preannotate_training_sample(resume=resume)
    if preannotations["remaining"]:
        return {
            "status": "partial",
            "selection": selection,
            "preannotations": preannotations,
            "message": "Relancez avec --resume avant le réentraînement local.",
        }
    training = train_local_classifier()
    classification = classify_with_local_model(resume=True, force=True)
    return {
        "status": classification["status"],
        "uncertain_before": int(before_uncertain),
        "uncertain_after": int(classification["uncertain"]),
        "uncertain_delta": int(classification["uncertain"] - before_uncertain),
        "selection": selection,
        "preannotations": preannotations,
        "training": training,
        "classification": classification,
    }


def run_hybrid_pipeline(size: int | None = None, resume: bool = True) -> dict:
    settings = get_settings()
    size = size or settings.narrative_training_sample_size
    sample = create_training_sample(size=size)
    preannotations = preannotate_training_sample(size=size, resume=resume)
    if preannotations["remaining"]:
        return {
            "status": "partial",
            "sample": sample,
            "preannotations": preannotations,
            "message": "Relancez avec --resume avant l'entraînement local.",
        }
    training = train_local_classifier()
    classification = classify_with_local_model(resume=resume)
    return {
        "status": classification["status"],
        "sample": sample,
        "preannotations": preannotations,
        "training": training,
        "classification": classification,
    }
