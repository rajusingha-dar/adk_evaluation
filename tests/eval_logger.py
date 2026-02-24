


# tests/eval_logger.py
#
# EvalLogger — Captures evaluation results and writes structured log files.
#
# WINDOWS FIX: pytest on Windows invalidates sys.__stdout__ during test collection.
# We use a safe_print() helper that catches OSError/WinError 6 and falls back
# to writing directly to stderr or silently ignoring the print.
#
# Writes three log artefacts per run:
#   logs/<YYYY-MM-DD>/<test_name>.json   — structured JSON (machine-readable)
#   logs/<YYYY-MM-DD>/<test_name>.log    — human-readable plain text
#   logs/summary.jsonl                   — append-only history (one line per run)

from __future__ import annotations

import io
import json
import os
import sys
import traceback
from datetime import datetime, timezone
from typing import Awaitable, Optional

# ─── Log directory ────────────────────────────────────────────────────────────
_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_TESTS_DIR)
LOGS_ROOT = os.path.join(_PROJECT_ROOT, "logs")
SUMMARY_FILE = os.path.join(LOGS_ROOT, "summary.jsonl")


def _safe_print(message: str) -> None:
    """
    Windows-safe print that avoids OSError: [WinError 6] The handle is invalid.

    pytest on Windows captures stdout/stderr during test runs. sys.__stdout__
    can become an invalid handle after pytest takes over. We try each fallback
    in order until one works.
    """
    # Try sys.__stdout__ first (direct terminal, bypasses pytest capture)
    try:
        if sys.__stdout__ and not getattr(sys.__stdout__, 'closed', True):
            sys.__stdout__.write(message + "\n")
            sys.__stdout__.flush()
            return
    except (OSError, AttributeError):
        pass

    # Try sys.__stderr__ as fallback
    try:
        if sys.__stderr__ and not getattr(sys.__stderr__, 'closed', True):
            sys.__stderr__.write(message + "\n")
            sys.__stderr__.flush()
            return
    except (OSError, AttributeError):
        pass

    # Final fallback: write to a separate console log file
    # This guarantees the message is never lost even if all streams are closed
    try:
        console_log = os.path.join(LOGS_ROOT, "console.log")
        os.makedirs(LOGS_ROOT, exist_ok=True)
        with open(console_log, "a", encoding="utf-8") as f:
            f.write(message + "\n")
    except Exception:
        pass  # Truly silent fallback — log files still get written regardless


class EvalLogger:
    """
    Async context manager that wraps an ADK evaluation call and logs the results.

    Usage:
        async with EvalLogger("test_basic_intent", "unit") as logger:
            await logger.run(AgentEvaluator.evaluate(...))

    Log files written:
        logs/<date>/<test_name>.json   — structured JSON result
        logs/<date>/<test_name>.log    — human-readable with full ADK output
        logs/summary.jsonl             — append-only run history
    """

    def __init__(self, test_name: str, test_type: str = "unit"):
        self.test_name = test_name
        self.test_type = test_type
        self._start_time: Optional[datetime] = None
        self._end_time: Optional[datetime] = None
        self._captured_output: str = ""
        self._status: str = "NOT_RUN"
        self._error_message: Optional[str] = None
        self._error_traceback: Optional[str] = None

    async def __aenter__(self) -> "EvalLogger":
        self._start_time = datetime.now(timezone.utc)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        self._end_time = datetime.now(timezone.utc)

        # Handle exceptions that propagated from logger.run()
        if exc_type is AssertionError:
            self._status = "FAILED"
            self._error_message = str(exc_val)
        elif exc_type is not None:
            self._status = "ERROR"
            self._error_message = str(exc_val)
            self._error_traceback = "".join(
                traceback.format_exception(exc_type, exc_val, exc_tb)
            )

        # Always write logs — even on failure
        try:
            self._write_logs()
        except Exception as log_err:
            # Logging must NEVER cause the test to fail with a different error
            _safe_print(f"[EvalLogger] Warning: could not write log files: {log_err}")

        # Return False so exceptions propagate to pytest (test still marked failed)
        return False

    async def run(self, coro: Awaitable) -> None:
        """
        Awaits the ADK coroutine while capturing its stdout output for logging.
        Re-raises any exception so pytest sees the real failure reason.
        """
        stdout_capture = io.StringIO()
        original_stdout = sys.stdout

        try:
            sys.stdout = stdout_capture
            await coro
            self._status = "PASSED"
        except AssertionError as e:
            self._status = "FAILED"
            self._error_message = str(e)
            raise
        except Exception as e:
            self._status = "ERROR"
            self._error_message = str(e)
            self._error_traceback = traceback.format_exc()
            raise
        finally:
            # CRITICAL: always restore stdout before doing anything else
            sys.stdout = original_stdout
            self._captured_output = stdout_capture.getvalue()

    # ─── Private helpers ──────────────────────────────────────────────────────

    def _elapsed_seconds(self) -> float:
        if self._start_time and self._end_time:
            return round((self._end_time - self._start_time).total_seconds(), 2)
        return 0.0

    def _date_dir(self) -> str:
        date_str = (self._start_time or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
        date_dir = os.path.join(LOGS_ROOT, date_str)
        os.makedirs(date_dir, exist_ok=True)
        return date_dir

    def _build_record(self) -> dict:
        return {
            "test_name": self.test_name,
            "test_type": self.test_type,
            "status": self._status,
            "start_time": self._start_time.isoformat() if self._start_time else None,
            "end_time": self._end_time.isoformat() if self._end_time else None,
            "elapsed_seconds": self._elapsed_seconds(),
            "error_message": self._error_message,
            "error_traceback": self._error_traceback,
            "adk_output": self._captured_output,
        }

    def _write_logs(self):
        os.makedirs(LOGS_ROOT, exist_ok=True)
        record = self._build_record()
        date_dir = self._date_dir()

        # 1. Structured JSON
        json_path = os.path.join(date_dir, f"{self.test_name}.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2)

        # 2. Human-readable .log
        log_path = os.path.join(date_dir, f"{self.test_name}.log")
        _write_human_log(log_path, record)

        # 3. Append-only summary
        summary_record = {k: v for k, v in record.items() if k != "adk_output"}
        with open(SUMMARY_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(summary_record) + "\n")

        # 4. Console output — Windows-safe
        icon = "✅" if self._status == "PASSED" else "❌"
        _safe_print(
            f"\n{icon} [{self.test_type.upper()}] {self.test_name} "
            f"— {self._status} ({self._elapsed_seconds()}s)\n"
            f"   📄 Log: {log_path}"
        )


# ─── Human-readable log writer ────────────────────────────────────────────────

def _write_human_log(log_path: str, record: dict):
    status = record["status"]
    icon = "✅ PASSED" if status == "PASSED" else ("❌ FAILED" if status == "FAILED" else "💥 ERROR")

    lines = [
        "=" * 70,
        "  ADK EVALUATION LOG",
        "=" * 70,
        f"  Test Name  : {record['test_name']}",
        f"  Test Type  : {record['test_type'].upper()}",
        f"  Status     : {icon}",
        f"  Started    : {record['start_time']}",
        f"  Finished   : {record['end_time']}",
        f"  Duration   : {record['elapsed_seconds']}s",
        "=" * 70,
        "",
        "─── ADK Evaluation Output " + "─" * 44,
        "",
    ]

    if record.get("adk_output"):
        lines.append(record["adk_output"].strip())
    else:
        lines.append("  (no output captured — stdout may have been suppressed)")
    lines.append("")

    if record.get("error_message"):
        lines += [
            "─── Failure Details " + "─" * 50,
            "",
            f"  Message: {record['error_message']}",
            "",
        ]

    if record.get("error_traceback"):
        lines += [
            "─── Traceback " + "─" * 56,
            "",
            record["error_traceback"],
            "",
        ]

    lines += ["=" * 70, ""]

    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ─── Summary utilities ────────────────────────────────────────────────────────

def read_summary(n: int = 20) -> list[dict]:
    """
    Read the last n entries from summary.jsonl.

    Usage:
        from tests.eval_logger import read_summary
        for entry in read_summary(10):
            print(entry["test_name"], entry["status"])
    """
    if not os.path.exists(SUMMARY_FILE):
        return []
    with open(SUMMARY_FILE, "r", encoding="utf-8") as f:
        lines = f.readlines()
    records = []
    for line in lines[-n:]:
        line = line.strip()
        if line:
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return records


def print_summary(n: int = 20):
    """
    Print a formatted table of the last n test runs.

    Usage:
        python -c "from tests.eval_logger import print_summary; print_summary()"
    """
    records = read_summary(n)
    if not records:
        print("No evaluation runs recorded yet.")
        return

    print()
    print(f"{'Test Name':<40} {'Type':<12} {'Status':<8} {'Duration':>10}  {'Time'}")
    print("─" * 90)
    for r in records:
        icon = "✅" if r["status"] == "PASSED" else "❌"
        start = r.get("start_time", "")[:19].replace("T", " ") if r.get("start_time") else "-"
        print(
            f"{icon} {r['test_name']:<38} {r['test_type']:<12} {r['status']:<8} "
            f"{r['elapsed_seconds']:>8.1f}s  {start}"
        )

    print()
    passed = sum(1 for r in records if r["status"] == "PASSED")
    failed = sum(1 for r in records if r["status"] == "FAILED")
    errors = sum(1 for r in records if r["status"] == "ERROR")
    print(f"Last {len(records)} runs — ✅ {passed} passed  ❌ {failed} failed  💥 {errors} errors")
    print()


# # tests/eval_logger.py
# #
# # EvalLogger — Captures evaluation results and writes structured log files.
# #
# # HOW IT WORKS:
# #   ADK's AgentEvaluator prints results to stdout and raises AssertionError on failure.
# #   EvalLogger wraps each evaluate() call as an async context manager that:
# #     1. Redirects stdout so we capture ADK's printed output
# #     2. Records start/end time
# #     3. Catches pass (normal completion) vs fail (AssertionError)
# #     4. Writes two log files per test run:
# #        - logs/YYYY-MM-DD/test_name.json   → structured JSON (for parsing/dashboards)
# #        - logs/YYYY-MM-DD/test_name.log    → human-readable plain text
# #        - logs/summary.jsonl               → one line per run, append-only (full history)
# #
# # USAGE (in test_agent.py):
# #   async with EvalLogger("test_basic_intent", "unit") as logger:
# #       await logger.run(AgentEvaluator.evaluate(...))

# from __future__ import annotations

# import io
# import json
# import os
# import sys
# import traceback
# from contextlib import contextmanager
# from datetime import datetime, timezone
# from typing import Awaitable, Optional


# # ─── Log directory ────────────────────────────────────────────────────────────
# # Logs are written to: <project_root>/logs/YYYY-MM-DD/
# # project_root is inferred from this file's location (tests/../)
# _TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
# _PROJECT_ROOT = os.path.dirname(_TESTS_DIR)
# LOGS_ROOT = os.path.join(_PROJECT_ROOT, "logs")
# SUMMARY_FILE = os.path.join(LOGS_ROOT, "summary.jsonl")


# class EvalLogger:
#     """
#     Async context manager that wraps an ADK evaluation call and logs the results.

#     Writes:
#       logs/<date>/<test_name>.json   — structured JSON result
#       logs/<date>/<test_name>.log    — human-readable log
#       logs/summary.jsonl             — append-only history of all runs
#     """

#     def __init__(self, test_name: str, test_type: str = "unit"):
#         """
#         Args:
#             test_name : Name of the test (used as filename base).
#             test_type : "unit" or "integration" — stored in log for filtering.
#         """
#         self.test_name = test_name
#         self.test_type = test_type

#         # These are filled during the run
#         self._start_time: Optional[datetime] = None
#         self._end_time: Optional[datetime] = None
#         self._captured_output: str = ""
#         self._status: str = "NOT_RUN"
#         self._error_message: Optional[str] = None
#         self._error_traceback: Optional[str] = None

#     async def __aenter__(self) -> "EvalLogger":
#         self._start_time = datetime.now(timezone.utc)
#         return self

#     async def __aexit__(self, exc_type, exc_val, exc_tb):
#         self._end_time = datetime.now(timezone.utc)

#         # exc_type is set if an exception propagated OUT of `async with` block
#         # (i.e. from logger.run() re-raising). We handle it here for logging.
#         if exc_type is not None:
#             if exc_type is AssertionError:
#                 # ADK raises AssertionError when eval thresholds are not met
#                 self._status = "FAILED"
#                 self._error_message = str(exc_val)
#             else:
#                 # Unexpected error (import error, network error, etc.)
#                 self._status = "ERROR"
#                 self._error_message = str(exc_val)
#                 self._error_traceback = "".join(
#                     traceback.format_exception(exc_type, exc_val, exc_tb)
#                 )

#         self._write_logs()

#         # Return False so exceptions still propagate to pytest (test still fails)
#         return False

#     async def run(self, coro: Awaitable) -> None:
#         """
#         Awaits the coroutine (AgentEvaluator.evaluate(...)) while capturing
#         all stdout output for logging.
#         """
#         stdout_capture = io.StringIO()
#         original_stdout = sys.stdout

#         try:
#             sys.stdout = stdout_capture
#             await coro
#             self._status = "PASSED"
#         except AssertionError as e:
#             self._status = "FAILED"
#             self._error_message = str(e)
#             raise  # re-raise so pytest marks the test as failed
#         except Exception as e:
#             self._status = "ERROR"
#             self._error_message = str(e)
#             self._error_traceback = traceback.format_exc()
#             raise
#         finally:
#             sys.stdout = original_stdout
#             self._captured_output = stdout_capture.getvalue()

#     # ─── Private helpers ──────────────────────────────────────────────────────

#     def _elapsed_seconds(self) -> float:
#         if self._start_time and self._end_time:
#             return round((self._end_time - self._start_time).total_seconds(), 2)
#         return 0.0

#     def _date_dir(self) -> str:
#         """Returns the date-stamped log subdirectory path, creating it if needed."""
#         date_str = (self._start_time or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
#         date_dir = os.path.join(LOGS_ROOT, date_str)
#         os.makedirs(date_dir, exist_ok=True)
#         return date_dir

#     def _build_record(self) -> dict:
#         """Builds the structured log record dictionary."""
#         return {
#             "test_name": self.test_name,
#             "test_type": self.test_type,
#             "status": self._status,
#             "start_time": self._start_time.isoformat() if self._start_time else None,
#             "end_time": self._end_time.isoformat() if self._end_time else None,
#             "elapsed_seconds": self._elapsed_seconds(),
#             "error_message": self._error_message,
#             "error_traceback": self._error_traceback,
#             "adk_output": self._captured_output,
#         }

#     def _write_logs(self):
#         """Writes all log files. Called from __aexit__."""
#         os.makedirs(LOGS_ROOT, exist_ok=True)
#         record = self._build_record()
#         date_dir = self._date_dir()

#         # ── 1. Structured JSON log ─────────────────────────────────────────────
#         json_path = os.path.join(date_dir, f"{self.test_name}.json")
#         with open(json_path, "w", encoding="utf-8") as f:
#             json.dump(record, f, indent=2)

#         # ── 2. Human-readable .log file ────────────────────────────────────────
#         log_path = os.path.join(date_dir, f"{self.test_name}.log")
#         _write_human_readable_log(log_path, record)

#         # ── 3. Append to summary.jsonl (one line per run) ──────────────────────
#         summary_record = {k: v for k, v in record.items() if k != "adk_output"}
#         with open(SUMMARY_FILE, "a", encoding="utf-8") as f:
#             f.write(json.dumps(summary_record) + "\n")

#         # ── 4. Print log path to console (visible in pytest output) ───────────
#         status_icon = "✅" if self._status == "PASSED" else "❌"
#         print(
#             f"\n{status_icon} [{self.test_type.upper()}] {self.test_name} "
#             f"— {self._status} ({self._elapsed_seconds()}s)\n"
#             f"   📄 Log: {log_path}\n",
#             file=sys.__stdout__,
#         )


# # ─── Human-readable log writer ────────────────────────────────────────────────

# def _write_human_readable_log(log_path: str, record: dict):
#     """Writes a clean, readable .log file from the record dict."""
#     status = record["status"]
#     icon = "✅ PASSED" if status == "PASSED" else ("❌ FAILED" if status == "FAILED" else "💥 ERROR")

#     lines = [
#         "=" * 70,
#         f"  ADK EVALUATION LOG",
#         "=" * 70,
#         f"  Test Name  : {record['test_name']}",
#         f"  Test Type  : {record['test_type'].upper()}",
#         f"  Status     : {icon}",
#         f"  Started    : {record['start_time']}",
#         f"  Finished   : {record['end_time']}",
#         f"  Duration   : {record['elapsed_seconds']}s",
#         "=" * 70,
#         "",
#     ]

#     # ADK output section
#     lines.append("─── ADK Evaluation Output ───────────────────────────────────────────")
#     lines.append("")
#     if record.get("adk_output"):
#         lines.append(record["adk_output"].strip())
#     else:
#         lines.append("  (no output captured)")
#     lines.append("")

#     # Error section (only if failed/error)
#     if record.get("error_message"):
#         lines.append("─── Failure Details ─────────────────────────────────────────────────")
#         lines.append("")
#         lines.append(f"  Message: {record['error_message']}")
#         lines.append("")

#     if record.get("error_traceback"):
#         lines.append("─── Traceback ───────────────────────────────────────────────────────")
#         lines.append("")
#         lines.append(record["error_traceback"])
#         lines.append("")

#     lines.append("=" * 70)
#     lines.append("")

#     with open(log_path, "w", encoding="utf-8") as f:
#         f.write("\n".join(lines))


# # ─── Summary reader utility ───────────────────────────────────────────────────

# def read_summary(n: int = 20) -> list[dict]:
#     """
#     Reads the last `n` entries from summary.jsonl.
#     Useful for quick inspection from a Python shell or script.

#     Usage:
#         from tests.eval_logger import read_summary
#         for entry in read_summary(10):
#             print(entry["test_name"], entry["status"], entry["elapsed_seconds"])
#     """
#     if not os.path.exists(SUMMARY_FILE):
#         return []

#     with open(SUMMARY_FILE, "r", encoding="utf-8") as f:
#         lines = f.readlines()

#     records = []
#     for line in lines[-n:]:
#         line = line.strip()
#         if line:
#             try:
#                 records.append(json.loads(line))
#             except json.JSONDecodeError:
#                 pass

#     return records


# def print_summary(n: int = 20):
#     """
#     Prints a formatted summary table of the last `n` test runs.

#     Usage:
#         python -c "from tests.eval_logger import print_summary; print_summary()"
#     """
#     records = read_summary(n)
#     if not records:
#         print("No evaluation runs recorded yet.")
#         return

#     print()
#     print(f"{'Test Name':<40} {'Type':<12} {'Status':<8} {'Duration':>10}  {'Time'}")
#     print("─" * 90)
#     for r in records:
#         icon = "✅" if r["status"] == "PASSED" else "❌"
#         start = r.get("start_time", "")[:19].replace("T", " ") if r.get("start_time") else "-"
#         print(
#             f"{icon} {r['test_name']:<38} {r['test_type']:<12} {r['status']:<8} "
#             f"{r['elapsed_seconds']:>8.1f}s  {start}"
#         )
#     print()

#     passed = sum(1 for r in records if r["status"] == "PASSED")
#     failed = sum(1 for r in records if r["status"] == "FAILED")
#     errors = sum(1 for r in records if r["status"] == "ERROR")
#     print(f"Last {len(records)} runs — ✅ {passed} passed  ❌ {failed} failed  💥 {errors} errors")
#     print()