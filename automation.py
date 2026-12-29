import logging
import os
import threading
import time
import tempfile
from pathlib import Path

import schedule
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from config import (
    FILE_READY_TIMEOUT_SECONDS,
    FILE_STABLE_CHECKS,
    FILE_STABLE_INTERVAL_SECONDS,
    OUTPUT_DIR,
    REPORTS,
    SCHEDULE_TIMES,
    TEMPLATE_DIR,
    WATCH_DEBOUNCE_SECONDS,
    WORD_FILE,
)
from data_processing import process_tables
from pdf_generator import generate_pdf
from word_reader import read_word_tables

LOGGER = logging.getLogger(__name__)


class SourceChangedError(RuntimeError):
    pass


def _file_signature(path: Path) -> tuple[int, int]:
    stat = path.stat()
    return stat.st_size, stat.st_mtime_ns


def wait_for_stable_file(path: Path) -> tuple[int, int]:
    deadline = time.monotonic() + FILE_READY_TIMEOUT_SECONDS
    previous = None
    stable_checks = 0

    while time.monotonic() < deadline:
        if path.is_file():
            try:
                signature = _file_signature(path)
                with path.open("rb") as source:
                    source.read(1)
            except OSError:
                stable_checks = 0
                previous = None
            else:
                if signature == previous:
                    stable_checks += 1
                else:
                    previous = signature
                    stable_checks = 1
                if stable_checks >= FILE_STABLE_CHECKS:
                    return signature
        time.sleep(FILE_STABLE_INTERVAL_SECONDS)

    raise TimeoutError(f"Word file did not become ready within {FILE_READY_TIMEOUT_SECONDS}s: {path}")


def update_all_reports() -> list[Path]:
    source_signature = wait_for_stable_file(WORD_FILE)
    raw_tables = read_word_tables(WORD_FILE)
    report_rows = process_tables(raw_tables)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    generated: list[Path] = []
    with tempfile.TemporaryDirectory(prefix=".price-update-", dir=OUTPUT_DIR) as temporary_dir:
        staged_outputs = []
        for report_key, definition in REPORTS.items():
            staged_path = Path(temporary_dir) / definition["output"]
            generate_pdf(report_key, report_rows[report_key], staged_path)
            staged_outputs.append((staged_path, OUTPUT_DIR / definition["output"]))

        if _file_signature(WORD_FILE) != source_signature:
            raise SourceChangedError("Word document changed during PDF generation; staged PDFs discarded")

        for staged_path, final_path in staged_outputs:
            os.replace(staged_path, final_path)
            generated.append(final_path)

    return generated


class UpdateCoordinator:
    def __init__(self) -> None:
        self._state_lock = threading.Lock()
        self._running = False
        self._pending = False
        self._pending_reason = ""

    def request_update(self, reason: str) -> None:
        with self._state_lock:
            if self._running:
                self._pending = True
                self._pending_reason = reason
                LOGGER.info("Update already running; queued one follow-up run (%s)", reason)
                return
            self._running = True
        threading.Thread(target=self._worker, args=(reason,), daemon=True).start()

    def run_once(self) -> list[Path]:
        with self._state_lock:
            if self._running:
                raise RuntimeError("An update is already running")
        return update_all_reports()

    def _worker(self, reason: str) -> None:
        next_reason = reason
        while True:
            try:
                outputs = update_all_reports()
                LOGGER.info("Generated %s: %s", next_reason, ", ".join(str(path) for path in outputs))
            except Exception:
                LOGGER.exception("Update failed (%s)", next_reason)

            with self._state_lock:
                if self._pending:
                    next_reason = self._pending_reason
                    self._pending = False
                    self._pending_reason = ""
                else:
                    self._running = False
                    return


def _is_word_event(event: FileSystemEvent) -> bool:
    candidates = [getattr(event, "src_path", "")]
    destination = getattr(event, "dest_path", "")
    if destination:
        candidates.append(destination)
    target = os.path.normcase(os.path.abspath(WORD_FILE))
    return any(os.path.normcase(os.path.abspath(path)) == target for path in candidates if path)


class WordChangeHandler(FileSystemEventHandler):
    def __init__(self, coordinator: UpdateCoordinator) -> None:
        self._coordinator = coordinator
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()

    def on_modified(self, event: FileSystemEvent) -> None:
        self._schedule_if_target(event)

    def on_created(self, event: FileSystemEvent) -> None:
        self._schedule_if_target(event)

    def on_moved(self, event: FileSystemEvent) -> None:
        self._schedule_if_target(event)

    def _schedule_if_target(self, event: FileSystemEvent) -> None:
        if event.is_directory or not _is_word_event(event):
            return
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
            self._timer = threading.Timer(
                WATCH_DEBOUNCE_SECONDS,
                self._coordinator.request_update,
                args=("Word file changed",),
            )
            self._timer.daemon = True
            self._timer.start()

    def cancel(self) -> None:
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()


def run_automation() -> None:
    WORD_FILE.parent.mkdir(parents=True, exist_ok=True)
    TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    coordinator = UpdateCoordinator()
    handler = WordChangeHandler(coordinator)
    observer = Observer()
    observer.schedule(handler, str(WORD_FILE.parent), recursive=False)
    observer.start()

    scheduler = schedule.Scheduler()
    for run_time in SCHEDULE_TIMES:
        scheduler.every().day.at(run_time).do(coordinator.request_update, "Scheduled update")

    coordinator.request_update("Startup update")
    LOGGER.info("Watching %s; scheduled times: %s", WORD_FILE, ", ".join(SCHEDULE_TIMES))

    try:
        while True:
            scheduler.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        LOGGER.info("Stopping automation")
    finally:
        handler.cancel()
        observer.stop()
        observer.join()

