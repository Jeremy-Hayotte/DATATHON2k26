from __future__ import annotations

import json
import uuid

from app.db import connection, init_operational_tables
from app.schemas import ApprovalRequest, CaseCreate


def create_case(payload: CaseCreate) -> dict:
    init_operational_tables()
    case_id = str(uuid.uuid4())
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO cases (case_id, question, requested_output, channel, status)
            VALUES (?, ?, ?, ?, ?)
            """,
            [case_id, payload.question, payload.requested_output, payload.channel, "CREATED"],
        )
    return get_case(case_id)


def get_case(case_id: str) -> dict:
    init_operational_tables()
    with connection(read_only=True) as conn:
        frame = conn.execute("SELECT * FROM cases WHERE case_id=?", [case_id]).fetch_df()
        approvals = conn.execute(
            "SELECT * FROM approvals WHERE case_id=? ORDER BY created_at", [case_id]
        ).fetch_df()
    if frame.empty:
        raise KeyError(case_id)
    record = frame.iloc[0].to_dict()
    for key in ("analyst_report", "strategy", "draft"):
        if record.get(key):
            record[key] = json.loads(record[key]) if isinstance(record[key], str) else record[key]
    record["approvals"] = approvals.to_dict("records")
    return record


def update_case(case_id: str, *, status: str, field: str | None = None, value: dict | None = None) -> dict:
    if field not in (None, "analyst_report", "strategy", "draft"):
        raise ValueError("Champ de dossier invalide.")
    with connection() as conn:
        if field:
            conn.execute(
                f"UPDATE cases SET {field}=?, status=?, updated_at=CURRENT_TIMESTAMP WHERE case_id=?",
                [json.dumps(value, ensure_ascii=False, default=str), status, case_id],
            )
        else:
            conn.execute(
                "UPDATE cases SET status=?, updated_at=CURRENT_TIMESTAMP WHERE case_id=?",
                [status, case_id],
            )
    return get_case(case_id)


def approve_case(case_id: str, stage: str, payload: ApprovalRequest) -> dict:
    case = get_case(case_id)
    if stage == "strategy" and case["status"] != "AWAITING_STRATEGY_APPROVAL":
        raise ValueError("Le dossier n'attend pas une validation stratégique.")
    if stage == "draft" and case["status"] != "AWAITING_FINAL_APPROVAL":
        raise ValueError("Le dossier n'attend pas une validation finale.")
    approval_id = str(uuid.uuid4())
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO approvals VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            [
                approval_id, case_id, stage, payload.approved,
                payload.selected_option, payload.comment,
            ],
        )
    if stage == "strategy":
        status = "STRATEGY_APPROVED" if payload.approved else "STRATEGY_REJECTED"
    else:
        status = "FINAL_APPROVED" if payload.approved else "DRAFT_REJECTED"
    return update_case(case_id, status=status)

