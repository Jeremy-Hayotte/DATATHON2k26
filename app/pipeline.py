from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from app.config import get_settings
from app.db import connection, init_operational_tables


EXPECTED_COLUMNS = [
    "Date", "Url", "Domain", "Sentiment", "Language", "Country", "City Code",
    "Author", "City", "Expanded URLs", "Likes", "Comments", "Shares",
    "Full Text", "Gender", "Impressions", "Mentioned Authors", "X Author ID",
    "X Followers", "X Following", "X Reply to", "X Repost of", "X Posts",
    "X Verified", "Reach", "Engagement Type", "Hashtags", "postID",
    "postDate", "message_normalizer",
]


def _native_id(value: object) -> str | None:
    if pd.isna(value):
        return None
    match = re.search(r"/status(?:es)?/(\d+)", str(value))
    return match.group(1) if match else None


def _text_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="ignore")).hexdigest()[:20]


def _strip_retweet_prefix(value: str) -> str:
    return re.sub(r"^\s*RT\s+@\w+\s*", "", value, flags=re.IGNORECASE).strip()


def _normalise_list(value: object) -> str | None:
    if pd.isna(value):
        return None
    values = [item.strip().lower() for item in str(value).split(",") if item.strip()]
    return json.dumps(sorted(set(values)), ensure_ascii=False)


def _phase(date: pd.Timestamp) -> str:
    day = date.normalize()
    if day <= pd.Timestamp("2026-03-25"):
        return "baseline"
    if day <= pd.Timestamp("2026-04-01"):
        return "main_wave"
    if day <= pd.Timestamp("2026-04-07"):
        return "cooldown"
    if day <= pd.Timestamp("2026-04-11"):
        return "second_wave"
    return "long_tail"


def prepare_dataset(raw_path: Path | None = None) -> dict:
    settings = get_settings()
    raw_path = raw_path or settings.raw_data_path
    if not raw_path.exists():
        raise FileNotFoundError(f"Dataset introuvable: {raw_path}")

    raw = pd.read_excel(raw_path)
    missing_columns = [column for column in EXPECTED_COLUMNS if column not in raw.columns]
    extra_columns = [column for column in raw.columns if column not in EXPECTED_COLUMNS]
    if missing_columns:
        raise ValueError(f"Colonnes manquantes: {missing_columns}")

    posts = raw.copy()
    posts["created_at"] = pd.to_datetime(
        posts["Date"].astype(str).str.replace(r"\.0$", "", regex=True),
        errors="coerce",
    )
    posts["post_type"] = posts["Engagement Type"].fillna("ORIGINAL").str.upper()
    posts["native_post_id"] = posts["Url"].map(_native_id)
    posts["source_native_id"] = posts["X Repost of"].map(_native_id)
    posts["reply_to_native_id"] = posts["X Reply to"].map(_native_id)
    posts["author_id"] = posts["X Author ID"].astype(str)
    posts["author_name"] = posts["Author"].astype(str)
    posts["text"] = posts["Full Text"].fillna("").astype(str)
    posts["analysis_text"] = posts["text"].map(_strip_retweet_prefix)
    posts["normalized_text"] = posts["message_normalizer"].fillna("").astype(str).map(_strip_retweet_prefix)
    posts["text_id"] = posts["normalized_text"].map(_text_hash)
    posts["created_hour"] = posts["created_at"].dt.floor("h")
    posts["created_day"] = posts["created_at"].dt.floor("d")
    posts["created_week"] = posts["created_at"].dt.to_period("W").dt.start_time
    posts["phase"] = posts["created_at"].map(_phase)
    posts["hashtags_json"] = posts["Hashtags"].map(_normalise_list)
    posts["mentions_json"] = posts["Mentioned Authors"].map(_normalise_list)
    posts["expanded_urls_json"] = posts["Expanded URLs"].map(_normalise_list)
    posts["observed_engagement"] = posts["Likes"] + posts["Comments"] + posts["Shares"]

    selected = pd.DataFrame({
        "post_id": posts["postID"].astype(str),
        "native_post_id": posts["native_post_id"],
        "url": posts["Url"],
        "created_at": posts["created_at"],
        "created_hour": posts["created_hour"],
        "created_day": posts["created_day"],
        "created_week": posts["created_week"],
        "phase": posts["phase"],
        "post_type": posts["post_type"],
        "author_id": posts["author_id"],
        "author_name": posts["author_name"],
        "text_id": posts["text_id"],
        "text": posts["text"],
        "analysis_text": posts["analysis_text"],
        "normalized_text": posts["normalized_text"],
        "sentiment": posts["Sentiment"],
        "source_url": posts["X Repost of"],
        "source_native_id": posts["source_native_id"],
        "reply_to_url": posts["X Reply to"],
        "reply_to_native_id": posts["reply_to_native_id"],
        "likes": posts["Likes"].astype(int),
        "comments": posts["Comments"].astype(int),
        "shares": posts["Shares"].astype(int),
        "observed_engagement": posts["observed_engagement"].astype(int),
        "impressions": posts["Impressions"].astype(int),
        "reach": posts["Reach"].astype(int),
        "followers": posts["X Followers"].astype(int),
        "following": posts["X Following"].astype(int),
        "author_total_posts": posts["X Posts"].astype(int),
        "verified": posts["X Verified"].astype(bool),
        "hashtags_json": posts["hashtags_json"],
        "mentions_json": posts["mentions_json"],
        "expanded_urls_json": posts["expanded_urls_json"],
    })

    authors = (
        selected.sort_values("created_at")
        .groupby("author_id", as_index=False)
        .agg(
            author_name=("author_name", "last"),
            followers=("followers", "max"),
            following=("following", "max"),
            author_total_posts=("author_total_posts", "max"),
            verified=("verified", "max"),
            corpus_posts=("post_id", "count"),
            first_seen=("created_at", "min"),
            last_seen=("created_at", "max"),
        )
    )

    unique_texts = (
        selected.sort_values("created_at")
        .groupby("text_id", as_index=False)
        .agg(
            text=("analysis_text", "first"),
            normalized_text=("normalized_text", "first"),
            first_seen=("created_at", "min"),
            post_count=("post_id", "count"),
            author_count=("author_id", "nunique"),
        )
    )

    relations = selected.loc[
        selected["source_native_id"].notna() | selected["reply_to_native_id"].notna(),
        ["post_id", "native_post_id", "author_id", "created_at", "post_type",
         "source_native_id", "reply_to_native_id", "source_url", "reply_to_url"],
    ].copy()

    reposts = selected[selected["source_native_id"].notna()].copy()
    source_metrics = (
        reposts.groupby(["source_native_id", "source_url"], as_index=False)
        .agg(
            retweet_count=("post_id", "count"),
            distinct_authors=("author_id", "nunique"),
            first_repost_at=("created_at", "min"),
            last_repost_at=("created_at", "max"),
            potential_reach=("followers", "sum"),
        )
    )
    source_rows = selected[
        ["native_post_id", "url", "author_id", "author_name", "created_at", "text",
         "likes", "comments", "shares", "observed_engagement", "followers"]
    ].rename(columns={
        "native_post_id": "source_native_id",
        "url": "source_url",
        "author_id": "source_author_id",
        "author_name": "source_author_name",
        "created_at": "source_created_at",
        "text": "source_text",
        "followers": "source_followers",
    })
    source_posts = source_metrics.merge(
        source_rows,
        how="left",
        on=["source_native_id", "source_url"],
    )
    source_posts["cascade_duration_hours"] = (
        source_posts["last_repost_at"] - source_posts["first_repost_at"]
    ).dt.total_seconds() / 3600

    hourly = (
        selected.groupby(["created_hour", "post_type"], as_index=False)
        .agg(posts=("post_id", "count"), unique_texts=("text_id", "nunique"), authors=("author_id", "nunique"))
    )
    daily = (
        selected.groupby(["created_day", "post_type"], as_index=False)
        .agg(posts=("post_id", "count"), unique_texts=("text_id", "nunique"), authors=("author_id", "nunique"))
    )

    quality = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "raw_path": str(raw_path),
        "row_count": int(len(selected)),
        "column_count": int(len(raw.columns)),
        "missing_columns": missing_columns,
        "extra_columns": extra_columns,
        "invalid_dates": int(selected["created_at"].isna().sum()),
        "duplicate_urls": int(selected["url"].duplicated().sum()),
        "unique_texts": int(selected["text_id"].nunique()),
        "unique_authors": int(selected["author_id"].nunique()),
        "retweet_share": float((selected["post_type"] == "RETWEET").mean()),
        "retweets_without_source": int(
            ((selected["post_type"] == "RETWEET") & selected["source_native_id"].isna()).sum()
        ),
        "replies_without_parent": int(
            ((selected["post_type"] == "REPLY") & selected["reply_to_native_id"].isna()).sum()
        ),
        "text_loss": int((selected["text"].str.len() == 0).sum()),
        "status": "PASS",
    }
    if quality["invalid_dates"] or quality["duplicate_urls"] or quality["retweets_without_source"]:
        quality["status"] = "PASS_WITH_WARNINGS"

    outputs = {
        "posts": selected,
        "authors": authors,
        "unique_texts": unique_texts,
        "post_relations": relations,
        "source_posts": source_posts,
        "hourly_metrics": hourly,
        "daily_metrics": daily,
    }
    for name, frame in outputs.items():
        path = settings.processed_path / f"{name}.parquet"
        frame.to_parquet(path, index=False)

    with connection() as conn:
        for name, frame in outputs.items():
            conn.register(f"_{name}", frame)
            conn.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _{name}")
            conn.unregister(f"_{name}")
        taxonomy_path = Path("config/narratives.json")
        taxonomy = pd.DataFrame(json.loads(taxonomy_path.read_text(encoding="utf-8")))
        conn.register("_narratives", taxonomy)
        conn.execute(
            """
            CREATE OR REPLACE TABLE narratives AS
            SELECT id AS narrative_id, name, description, TRUE AS validated_by_human
            FROM _narratives
            """
        )
        conn.unregister("_narratives")

    init_operational_tables()
    report_path = settings.artifacts_path / "quality_report.json"
    report_path.write_text(json.dumps(quality, ensure_ascii=False, indent=2), encoding="utf-8")
    return quality


def compute_embeddings(force: bool = False) -> dict:
    settings = get_settings()
    output = settings.artifacts_path / "text_embeddings.npy"
    metadata = settings.artifacts_path / "text_embeddings_meta.json"
    if output.exists() and metadata.exists() and not force:
        return json.loads(metadata.read_text(encoding="utf-8"))
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError("Installez sentence-transformers pour calculer les embeddings.") from exc

    with connection(read_only=True) as conn:
        texts = conn.execute(
            "SELECT text_id, text FROM unique_texts ORDER BY text_id"
        ).fetch_df()
    model = SentenceTransformer(settings.embedding_model)
    embeddings = model.encode(
        [f"passage: {text}" for text in texts["text"].fillna("")],
        batch_size=64,
        normalize_embeddings=True,
        show_progress_bar=True,
    )
    np.save(output, embeddings)
    texts[["text_id"]].to_parquet(settings.artifacts_path / "text_embedding_ids.parquet", index=False)
    result = {
        "model": settings.embedding_model,
        "count": len(texts),
        "dimensions": int(embeddings.shape[1]),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    metadata.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def cluster_narratives(force: bool = False) -> dict:
    settings = get_settings()
    output = settings.artifacts_path / "narrative_clusters.parquet"
    if output.exists() and not force:
        frame = pd.read_parquet(output)
        return {
            "status": "cached",
            "texts": len(frame),
            "clusters": int(frame.loc[frame["cluster_id"] >= 0, "cluster_id"].nunique()),
        }
    embedding_path = settings.artifacts_path / "text_embeddings.npy"
    ids_path = settings.artifacts_path / "text_embedding_ids.parquet"
    if not embedding_path.exists() or not ids_path.exists():
        compute_embeddings()
    import hdbscan
    import umap

    embeddings = np.load(embedding_path)
    ids = pd.read_parquet(ids_path)
    reducer = umap.UMAP(
        n_neighbors=20,
        n_components=10,
        min_dist=0.05,
        metric="cosine",
        random_state=42,
    )
    reduced = reducer.fit_transform(embeddings)
    labels = hdbscan.HDBSCAN(
        min_cluster_size=20,
        min_samples=5,
        metric="euclidean",
        prediction_data=True,
    ).fit_predict(reduced)
    result_frame = ids.copy()
    result_frame["cluster_id"] = labels.astype(int)
    result_frame["is_noise"] = result_frame["cluster_id"] < 0
    result_frame.to_parquet(output, index=False)
    with connection() as conn:
        conn.register("_clusters", result_frame)
        conn.execute("CREATE OR REPLACE TABLE narrative_clusters AS SELECT * FROM _clusters")
        conn.unregister("_clusters")
    return {
        "status": "complete",
        "texts": len(result_frame),
        "clusters": int(result_frame.loc[result_frame["cluster_id"] >= 0, "cluster_id"].nunique()),
        "noise_share": float(result_frame["is_noise"].mean()),
    }


def export_annotation_sample(size: int = 150) -> dict:
    settings = get_settings()
    with connection(read_only=True) as conn:
        texts = conn.execute(
            """
            SELECT text_id, text, first_seen, post_count, author_count
            FROM unique_texts
            ORDER BY post_count DESC
            """
        ).fetch_df()
    high = texts.head(min(size // 3, len(texts)))
    remaining = texts.drop(high.index)
    sample = pd.concat(
        [
            high,
            remaining.sample(
                n=min(size - len(high), len(remaining)),
                random_state=42,
                weights=remaining["post_count"].clip(lower=1),
            ),
        ],
        ignore_index=True,
    )
    sample["labels"] = ""
    sample["annotator"] = ""
    sample["notes"] = ""
    output = settings.artifacts_path / "narrative_annotation_sample.csv"
    sample.to_csv(output, index=False, encoding="utf-8-sig")
    return {"status": "complete", "rows": len(sample), "path": str(output)}


def classify_narratives(resume: bool = False, limit: int | None = None) -> dict:
    from app.narratives import classify_pending_texts

    return classify_pending_texts(resume=resume, limit=limit)


def preannotate_narratives(
    size: int = 300,
    resume: bool = True,
    limit: int | None = None,
) -> dict:
    from app.local_narratives import preannotate_training_sample

    return preannotate_training_sample(size=size, resume=resume, limit=limit)


def train_local_narratives(require_reviewed: bool = False) -> dict:
    from app.local_narratives import train_local_classifier

    return train_local_classifier(require_reviewed=require_reviewed)


def classify_local_narratives(
    resume: bool = True,
    limit: int | None = None,
    force: bool = False,
) -> dict:
    from app.local_narratives import classify_with_local_model

    return classify_with_local_model(resume=resume, limit=limit, force=force)


def classify_hybrid_narratives(size: int = 300, resume: bool = True) -> dict:
    from app.local_narratives import run_hybrid_pipeline

    return run_hybrid_pipeline(size=size, resume=resume)


def active_learn_narratives(
    size: int = 300,
    resume: bool = True,
    new_wave: bool = False,
) -> dict:
    from app.local_narratives import run_active_learning_wave

    return run_active_learning_wave(size=size, resume=resume, new_wave=new_wave)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pipeline du MVP Datathon")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare")
    embed = sub.add_parser("embeddings")
    embed.add_argument("--force", action="store_true")
    cluster = sub.add_parser("cluster-narratives")
    cluster.add_argument("--force", action="store_true")
    classify = sub.add_parser("classify-narratives")
    classify.add_argument("--resume", action="store_true")
    classify.add_argument("--limit", type=int)
    preannotate = sub.add_parser("preannotate-narratives")
    preannotate.add_argument("--size", type=int, default=300)
    preannotate.add_argument("--resume", action="store_true")
    preannotate.add_argument("--limit", type=int)
    train_local = sub.add_parser("train-local-narratives")
    train_local.add_argument("--require-reviewed", action="store_true")
    classify_local = sub.add_parser("classify-local-narratives")
    classify_local.add_argument("--resume", action="store_true")
    classify_local.add_argument("--limit", type=int)
    classify_local.add_argument("--force", action="store_true")
    hybrid = sub.add_parser("classify-hybrid-narratives")
    hybrid.add_argument("--size", type=int, default=300)
    hybrid.add_argument("--resume", action="store_true")
    active = sub.add_parser("active-learn-narratives")
    active.add_argument("--size", type=int, default=300)
    active.add_argument("--resume", action="store_true")
    active.add_argument("--new-wave", action="store_true")
    import_reviewed = sub.add_parser("import-reviewed-narratives")
    import_reviewed.add_argument("--path", type=Path, required=True)
    annotation = sub.add_parser("export-annotation-sample")
    annotation.add_argument("--size", type=int, default=150)
    args = parser.parse_args(argv)

    if args.command == "prepare":
        result = prepare_dataset()
    elif args.command == "embeddings":
        result = compute_embeddings(force=args.force)
    elif args.command == "cluster-narratives":
        result = cluster_narratives(force=args.force)
    elif args.command == "classify-narratives":
        result = classify_narratives(resume=args.resume, limit=args.limit)
    elif args.command == "preannotate-narratives":
        result = preannotate_narratives(size=args.size, resume=args.resume, limit=args.limit)
    elif args.command == "train-local-narratives":
        result = train_local_narratives(require_reviewed=args.require_reviewed)
    elif args.command == "classify-local-narratives":
        result = classify_local_narratives(
            resume=args.resume,
            limit=args.limit,
            force=args.force,
        )
    elif args.command == "classify-hybrid-narratives":
        result = classify_hybrid_narratives(size=args.size, resume=args.resume)
    elif args.command == "active-learn-narratives":
        result = active_learn_narratives(
            size=args.size,
            resume=args.resume,
            new_wave=args.new_wave,
        )
    elif args.command == "import-reviewed-narratives":
        from app.local_narratives import import_reviewed_annotations

        result = import_reviewed_annotations(args.path)
    else:
        result = export_annotation_sample(size=args.size)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
