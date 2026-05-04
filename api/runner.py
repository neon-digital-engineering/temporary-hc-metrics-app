import mimetypes
import shutil
import subprocess
import threading
import time
from pathlib import Path
from uuid import uuid4

import db
from dashboard_extract import extract_dashboard_for_run
from credentials import get_shared_harvest_api_key
from reports import build_script_invocation


class RunManager:
    def __init__(self, max_concurrent_runs: int = 1) -> None:
        self.max_concurrent_runs = max_concurrent_runs
        self._worker = threading.Thread(target=self._run_loop, daemon=True)
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._active_processes: dict[str, subprocess.Popen[str]] = {}

    def start(self) -> None:
        if not self._worker.is_alive():
            self._worker.start()

    def stop(self) -> None:
        self._stop_event.set()

    def create_run(
        self,
        report_type: str,
        params: dict,
        output_base_path: str,
        schedule_id: str | None = None,
    ) -> str:
        run_id = str(uuid4())
        output_dir = Path(output_base_path) / report_type / run_id
        output_dir.mkdir(parents=True, exist_ok=True)
        db.insert_run(
            run_id=run_id,
            report_type=report_type,
            output_base_path=str(output_base_path),
            output_dir=str(output_dir),
            params=params,
            schedule_id=schedule_id,
        )
        db.add_run_log(run_id, "system", "Run queued.")
        return run_id

    def cancel_run(self, run_id: str) -> bool:
        run = db.get_run(run_id)
        if not run:
            return False

        if run["status"] in ("succeeded", "failed", "canceled"):
            return False

        db.mark_run_canceled(run_id)
        db.add_run_log(run_id, "system", "Cancellation requested.")

        with self._lock:
            proc = self._active_processes.get(run_id)
            if proc and proc.poll() is None:
                proc.terminate()

        return True

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                active_running = len(self._active_processes)

            if active_running >= self.max_concurrent_runs:
                time.sleep(0.5)
                continue

            next_run = db.get_next_queued_run()
            if not next_run:
                time.sleep(0.5)
                continue

            self._execute_run(next_run)

    def _execute_run(self, run: dict) -> None:
        run_id = run["run_id"]

        if db.is_run_canceled(run_id):
            db.mark_run_finished(run_id, "canceled")
            db.add_run_log(run_id, "system", "Run canceled before execution.")
            return

        api_key, source = get_shared_harvest_api_key()
        if not api_key:
            db.mark_run_finished(
                run_id,
                "failed",
                "No Greenhouse API credential available.",
            )
            db.add_run_log(run_id, "stderr", "No credential found in keyring or environment variable.")
            return

        db.mark_run_running(run_id)
        db.add_run_log(run_id, "system", f"Run started. Credential source: {source}.")

        output_dir = Path(run["output_dir"])
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            command = build_script_invocation(
                report_type=run["report_type"],
                params=run["params"],
                output_dir=output_dir,
                api_key=api_key,
            )
        except Exception as exc:
            db.mark_run_finished(run_id, "failed", str(exc))
            db.add_run_log(run_id, "stderr", f"Failed to build command: {exc}")
            return

        proc: subprocess.Popen[str] | None = None
        try:
            proc = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )

            with self._lock:
                self._active_processes[run_id] = proc

            assert proc.stdout is not None
            for line in proc.stdout:
                message = line.rstrip()
                if message:
                    db.add_run_log(run_id, "stdout", message)

            return_code = proc.wait()
            canceled = db.is_run_canceled(run_id)
            if canceled:
                db.mark_run_finished(run_id, "canceled")
                db.add_run_log(run_id, "system", "Run canceled.")
                return

            if return_code == 0:
                self._index_artifacts(run_id, output_dir)
                db.mark_run_finished(run_id, "succeeded")
                db.add_run_log(run_id, "system", "Run completed successfully.")
                db.add_run_log(run_id, "system", "Dashboard extraction started.")
                try:
                    run_record = db.get_run(run_id) or run
                    extract_result = extract_dashboard_for_run(run_record)
                    warnings = extract_result.get("warnings", [])
                    if extract_result.get("processed"):
                        db.add_run_log(
                            run_id,
                            "system",
                            (
                                "Dashboard extraction completed. "
                                f"points={extract_result.get('points_inserted', 0)}, "
                                f"snapshot_rows={extract_result.get('snapshot_rows', 0)}"
                            ),
                        )
                    else:
                        reason = extract_result.get("reason", "unknown_reason")
                        db.add_run_log(run_id, "stderr", f"Dashboard extraction skipped: {reason}.")
                    for warning in warnings[:25]:
                        db.add_run_log(run_id, "stderr", f"Dashboard extractor warning: {warning}")
                    if len(warnings) > 25:
                        db.add_run_log(
                            run_id,
                            "stderr",
                            f"Dashboard extractor emitted {len(warnings) - 25} additional warning(s).",
                        )
                except Exception as exc:
                    db.add_run_log(
                        run_id,
                        "stderr",
                        f"Dashboard extraction failed (run remains succeeded): {exc}",
                    )
            else:
                db.mark_run_finished(run_id, "failed", f"Script exited with code {return_code}.")
                db.add_run_log(run_id, "stderr", f"Run failed with exit code {return_code}.")
        except Exception as exc:
            db.mark_run_finished(run_id, "failed", str(exc))
            db.add_run_log(run_id, "stderr", f"Execution exception: {exc}")
        finally:
            with self._lock:
                if run_id in self._active_processes:
                    self._active_processes.pop(run_id, None)

    def _index_artifacts(self, run_id: str, output_dir: Path) -> None:
        db.clear_artifacts(run_id)
        if not output_dir.exists():
            return

        for path in sorted(output_dir.iterdir()):
            if not path.is_file():
                continue
            mime_type, _ = mimetypes.guess_type(path.name)
            db.add_artifact(
                run_id=run_id,
                name=path.name,
                path=str(path),
                size_bytes=path.stat().st_size,
                mime_type=mime_type or "application/octet-stream",
            )


def delete_run_artifacts(run_id: str) -> bool:
    run = db.get_run(run_id)
    if not run:
        return False

    output_dir = Path(run["output_dir"])
    if output_dir.exists():
        shutil.rmtree(output_dir, ignore_errors=True)
    db.clear_artifacts(run_id)
    db.add_run_log(run_id, "system", "Artifacts deleted.")
    return True
