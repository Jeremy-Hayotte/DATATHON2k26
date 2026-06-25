from __future__ import annotations

import os
from datetime import datetime

import httpx
import pandas as pd
import plotly.express as px
import streamlit as st


API = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
N8N = os.getenv("N8N_WEBHOOK_BASE_URL", "http://localhost:5678/webhook").rstrip("/")

st.set_page_config(page_title="CNC Crisis Intelligence", layout="wide")
st.title("CNC Crisis Intelligence")
st.caption("Investigation, stratégie et rédaction assistées — aucune publication automatique.")


def api_get(path: str):
    response = httpx.get(f"{API}{path}", timeout=60)
    response.raise_for_status()
    return response.json()


def api_post(path: str, payload: dict | None = None, timeout: float = 180):
    response = httpx.post(f"{API}{path}", json=payload or {}, timeout=timeout)
    response.raise_for_status()
    return response.json()


def tool(name: str, payload: dict | None = None):
    return api_post(f"/tools/{name}", payload or {})


def orchestrated_post(webhook: str, fallback_path: str, payload: dict):
    try:
        response = httpx.post(f"{N8N}/{webhook}", json=payload, timeout=240)
        response.raise_for_status()
        return response.json()
    except Exception:
        st.info("n8n indisponible : exécution locale via FastAPI.")
        return api_post(fallback_path, payload, timeout=240)


try:
    health = api_get("/health")
except Exception as exc:
    st.error(f"API indisponible : {exc}")
    st.stop()

with st.sidebar:
    st.subheader("État")
    st.json(health)
    if not health["database_ready"]:
        if st.button("Préparer les données"):
            st.session_state["job"] = api_post("/admin/prepare")
    if health["database_ready"] and st.button("Classifier les narratifs (hybride)"):
        st.session_state["job"] = api_post(
            "/admin/classify-narratives?resume=true&mode=hybrid&sample_size=300"
        )
    if "job" in st.session_state:
        job = api_get(f"/admin/jobs/{st.session_state['job']['job_id']}")
        st.progress(float(job["progress"]))
        st.write(job["status"], job["detail"])

if not health["database_ready"]:
    st.warning("Préparez le dataset depuis la barre latérale.")
    st.stop()

dashboard, investigation, strategy_tab, writing_tab = st.tabs(
    ["Dashboard", "Investigation", "Stratégie", "Rédaction"]
)

with dashboard:
    overview = tool("get_corpus_overview")["result"]
    summary = overview["summary"]
    cols = st.columns(4)
    cols[0].metric("Publications", f"{int(summary['posts']):,}".replace(",", " "))
    cols[1].metric("Textes distincts", f"{int(summary['unique_texts']):,}".replace(",", " "))
    cols[2].metric("Auteurs", f"{int(summary['authors']):,}".replace(",", " "))
    cols[3].metric("Part des retweets", f"{summary['retweet_share']:.1%}")

    series = tool("get_volume_timeseries", {"frequency": "day", "unit": "posts"})["result"]["series"]
    timeline = pd.DataFrame(series)
    if not timeline.empty:
        timeline["timestamp"] = pd.to_datetime(timeline["timestamp"])
        st.plotly_chart(
            px.line(timeline, x="timestamp", y="value", markers=True, title="Volume quotidien"),
            use_container_width=True,
        )

    left, right = st.columns(2)
    with left:
        st.subheader("Publications sources")
        sources = tool("get_top_source_posts", {"limit": 10})["result"]["sources"]
        st.dataframe(pd.DataFrame(sources), use_container_width=True, hide_index=True)
    with right:
        st.subheader("Acteurs les plus actifs")
        actors = tool("get_top_actors", {"limit": 10})["result"]["actors"]
        st.dataframe(pd.DataFrame(actors), use_container_width=True, hide_index=True)

    try:
        narratives = tool("get_narrative_distribution", {"unit": "posts"})["result"]["narratives"]
        if narratives:
            st.subheader("Narratifs classifiés")
            narrative_df = pd.DataFrame(narratives)
            st.plotly_chart(px.bar(narrative_df, x="name", y="count"), use_container_width=True)
        else:
            st.info("La classification narrative n'a pas encore été exécutée.")
    except Exception:
        st.info("La classification narrative n'a pas encore été exécutée.")

with investigation:
    st.subheader("Questionner le corpus")
    question = st.text_area(
        "Question",
        value="Pourquoi la crise explose-t-elle le 26 mars ?",
        height=100,
    )
    if st.button("Analyser", type="primary"):
        with st.spinner("Analyse en cours…"):
            report = orchestrated_post(
                "analyst-agent",
                "/agents/analyze",
                {"question": question},
            )
            st.session_state["analyst_report"] = report
        st.markdown(report["direct_answer"])
        if report["computed_facts"]:
            st.subheader("Faits calculés")
            st.dataframe(pd.DataFrame(report["computed_facts"]), use_container_width=True)
        if report["evidence"]:
            st.subheader("Preuves")
            st.dataframe(pd.DataFrame(report["evidence"]), use_container_width=True)
        if report["limitations"]:
            st.warning("\n".join(f"- {item}" for item in report["limitations"]))

with strategy_tab:
    st.subheader("Construire un dossier stratégique")
    question = st.text_area(
        "Question stratégique",
        value="Quelles options de réponse le CNC pouvait-il envisager ?",
        key="strategy_question",
    )
    channel = st.selectbox("Canal cible", ["communique", "x_post", "x_thread", "faq", "talking_points"])
    if st.button("Créer le diagnostic et la stratégie"):
        with st.spinner("Création du dossier…"):
            case = api_post("/cases", {"question": question, "requested_output": "strategy", "channel": channel})
            case_id = case["case_id"]
            orchestrated_post(
                "analyst-agent",
                "/agents/analyze",
                {"question": question, "case_id": case_id},
            )
            strategy = orchestrated_post(
                "strategist-agent",
                "/agents/strategize",
                {"question": question, "case_id": case_id},
            )
            st.session_state["case_id"] = case_id
            st.session_state["strategy"] = strategy
    if "strategy" in st.session_state:
        strategy = st.session_state["strategy"]
        st.metric("Niveau de risque", f"{strategy['risk_level']} — {strategy['risk_score']}/100")
        for option in strategy["options"]:
            with st.expander(option["name"], expanded=True):
                st.write(option["objective"])
                st.write("**Bénéfices**", option["benefits"])
                st.write("**Risques**", option["risks"])
        option_ids = [option["option_id"] for option in strategy["options"]]
        selected = st.selectbox("Option à approuver", option_ids)
        if st.button("Approuver la stratégie"):
            case = orchestrated_post(
                "approve-strategy",
                f"/cases/{st.session_state['case_id']}/approve-strategy",
                {
                    "case_id": st.session_state["case_id"],
                    "approved": True,
                    "selected_option": selected,
                    "comment": "Validation Streamlit",
                },
            )
            st.success(f"Stratégie approuvée — statut {case['status']}")

with writing_tab:
    st.subheader("Rédiger après approbation")
    case_id = st.text_input("Identifiant du dossier", value=st.session_state.get("case_id", ""))
    channel = st.selectbox(
        "Format",
        ["communique", "x_post", "x_thread", "faq", "talking_points"],
        key="writer_channel",
    )
    if st.button("Générer le projet"):
        with st.spinner("Rédaction et contrôles…"):
            draft = orchestrated_post(
                "writer-agent",
                "/agents/write",
                {"question": "Rédiger selon la stratégie approuvée", "case_id": case_id, "channel": channel},
            )
            st.session_state["draft"] = draft
    if "draft" in st.session_state:
        draft = st.session_state["draft"]
        st.text_area("Projet", value=draft["content"], height=350)
        st.write("Contrôle des affirmations :", draft["claim_check_status"])
        if draft["warnings"]:
            st.warning("\n".join(draft["warnings"]))
        if st.button("Valider le projet final"):
            result = orchestrated_post(
                "approve-draft",
                f"/cases/{case_id}/approve-draft",
                {"case_id": case_id, "approved": True, "comment": "Validation finale Streamlit"},
            )
            st.success(f"Projet validé — statut {result['status']}")
