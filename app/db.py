from contextlib import contextmanager
import threading

import duckdb

from app.config import get_settings


_DATABASE_LOCK = threading.RLock()


@contextmanager
def connection(read_only: bool = False):
    settings = get_settings()
    # DuckDB refuses concurrent connections to the same file when they use
    # different configurations. FastAPI serves health checks and analytical
    # calls in parallel, so mixing read_only=True and False caused intermittent
    # 500 errors. Keep a single connection configuration for the API process;
    # callers still express read intent through this parameter for clarity.
    with _DATABASE_LOCK:
        conn = duckdb.connect(str(settings.duckdb_path), read_only=False)
        try:
            yield conn
        finally:
            conn.close()


def table_exists(table: str) -> bool:
    with connection() as conn:
        return bool(
            conn.execute(
                "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?",
                [table],
            ).fetchone()[0]
        )


def init_operational_tables() -> None:
    with connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS analysis_runs (
                run_id VARCHAR PRIMARY KEY,
                tool_name VARCHAR,
                parameters JSON,
                status VARCHAR,
                result_summary JSON,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS cases (
                case_id VARCHAR PRIMARY KEY,
                question VARCHAR,
                requested_output VARCHAR,
                channel VARCHAR,
                status VARCHAR,
                analyst_report JSON,
                strategy JSON,
                draft JSON,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS approvals (
                approval_id VARCHAR PRIMARY KEY,
                case_id VARCHAR,
                stage VARCHAR,
                approved BOOLEAN,
                selected_option VARCHAR,
                comment VARCHAR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS drafts (
                draft_id VARCHAR PRIMARY KEY,
                case_id VARCHAR,
                channel VARCHAR,
                content VARCHAR,
                checks JSON,
                status VARCHAR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS jobs (
                job_id VARCHAR PRIMARY KEY,
                job_type VARCHAR,
                status VARCHAR,
                progress DOUBLE,
                detail VARCHAR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
