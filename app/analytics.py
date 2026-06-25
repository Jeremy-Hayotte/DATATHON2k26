from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any

import networkx as nx
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.db import connection, table_exists
from app.schemas import Scope, ToolRequest, ToolResponse


LIMITATIONS = [
    "Les résultats décrivent le corpus observé, dont la méthode de collecte n'est pas documentée.",
    "Un retweet ne constitue pas nécessairement une approbation.",
]


def _jsonable(value: Any) -> Any:
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return None if math.isnan(float(value)) else float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if pd.isna(value) if not isinstance(value, (list, dict, tuple)) else False:
        return None
    return value


def _records(frame: pd.DataFrame) -> list[dict]:
    return [_jsonable(record) for record in frame.to_dict(orient="records")]


def _where(request: ToolRequest, alias: str = "") -> tuple[str, list[Any]]:
    prefix = f"{alias}." if alias else ""
    clauses, params = [], []
    if request.start:
        clauses.append(f"{prefix}created_at >= ?")
        params.append(request.start)
    if request.end:
        clauses.append(f"{prefix}created_at < ?")
        params.append(request.end)
    if request.post_types:
        placeholders = ",".join(["?"] * len(request.post_types))
        clauses.append(f"{prefix}post_type IN ({placeholders})")
        params.extend([item.upper() for item in request.post_types])
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def _scope(request: ToolRequest) -> Scope:
    return Scope(start=request.start, end=request.end, unit=request.unit)


def _response(
    request: ToolRequest,
    result: dict,
    *,
    evidence: list[dict] | None = None,
    method: str,
    limitations: list[str] | None = None,
) -> ToolResponse:
    return ToolResponse(
        scope=_scope(request),
        result=_jsonable(result),
        evidence=_jsonable(evidence or []),
        method={"name": method, "version": "1.0"},
        limitations=LIMITATIONS + (limitations or []),
    )


def get_corpus_overview(request: ToolRequest) -> ToolResponse:
    where, params = _where(request)
    with connection(read_only=True) as conn:
        summary = conn.execute(
            f"""
            SELECT MIN(created_at) AS start_at, MAX(created_at) AS end_at,
                   COUNT(*) AS posts, COUNT(DISTINCT text_id) AS unique_texts,
                   COUNT(DISTINCT author_id) AS authors,
                   AVG(CASE WHEN post_type='RETWEET' THEN 1 ELSE 0 END) AS retweet_share,
                   AVG(CASE WHEN sentiment='negative' THEN 1 ELSE 0 END) AS negative_share
            FROM posts {where}
            """,
            params,
        ).fetch_df().iloc[0].to_dict()
        types = conn.execute(
            f"SELECT post_type, COUNT(*) AS count FROM posts {where} GROUP BY post_type ORDER BY count DESC",
            params,
        ).fetch_df()
    return _response(
        request,
        {"summary": summary, "post_types": _records(types)},
        method="duckdb_descriptive_aggregation",
        limitations=[
            "Reach et impressions comportent de nombreux zéros et ne sont pas utilisés comme exposition réelle."
        ],
    )


def get_volume_timeseries(request: ToolRequest) -> ToolResponse:
    where, params = _where(request)
    trunc = {"15min": "minute", "hour": "hour", "day": "day"}[request.frequency]
    if request.frequency == "15min":
        bucket = "time_bucket(INTERVAL '15 minutes', created_at)"
    else:
        bucket = f"date_trunc('{trunc}', created_at)"
    metric = {
        "posts": "COUNT(*)",
        "unique_texts": "COUNT(DISTINCT text_id)",
        "authors": "COUNT(DISTINCT author_id)",
    }[request.unit]
    with connection(read_only=True) as conn:
        frame = conn.execute(
            f"""
            SELECT {bucket} AS timestamp, {metric} AS value
            FROM posts {where}
            GROUP BY timestamp ORDER BY timestamp
            """,
            params,
        ).fetch_df()
    return _response(
        request,
        {"series": _records(frame), "total": int(frame["value"].sum()) if len(frame) else 0},
        method=f"duckdb_{request.frequency}_{request.unit}_timeseries",
    )


def detect_peaks(request: ToolRequest) -> ToolResponse:
    series_response = get_volume_timeseries(request)
    frame = pd.DataFrame(series_response.result["series"])
    if frame.empty:
        return _response(request, {"peaks": []}, method="rolling_median_mad")
    values = frame["value"].astype(float)
    window = min(max(5, 24 if request.frequency == "hour" else 7), len(values))
    baseline = values.rolling(window, min_periods=max(2, window // 3), center=False).median().shift(1)
    residual = (values - baseline).abs()
    mad = residual.rolling(window, min_periods=max(2, window // 3)).median().shift(1)
    fallback = max(float(values.median()), 1.0)
    baseline = baseline.fillna(fallback)
    mad = mad.replace(0, np.nan).fillna(max(float(residual.median()), 1.0))
    score = 0.6745 * (values - baseline) / mad
    growth = values.pct_change().replace([np.inf, -np.inf], np.nan).fillna(0)
    enriched = frame.assign(baseline=baseline.round(2), anomaly_score=score.round(2), growth=growth.round(3))
    peaks = enriched[
        (enriched["anomaly_score"] >= request.sensitivity) & (enriched["value"] > enriched["baseline"])
    ].sort_values(["anomaly_score", "value"], ascending=False).head(request.limit)
    return _response(
        request,
        {"peaks": _records(peaks), "sensitivity": request.sensitivity},
        method="rolling_median_mad",
        limitations=["Les seuils signalent des anomalies statistiques, pas automatiquement des événements causaux."],
    )


def get_crisis_phases(request: ToolRequest) -> ToolResponse:
    where, params = _where(request)
    with connection(read_only=True) as conn:
        phases = conn.execute(
            f"""
            SELECT phase, MIN(created_at) AS start_at, MAX(created_at) AS end_at,
                   COUNT(*) AS posts, COUNT(DISTINCT text_id) AS unique_texts,
                   COUNT(DISTINCT author_id) AS authors,
                   AVG(CASE WHEN post_type='RETWEET' THEN 1 ELSE 0 END) AS retweet_share,
                   AVG(CASE WHEN sentiment='negative' THEN 1 ELSE 0 END) AS negative_share
            FROM posts {where}
            GROUP BY phase ORDER BY start_at
            """,
            params,
        ).fetch_df()
    return _response(request, {"phases": _records(phases)}, method="domain_phase_segmentation")


def compare_time_windows(request: ToolRequest) -> ToolResponse:
    if not all([request.window_a_start, request.window_a_end, request.window_b_start, request.window_b_end]):
        raise ValueError("Les deux fenêtres temporelles doivent être renseignées.")

    def metrics(start: datetime, end: datetime) -> dict:
        with connection(read_only=True) as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) posts, COUNT(DISTINCT text_id) unique_texts,
                       COUNT(DISTINCT author_id) authors,
                       AVG(CASE WHEN post_type='RETWEET' THEN 1 ELSE 0 END) retweet_share,
                       AVG(CASE WHEN sentiment='negative' THEN 1 ELSE 0 END) negative_share,
                       SUM(reach) potential_reach
                FROM posts WHERE created_at >= ? AND created_at < ?
                """,
                [start, end],
            ).fetch_df().iloc[0].to_dict()
        return _jsonable(row)

    a = metrics(request.window_a_start, request.window_a_end)
    b = metrics(request.window_b_start, request.window_b_end)
    delta = {}
    for key in a:
        av, bv = a[key], b[key]
        delta[key] = None if av in (None, 0) else (bv - av) / av
    return _response(request, {"window_a": a, "window_b": b, "relative_change": delta}, method="window_comparison")


def get_top_source_posts(request: ToolRequest) -> ToolResponse:
    clauses, params = [], []
    if request.start:
        clauses.append("first_repost_at >= ?")
        params.append(request.start)
    if request.end:
        clauses.append("first_repost_at < ?")
        params.append(request.end)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with connection(read_only=True) as conn:
        frame = conn.execute(
            f"""
            SELECT source_native_id, source_url, source_author_name, source_created_at,
                   LEFT(COALESCE(source_text, ''), 1500) AS excerpt,
                   retweet_count, distinct_authors, cascade_duration_hours,
                   potential_reach, observed_engagement
            FROM source_posts {where}
            ORDER BY retweet_count DESC, observed_engagement DESC
            LIMIT ?
            """,
            params + [request.limit],
        ).fetch_df()
    return _response(request, {"sources": _records(frame)}, evidence=_records(frame), method="retweet_source_ranking")


def find_probable_sources(request: ToolRequest) -> ToolResponse:
    clauses, params = ["source_created_at IS NOT NULL"], []
    if request.start:
        clauses.append("source_created_at >= ?")
        params.append(request.start)
    if request.end:
        clauses.append("source_created_at < ?")
        params.append(request.end)
    with connection(read_only=True) as conn:
        frame = conn.execute(
            f"""
            SELECT *, date_diff('minute', source_created_at, first_repost_at) AS first_repost_delay_min
            FROM source_posts WHERE {' AND '.join(clauses)}
            """,
            params,
        ).fetch_df()
    if frame.empty:
        return _response(request, {"probable_sources": []}, method="source_role_scoring")
    first = frame["source_created_at"].min()
    hours = (frame["source_created_at"] - first).dt.total_seconds().div(3600).clip(lower=0)
    frame["velocity"] = frame["retweet_count"] / frame["cascade_duration_hours"].clip(lower=1)
    for col in ["velocity", "retweet_count", "distinct_authors"]:
        frame[f"{col}_rank"] = frame[col].rank(pct=True)
    frame["precocity_rank"] = 1 - hours.rank(pct=True)
    frame["volume_after_rank"] = frame["potential_reach"].rank(pct=True)
    frame["source_score"] = (
        0.25 * frame["velocity_rank"]
        + 0.25 * frame["retweet_count_rank"]
        + 0.20 * frame["precocity_rank"]
        + 0.15 * frame["distinct_authors_rank"]
        + 0.15 * frame["volume_after_rank"]
    )
    top = frame.nlargest(request.limit, "source_score").copy()
    top["role"] = "amplificateur_de_masse"
    top.loc[top["source_created_at"] == frame["source_created_at"].min(), "role"] = "source_initiale_probable"
    top.loc[top["velocity"] == frame["velocity"].max(), "role"] = "premier_accelerateur"
    top.loc[top["source_author_name"].str.lower().eq("lecnc"), "role"] = "pivot_institutionnel"
    cols = [
        "source_native_id", "source_url", "source_author_name", "source_created_at",
        "source_text", "retweet_count", "distinct_authors", "velocity", "source_score", "role",
    ]
    return _response(
        request,
        {"probable_sources": _records(top[cols])},
        evidence=_records(top[cols]),
        method="rank_based_source_role_scoring",
        limitations=["Le score identifie des sources probables et non un unique « patient zéro »."],
    )


def analyze_cascade(request: ToolRequest) -> ToolResponse:
    source = request.source_url or request.post_id
    if not source:
        raise ValueError("source_url ou post_id est requis.")
    with connection(read_only=True) as conn:
        if str(source).startswith("http"):
            frame = conn.execute(
                "SELECT * FROM posts WHERE source_url = ? ORDER BY created_at",
                [source],
            ).fetch_df()
            source_row = conn.execute("SELECT * FROM posts WHERE url = ? LIMIT 1", [source]).fetch_df()
        else:
            frame = conn.execute(
                "SELECT * FROM posts WHERE source_native_id = ? ORDER BY created_at",
                [str(source)],
            ).fetch_df()
            source_row = conn.execute(
                "SELECT * FROM posts WHERE native_post_id = ? LIMIT 1",
                [str(source)],
            ).fetch_df()
    if frame.empty:
        return _response(request, {"cascade": None}, method="observed_retweet_cascade")
    first, last = frame["created_at"].min(), frame["created_at"].max()
    elapsed = (frame["created_at"] - first).dt.total_seconds()
    quantiles = {
        str(int(q * 100)): frame.iloc[min(int(math.ceil(q * len(frame))) - 1, len(frame) - 1)]["created_at"]
        for q in (0.1, 0.5, 0.9)
    }
    top_relays = (
        frame.groupby(["author_id", "author_name"], as_index=False)
        .agg(posts=("post_id", "count"), followers=("followers", "max"), first_relay=("created_at", "min"))
        .sort_values(["followers", "first_relay"], ascending=[False, True])
        .head(request.limit)
    )
    result = {
        "source": _records(source_row)[0] if len(source_row) else {"url": source},
        "size": len(frame),
        "distinct_authors": int(frame["author_id"].nunique()),
        "first_repost_at": first,
        "last_repost_at": last,
        "duration_hours": elapsed.max() / 3600,
        "first_hour_reposts": int((elapsed <= 3600).sum()),
        "milestones": quantiles,
        "potential_reach": int(frame["followers"].sum()),
        "top_relays": _records(top_relays),
    }
    return _response(
        request,
        {"cascade": result},
        evidence=_records(top_relays),
        method="observed_retweet_cascade",
        limitations=["Les données ne permettent pas de reconstruire tous les niveaux natifs de la cascade X."],
    )


def detect_viral_event(request: ToolRequest) -> ToolResponse:
    peaks = detect_peaks(request).result["peaks"]
    sources = find_probable_sources(request).result["probable_sources"]
    top = peaks[0] if peaks else None
    with connection(read_only=True) as conn:
        where, params = _where(request)
        row = conn.execute(
            f"""
            SELECT AVG(CASE WHEN post_type='RETWEET' THEN 1 ELSE 0 END) AS repost_share,
                   COUNT(DISTINCT author_id) AS authors, SUM(reach) AS potential_reach
            FROM posts {where}
            """,
            params,
        ).fetch_df().iloc[0].to_dict()
    return _response(
        request,
        {
            "peak_period": top,
            "probable_sources": sources[:5],
            "early_amplifiers": [item for item in sources if item.get("role") == "premier_accelerateur"],
            "scale_change_events": [item for item in sources if item.get("role") == "pivot_institutionnel"],
            "repost_share": row["repost_share"],
            "authors": row["authors"],
            "potential_reach": row["potential_reach"],
        },
        evidence=sources[:5],
        method="combined_peak_and_source_analysis",
        limitations=["La proximité temporelle ne prouve pas à elle seule une causalité."],
    )


def get_top_actors(request: ToolRequest) -> ToolResponse:
    where, params = _where(request)
    with connection(read_only=True) as conn:
        frame = conn.execute(
            f"""
            SELECT author_id, author_name, COUNT(*) AS corpus_posts,
                   MAX(followers) AS followers, MAX(verified) AS verified,
                   SUM(observed_engagement) AS engagement,
                   SUM(reach) AS potential_reach,
                   MIN(created_at) AS first_seen,
                   COUNT(DISTINCT text_id) AS distinct_texts
            FROM posts {where}
            GROUP BY author_id, author_name
            ORDER BY corpus_posts DESC, followers DESC
            LIMIT ?
            """,
            params + [request.limit],
        ).fetch_df()
    return _response(request, {"actors": _records(frame)}, evidence=_records(frame), method="actor_activity_ranking")


def analyze_actor(request: ToolRequest) -> ToolResponse:
    if not request.author:
        raise ValueError("author est requis.")
    with connection(read_only=True) as conn:
        posts = conn.execute(
            """
            SELECT * FROM posts
            WHERE lower(author_name)=lower(?) OR author_id=?
            ORDER BY created_at
            """,
            [request.author, request.author],
        ).fetch_df()
    if posts.empty:
        return _response(request, {"actor": None}, method="actor_profile")
    types = posts["post_type"].value_counts().to_dict()
    role = "commentateur"
    if posts["author_name"].str.lower().eq("lecnc").any():
        role = "institution"
    elif (posts["post_type"] == "ORIGINAL").sum() and posts["observed_engagement"].max() >= posts["observed_engagement"].quantile(.9):
        role = "initiateur"
    elif posts["followers"].max() >= 100_000:
        role = "amplificateur_de_portee"
    elif len(posts) >= 50:
        role = "amplificateur_intensif"
    top = posts.nlargest(min(request.limit, len(posts)), "observed_engagement")[
        ["post_id", "url", "created_at", "post_type", "text", "observed_engagement"]
    ]
    result = {
        "author_id": posts.iloc[-1]["author_id"],
        "author_name": posts.iloc[-1]["author_name"],
        "role_probable": role,
        "posts": len(posts),
        "distinct_texts": int(posts["text_id"].nunique()),
        "followers": int(posts["followers"].max()),
        "first_seen": posts["created_at"].min(),
        "last_seen": posts["created_at"].max(),
        "post_types": types,
        "top_posts": _records(top),
    }
    return _response(
        request,
        {"actor": result},
        evidence=_records(top),
        method="heuristic_actor_profile",
        limitations=["Le rôle est une qualification heuristique fondée uniquement sur le corpus."],
    )


def get_early_amplifiers(request: ToolRequest) -> ToolResponse:
    sources = find_probable_sources(request).result["probable_sources"]
    result = sorted(
        sources,
        key=lambda item: (-float(item.get("velocity", 0)), -int(item.get("retweet_count", 0))),
    )[: request.limit]
    return _response(request, {"early_amplifiers": result}, evidence=result, method="source_velocity_ranking")


def search_posts(request: ToolRequest) -> ToolResponse:
    if not request.query:
        raise ValueError("query est requis.")
    where, params = _where(request)
    connector = " AND " if where else " WHERE "
    params.append(f"%{request.query.lower()}%")
    with connection(read_only=True) as conn:
        frame = conn.execute(
            f"""
            SELECT post_id, url, created_at, author_name, post_type,
                   LEFT(text, 500) AS excerpt, sentiment, observed_engagement
            FROM posts {where}{connector}lower(text) LIKE ?
            ORDER BY observed_engagement DESC, created_at ASC
            LIMIT ?
            """,
            params + [request.limit],
        ).fetch_df()
    return _response(request, {"posts": _records(frame)}, evidence=_records(frame), method="duckdb_lexical_search")


def count_term_mentions(request: ToolRequest) -> ToolResponse:
    if not request.query:
        raise ValueError("query est requis.")
    where, params = _where(request)
    connector = " AND " if where else " WHERE "
    base_query = request.query.strip().lstrip("@")
    spaced_query = re.sub(r"(?<=[a-zà-ÿ])(?=[A-ZÀ-Ý])", " ", base_query)
    compact_query = re.sub(r"\s+", "", base_query)
    variants = list(dict.fromkeys([base_query, spaced_query, compact_query]))
    patterns = [f"%{variant.lower()}%" for variant in variants]
    text_clause = " OR ".join(["lower(text) LIKE ?"] * len(patterns))
    with connection(read_only=True) as conn:
        counts = conn.execute(
            f"""
            SELECT COUNT(*) AS posts,
                   COUNT(DISTINCT text_id) AS distinct_texts,
                   COUNT(DISTINCT author_id) AS distinct_authors,
                   COUNT(DISTINCT CASE WHEN ({text_clause}) THEN post_id END) AS text_mention_posts,
                   COUNT(DISTINCT CASE WHEN ({text_clause}) THEN text_id END) AS text_mention_distinct_texts,
                   COUNT(DISTINCT CASE WHEN lower(replace(author_name, ' ', ''))=lower(?) THEN post_id END) AS authored_posts,
                   COUNT(DISTINCT CASE WHEN lower(replace(author_name, ' ', ''))=lower(?) THEN text_id END) AS authored_texts
            FROM posts {where}{connector}
                 (({text_clause}) OR lower(replace(author_name, ' ', ''))=lower(?))
            """,
            patterns + patterns + [compact_query, compact_query] + params + patterns + [compact_query],
        ).fetch_df()
        examples = conn.execute(
            f"""
            SELECT post_id, native_post_id, url, created_at, author_name, post_type,
                   LEFT(text, 1000) AS excerpt, observed_engagement
            FROM posts {where}{connector}
                 (({text_clause}) OR lower(replace(author_name, ' ', ''))=lower(?))
            ORDER BY
                CASE WHEN lower(replace(author_name, ' ', ''))=lower(?) THEN 0 ELSE 1 END,
                observed_engagement DESC,
                created_at ASC
            LIMIT ?
            """,
            params + patterns + [compact_query, compact_query, request.limit],
        ).fetch_df()
    result = counts.iloc[0].to_dict()
    result["query"] = request.query
    result["matched_variants"] = variants
    example_records = _records(examples)
    result["examples"] = example_records
    aggregate_evidence = {
        "evidence_type": "aggregate_count",
        "query": request.query,
        "matched_variants": variants,
        **{key: _jsonable(value) for key, value in counts.iloc[0].to_dict().items()},
    }
    return _response(
        request,
        result,
        evidence=[aggregate_evidence, *example_records],
        method="exhaustive_lexical_count",
        limitations=["Le comptage est exhaustif dans le corpus préparé et repose sur une correspondance lexicale insensible à la casse."],
    )


def search_authors(request: ToolRequest) -> ToolResponse:
    if not request.query and not request.author:
        raise ValueError("query ou author est requis.")
    query = request.author or request.query or ""
    with connection(read_only=True) as conn:
        frame = conn.execute(
            """
            SELECT author_id, author_name, corpus_posts, followers, verified,
                   first_seen, last_seen
            FROM authors
            WHERE lower(author_name) LIKE ?
            ORDER BY
                CASE WHEN lower(author_name)=lower(?) THEN 0 ELSE 1 END,
                corpus_posts DESC,
                followers DESC
            LIMIT ?
            """,
            [f"%{query.lower()}%", query, request.limit],
        ).fetch_df()
    records = _records(frame)
    return _response(
        request,
        {"query": query, "authors": records, "matches": len(records)},
        evidence=records,
        method="author_name_search",
    )


def get_source_post(request: ToolRequest) -> ToolResponse:
    if not request.post_id and not request.source_url:
        raise ValueError("post_id ou source_url est requis.")
    with connection(read_only=True) as conn:
        if request.source_url:
            frame = conn.execute(
                "SELECT * FROM source_posts WHERE source_url=? LIMIT 1",
                [request.source_url],
            ).fetch_df()
        else:
            frame = conn.execute(
                "SELECT * FROM source_posts WHERE source_native_id=? LIMIT 1",
                [request.post_id],
            ).fetch_df()
    records = _records(frame)
    return _response(
        request,
        {"source_post": records[0] if records else None},
        evidence=records,
        method="full_source_post_lookup",
    )


def get_post_details(request: ToolRequest) -> ToolResponse:
    if not request.post_id and not request.source_url:
        raise ValueError("post_id ou source_url est requis.")
    with connection(read_only=True) as conn:
        if request.source_url:
            frame = conn.execute("SELECT * FROM posts WHERE url = ? LIMIT 1", [request.source_url]).fetch_df()
        else:
            frame = conn.execute(
                "SELECT * FROM posts WHERE post_id = ? OR native_post_id = ? LIMIT 1",
                [request.post_id, request.post_id],
            ).fetch_df()
    return _response(
        request,
        {"post": _records(frame)[0] if len(frame) else None},
        evidence=_records(frame),
        method="post_lookup",
    )


def get_recurring_phrases(request: ToolRequest) -> ToolResponse:
    where, params = _where(request)
    with connection(read_only=True) as conn:
        frame = conn.execute(
            f"SELECT text_id, normalized_text, author_id FROM posts {where}",
            params,
        ).fetch_df()
    if frame.empty:
        return _response(request, {"phrases": []}, method="tfidf_ngram")
    dedup = frame.drop_duplicates("text_id")
    vectorizer = CountVectorizer(
        ngram_range=(2, 3),
        min_df=3,
        max_features=5000,
        stop_words=list(FRENCH_STOPWORDS),
        token_pattern=r"(?u)\b[a-zA-ZÀ-ÿ][a-zA-ZÀ-ÿ']+\b",
    )
    matrix = vectorizer.fit_transform(dedup["normalized_text"].fillna(""))
    terms = np.array(vectorizer.get_feature_names_out())
    counts = np.asarray(matrix.sum(axis=0)).ravel()
    order = counts.argsort()[::-1][: request.limit]
    raw_matrix = vectorizer.transform(frame["normalized_text"].fillna(""))
    raw_counts = np.asarray(raw_matrix.sum(axis=0)).ravel()
    author_sets: dict[str, set] = defaultdict(set)
    selected_terms = {terms[index] for index in order}
    analyser = vectorizer.build_analyzer()
    for row in frame.itertuples():
        for term in set(analyser(row.normalized_text or "")) & selected_terms:
            author_sets[term].add(row.author_id)
    phrases = [
        {
            "phrase": terms[index],
            "unique_text_count": int(counts[index]),
            "raw_post_count": int(raw_counts[index]),
            "distinct_authors": len(author_sets[terms[index]]),
        }
        for index in order
    ]
    return _response(request, {"phrases": phrases}, method="deduplicated_bigram_trigram_frequency")


FRENCH_STOPWORDS = {
    "alors", "au", "aux", "avec", "ce", "ces", "dans", "de", "des", "du", "elle",
    "en", "et", "eux", "il", "ils", "je", "la", "le", "les", "leur", "lui", "ma",
    "mais", "me", "meme", "mes", "moi", "mon", "ne", "nos", "notre", "nous", "on",
    "ou", "par", "pas", "pour", "qu", "que", "qui", "sa", "se", "ses", "son", "sur",
    "ta", "te", "tes", "toi", "ton", "tu", "un", "une", "vos", "votre", "vous",
    "est", "sont", "plus", "fait", "comme", "rt", "https", "co",
}


def get_sentiment_distribution(request: ToolRequest) -> ToolResponse:
    where, params = _where(request)
    unit_expr = {"posts": "COUNT(*)", "unique_texts": "COUNT(DISTINCT text_id)", "authors": "COUNT(DISTINCT author_id)"}[request.unit]
    with connection(read_only=True) as conn:
        frame = conn.execute(
            f"SELECT sentiment, {unit_expr} AS count FROM posts {where} GROUP BY sentiment ORDER BY count DESC",
            params,
        ).fetch_df()
    total = frame["count"].sum()
    frame["share"] = frame["count"] / total if total else 0
    return _response(
        request,
        {"sentiments": _records(frame)},
        method="provided_sentiment_aggregation",
        limitations=["Le modèle ayant produit le sentiment source n'est pas documenté et la cible du sentiment est inconnue."],
    )


def detect_coordination_signals(request: ToolRequest) -> ToolResponse:
    where, params = _where(request)
    connector = " AND " if where else " WHERE "
    with connection(read_only=True) as conn:
        reposts = conn.execute(
            f"""
            SELECT author_id, author_name, source_native_id, created_at, url
            FROM posts {where}{connector}post_type='RETWEET' AND source_native_id IS NOT NULL
            """,
            params,
        ).fetch_df()
    counts = reposts.groupby("author_id").size()
    eligible = counts[counts >= 3].index
    reposts = reposts[reposts["author_id"].isin(eligible)]
    if reposts.empty:
        return _response(request, {"clusters": []}, method="co_retweet_temporal_similarity")

    source_counts = reposts.groupby(["author_id", "source_native_id"]).size().unstack(fill_value=0)
    binary = (source_counts > 0).astype(np.uint8)
    authors = list(binary.index)
    from scipy.sparse import csr_matrix

    sparse_binary = csr_matrix(binary.to_numpy())
    similarities = cosine_similarity(sparse_binary, dense_output=False).tocsr()
    shared = (sparse_binary @ sparse_binary.T).tocoo()
    graph = nx.Graph()
    evidence_pairs = {}
    by_author = {
        author: group[["source_native_id", "created_at"]]
        for author, group in reposts.groupby("author_id")
    }
    for i, j, shared_count in zip(shared.row, shared.col, shared.data):
        if i >= j or shared_count < 3:
            continue
        similarity = float(similarities[i, j])
        if similarity < 0.8:
            continue
        merged = by_author[authors[i]].merge(
            by_author[authors[j]], on="source_native_id", suffixes=("_a", "_b")
        )
        delta = (merged["created_at_a"] - merged["created_at_b"]).abs().dt.total_seconds()
        sync_count = int((delta <= 300).sum())
        if sync_count >= 3:
            graph.add_edge(authors[i], authors[j], similarity=similarity, sync_count=sync_count)
            evidence_pairs[(authors[i], authors[j])] = merged.loc[delta <= 300].head(5)
    clusters = []
    evidence = []
    names = reposts.drop_duplicates("author_id").set_index("author_id")["author_name"].to_dict()
    for index, component in enumerate(nx.connected_components(graph), start=1):
        if len(component) < 3:
            continue
        subgraph = graph.subgraph(component)
        clusters.append({
            "cluster_id": f"coord-{index}",
            "account_count": len(component),
            "accounts": [{"author_id": item, "author_name": names.get(item)} for item in sorted(component)],
            "edges": subgraph.number_of_edges(),
            "mean_similarity": float(np.mean([data["similarity"] for _, _, data in subgraph.edges(data=True)])),
            "synchronised_actions": int(sum(data["sync_count"] for _, _, data in subgraph.edges(data=True))),
        })
        for edge in subgraph.edges():
            sample = evidence_pairs.get(edge)
            if sample is not None:
                evidence.extend(_records(sample.assign(author_a=edge[0], author_b=edge[1])))
    return _response(
        request,
        {"clusters": clusters[: request.limit], "thresholds": {"min_shared_sources": 3, "cosine": 0.8, "window_seconds": 300}},
        evidence=evidence[:20],
        method="co_retweet_temporal_similarity",
        limitations=[
            "Signal de coordination potentielle ; il ne prouve ni manipulation, ni automatisation, ni gestion commune.",
            "Les seuils sont exploratoires et doivent être soumis à une analyse de sensibilité.",
        ],
    )


def get_coordination_evidence(request: ToolRequest) -> ToolResponse:
    return detect_coordination_signals(request)


TOOLS = {
    "get_corpus_overview": get_corpus_overview,
    "search_posts": search_posts,
    "count_term_mentions": count_term_mentions,
    "search_authors": search_authors,
    "get_source_post": get_source_post,
    "get_post_details": get_post_details,
    "get_volume_timeseries": get_volume_timeseries,
    "detect_peaks": detect_peaks,
    "get_crisis_phases": get_crisis_phases,
    "compare_time_windows": compare_time_windows,
    "get_top_source_posts": get_top_source_posts,
    "find_probable_sources": find_probable_sources,
    "analyze_cascade": analyze_cascade,
    "detect_viral_event": detect_viral_event,
    "get_top_actors": get_top_actors,
    "analyze_actor": analyze_actor,
    "get_early_amplifiers": get_early_amplifiers,
    "get_recurring_phrases": get_recurring_phrases,
    "get_sentiment_distribution": get_sentiment_distribution,
    "detect_coordination_signals": detect_coordination_signals,
    "get_coordination_evidence": get_coordination_evidence,
}
