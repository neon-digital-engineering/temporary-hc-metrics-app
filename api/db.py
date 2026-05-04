import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import DB_PATH


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = connect()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS report_run (
            run_id TEXT PRIMARY KEY,
            report_type TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at_utc TEXT NOT NULL,
            started_at_utc TEXT,
            finished_at_utc TEXT,
            output_base_path TEXT NOT NULL,
            output_dir TEXT NOT NULL,
            params_json TEXT NOT NULL,
            error_message TEXT,
            canceled INTEGER NOT NULL DEFAULT 0,
            schedule_id TEXT
        );

        CREATE TABLE IF NOT EXISTS run_artifact (
            artifact_id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            name TEXT NOT NULL,
            path TEXT NOT NULL,
            mime_type TEXT,
            size_bytes INTEGER,
            created_at_utc TEXT NOT NULL,
            FOREIGN KEY(run_id) REFERENCES report_run(run_id)
        );

        CREATE TABLE IF NOT EXISTS run_log (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            timestamp_utc TEXT NOT NULL,
            stream TEXT NOT NULL,
            message TEXT NOT NULL,
            FOREIGN KEY(run_id) REFERENCES report_run(run_id)
        );

        CREATE TABLE IF NOT EXISTS report_schedule (
            schedule_id TEXT PRIMARY KEY,
            report_type TEXT NOT NULL,
            day_of_week INTEGER NOT NULL,
            run_time_local TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1,
            params_json TEXT NOT NULL,
            output_base_path TEXT NOT NULL,
            created_at_utc TEXT NOT NULL,
            updated_at_utc TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS dashboard_point (
            point_id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_type TEXT NOT NULL,
            metric_key TEXT NOT NULL,
            metric_value REAL,
            metric_text TEXT,
            metric_date_utc TEXT NOT NULL,
            run_id TEXT NOT NULL,
            group_key TEXT,
            group_value TEXT,
            source_artifact TEXT,
            created_at_utc TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS dashboard_snapshot (
            snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_type TEXT NOT NULL,
            metric_key TEXT NOT NULL,
            metric_value REAL,
            metric_text TEXT,
            metric_date_utc TEXT NOT NULL,
            run_id TEXT NOT NULL,
            group_key TEXT,
            group_value TEXT,
            updated_at_utc TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_dashboard_point_report_metric_date
            ON dashboard_point(report_type, metric_key, metric_date_utc);
        CREATE INDEX IF NOT EXISTS idx_dashboard_point_run
            ON dashboard_point(run_id);
        CREATE INDEX IF NOT EXISTS idx_dashboard_snapshot_report_metric
            ON dashboard_snapshot(report_type, metric_key);
        """
    )
    conn.commit()
    conn.close()


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return dict(row)


def insert_run(
    run_id: str,
    report_type: str,
    output_base_path: str,
    output_dir: str,
    params: dict[str, Any],
    schedule_id: str | None = None,
) -> None:
    conn = connect()
    conn.execute(
        """
        INSERT INTO report_run(
            run_id, report_type, status, created_at_utc, output_base_path, output_dir, params_json, schedule_id
        ) VALUES (?, ?, 'queued', ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            report_type,
            utc_now_iso(),
            output_base_path,
            output_dir,
            json.dumps(params),
            schedule_id,
        ),
    )
    conn.commit()
    conn.close()


def get_run(run_id: str) -> dict[str, Any] | None:
    conn = connect()
    row = conn.execute("SELECT * FROM report_run WHERE run_id = ?", (run_id,)).fetchone()
    conn.close()
    result = row_to_dict(row)
    if result:
        result["params"] = json.loads(result["params_json"])
    return result


def list_runs(limit: int = 100) -> list[dict[str, Any]]:
    conn = connect()
    rows = conn.execute(
        "SELECT * FROM report_run ORDER BY created_at_utc DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    out: list[dict[str, Any]] = []
    for row in rows:
        item = row_to_dict(row)
        if item:
            item["params"] = json.loads(item["params_json"])
            out.append(item)
    return out


def get_next_queued_run() -> dict[str, Any] | None:
    conn = connect()
    row = conn.execute(
        """
        SELECT * FROM report_run
        WHERE status = 'queued'
        ORDER BY created_at_utc ASC
        LIMIT 1
        """
    ).fetchone()
    conn.close()
    result = row_to_dict(row)
    if result:
        result["params"] = json.loads(result["params_json"])
    return result


def mark_run_running(run_id: str) -> None:
    conn = connect()
    conn.execute(
        """
        UPDATE report_run
        SET status = 'running',
            started_at_utc = ?
        WHERE run_id = ? AND status = 'queued'
        """,
        (utc_now_iso(), run_id),
    )
    conn.commit()
    conn.close()


def mark_run_finished(run_id: str, status: str, error_message: str | None = None) -> None:
    conn = connect()
    conn.execute(
        """
        UPDATE report_run
        SET status = ?,
            finished_at_utc = ?,
            error_message = ?
        WHERE run_id = ?
        """,
        (status, utc_now_iso(), error_message, run_id),
    )
    conn.commit()
    conn.close()


def mark_run_canceled(run_id: str) -> None:
    conn = connect()
    conn.execute(
        """
        UPDATE report_run
        SET canceled = 1,
            status = CASE
                WHEN status = 'queued' THEN 'canceled'
                WHEN status = 'running' THEN status
                ELSE status
            END,
            finished_at_utc = CASE
                WHEN status = 'queued' THEN ?
                ELSE finished_at_utc
            END
        WHERE run_id = ?
        """,
        (utc_now_iso(), run_id),
    )
    conn.commit()
    conn.close()


def is_run_canceled(run_id: str) -> bool:
    conn = connect()
    row = conn.execute(
        "SELECT canceled FROM report_run WHERE run_id = ?",
        (run_id,),
    ).fetchone()
    conn.close()
    if row is None:
        return False
    return bool(row["canceled"])


def add_run_log(run_id: str, stream: str, message: str) -> None:
    conn = connect()
    conn.execute(
        """
        INSERT INTO run_log(run_id, timestamp_utc, stream, message)
        VALUES (?, ?, ?, ?)
        """,
        (run_id, utc_now_iso(), stream, message),
    )
    conn.commit()
    conn.close()


def list_run_logs(run_id: str, limit: int = 1000) -> list[dict[str, Any]]:
    conn = connect()
    rows = conn.execute(
        """
        SELECT * FROM run_log
        WHERE run_id = ?
        ORDER BY log_id ASC
        LIMIT ?
        """,
        (run_id, limit),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def clear_artifacts(run_id: str) -> None:
    conn = connect()
    conn.execute("DELETE FROM run_artifact WHERE run_id = ?", (run_id,))
    conn.commit()
    conn.close()


def add_artifact(
    run_id: str,
    name: str,
    path: str,
    size_bytes: int,
    mime_type: str | None = None,
) -> None:
    conn = connect()
    conn.execute(
        """
        INSERT INTO run_artifact(run_id, name, path, size_bytes, mime_type, created_at_utc)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (run_id, name, path, size_bytes, mime_type, utc_now_iso()),
    )
    conn.commit()
    conn.close()


def list_artifacts(run_id: str) -> list[dict[str, Any]]:
    conn = connect()
    rows = conn.execute(
        """
        SELECT * FROM run_artifact
        WHERE run_id = ?
        ORDER BY name ASC
        """,
        (run_id,),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_artifact(run_id: str, name: str) -> dict[str, Any] | None:
    conn = connect()
    row = conn.execute(
        """
        SELECT * FROM run_artifact
        WHERE run_id = ? AND name = ?
        """,
        (run_id, name),
    ).fetchone()
    conn.close()
    return row_to_dict(row)


def insert_schedule(
    schedule_id: str,
    report_type: str,
    day_of_week: int,
    run_time_local: str,
    enabled: bool,
    output_base_path: str,
    params: dict[str, Any],
) -> None:
    now = utc_now_iso()
    conn = connect()
    conn.execute(
        """
        INSERT INTO report_schedule(
            schedule_id, report_type, day_of_week, run_time_local, enabled, params_json, output_base_path, created_at_utc, updated_at_utc
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            schedule_id,
            report_type,
            day_of_week,
            run_time_local,
            1 if enabled else 0,
            json.dumps(params),
            output_base_path,
            now,
            now,
        ),
    )
    conn.commit()
    conn.close()


def update_schedule_enabled(schedule_id: str, enabled: bool) -> None:
    conn = connect()
    conn.execute(
        """
        UPDATE report_schedule
        SET enabled = ?, updated_at_utc = ?
        WHERE schedule_id = ?
        """,
        (1 if enabled else 0, utc_now_iso(), schedule_id),
    )
    conn.commit()
    conn.close()


def delete_schedule(schedule_id: str) -> None:
    conn = connect()
    conn.execute("DELETE FROM report_schedule WHERE schedule_id = ?", (schedule_id,))
    conn.commit()
    conn.close()


def list_schedules() -> list[dict[str, Any]]:
    conn = connect()
    rows = conn.execute(
        "SELECT * FROM report_schedule ORDER BY created_at_utc DESC"
    ).fetchall()
    conn.close()
    out: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["params"] = json.loads(item["params_json"])
        out.append(item)
    return out


def get_schedule(schedule_id: str) -> dict[str, Any] | None:
    conn = connect()
    row = conn.execute(
        "SELECT * FROM report_schedule WHERE schedule_id = ?",
        (schedule_id,),
    ).fetchone()
    conn.close()
    if row is None:
        return None
    item = dict(row)
    item["params"] = json.loads(item["params_json"])
    return item


def clear_dashboard_points_for_run(run_id: str) -> None:
    conn = connect()
    conn.execute("DELETE FROM dashboard_point WHERE run_id = ?", (run_id,))
    conn.commit()
    conn.close()


def insert_dashboard_points(points: list[dict[str, Any]]) -> None:
    if not points:
        return

    rows = []
    for point in points:
        rows.append(
            (
                point["report_type"],
                point["metric_key"],
                point.get("metric_value"),
                point.get("metric_text"),
                point["metric_date_utc"],
                point["run_id"],
                point.get("group_key"),
                point.get("group_value"),
                point.get("source_artifact"),
                utc_now_iso(),
            )
        )

    conn = connect()
    conn.executemany(
        """
        INSERT INTO dashboard_point(
            report_type, metric_key, metric_value, metric_text, metric_date_utc,
            run_id, group_key, group_value, source_artifact, created_at_utc
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()
    conn.close()


def rebuild_dashboard_snapshot(report_type: str | None = None) -> int:
    conn = connect()
    cur = conn.cursor()

    if report_type:
        cur.execute("DELETE FROM dashboard_snapshot WHERE report_type = ?", (report_type,))
        where_clause = "WHERE report_type = ?"
        args: tuple[Any, ...] = (report_type,)
    else:
        cur.execute("DELETE FROM dashboard_snapshot")
        where_clause = ""
        args = ()

    rows = cur.execute(
        f"""
        SELECT p.report_type, p.metric_key, p.metric_value, p.metric_text, p.metric_date_utc,
               p.run_id, p.group_key, p.group_value
        FROM dashboard_point p
        JOIN (
            SELECT report_type, metric_key, COALESCE(group_key, '') AS group_key_norm,
                   COALESCE(group_value, '') AS group_value_norm, MAX(metric_date_utc) AS max_date
            FROM dashboard_point
            {where_clause}
            GROUP BY report_type, metric_key, COALESCE(group_key, ''), COALESCE(group_value, '')
        ) latest
            ON p.report_type = latest.report_type
           AND p.metric_key = latest.metric_key
           AND COALESCE(p.group_key, '') = latest.group_key_norm
           AND COALESCE(p.group_value, '') = latest.group_value_norm
           AND p.metric_date_utc = latest.max_date
        """,
        args,
    ).fetchall()

    inserts = []
    for row in rows:
        inserts.append(
            (
                row["report_type"],
                row["metric_key"],
                row["metric_value"],
                row["metric_text"],
                row["metric_date_utc"],
                row["run_id"],
                row["group_key"],
                row["group_value"],
                utc_now_iso(),
            )
        )

    if inserts:
        cur.executemany(
            """
            INSERT INTO dashboard_snapshot(
                report_type, metric_key, metric_value, metric_text, metric_date_utc,
                run_id, group_key, group_value, updated_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            inserts,
        )

    conn.commit()
    conn.close()
    return len(inserts)


def list_dashboard_points(
    report_type: str | None = None,
    metric_key: str | None = None,
    group_key: str | None = None,
    limit: int = 2000,
) -> list[dict[str, Any]]:
    conn = connect()

    clauses = []
    args: list[Any] = []
    if report_type:
        clauses.append("report_type = ?")
        args.append(report_type)
    if metric_key:
        clauses.append("metric_key = ?")
        args.append(metric_key)
    if group_key:
        clauses.append("group_key = ?")
        args.append(group_key)

    where = ""
    if clauses:
        where = "WHERE " + " AND ".join(clauses)

    rows = conn.execute(
        f"""
        SELECT * FROM dashboard_point
        {where}
        ORDER BY metric_date_utc DESC, point_id DESC
        LIMIT ?
        """,
        (*args, limit),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def list_dashboard_snapshots(report_type: str | None = None) -> list[dict[str, Any]]:
    conn = connect()
    if report_type:
        rows = conn.execute(
            """
            SELECT * FROM dashboard_snapshot
            WHERE report_type = ?
            ORDER BY metric_key ASC
            """,
            (report_type,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM dashboard_snapshot ORDER BY report_type ASC, metric_key ASC"
        ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_latest_run_for_report(report_type: str) -> dict[str, Any] | None:
    conn = connect()
    row = conn.execute(
        """
        SELECT * FROM report_run
        WHERE report_type = ?
        ORDER BY created_at_utc DESC
        LIMIT 1
        """,
        (report_type,),
    ).fetchone()
    conn.close()
    result = row_to_dict(row)
    if result:
        result["params"] = json.loads(result["params_json"])
    return result


def list_succeeded_runs(report_type: str | None = None) -> list[dict[str, Any]]:
    conn = connect()
    if report_type:
        rows = conn.execute(
            """
            SELECT * FROM report_run
            WHERE status = 'succeeded' AND report_type = ?
            ORDER BY created_at_utc ASC
            """,
            (report_type,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT * FROM report_run
            WHERE status = 'succeeded'
            ORDER BY created_at_utc ASC
            """
        ).fetchall()
    conn.close()
    out: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["params"] = json.loads(item["params_json"])
        out.append(item)
    return out
