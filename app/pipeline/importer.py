import fcntl
import logging
import os
import subprocess
import threading
import time
from dataclasses import dataclass
from datetime import datetime

from app import config
from app.config import BEETSDIR

log = logging.getLogger(__name__)

class BeetLock:
    """A thread lock plus an flock on BEET_LOCK_FILE, so other processes writing beets wait too."""

    def __init__(self):
        self._thread = threading.Lock()
        self._fd = None

    def acquire(self, timeout: float = -1) -> bool:
        deadline = None if timeout < 0 else time.monotonic() + timeout
        if not self._thread.acquire(timeout=timeout):
            return False
        fd = os.open(config.BEET_LOCK_FILE, os.O_RDWR | os.O_CREAT, 0o644)
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self._fd = fd
                return True
            except BlockingIOError:
                if deadline is not None and time.monotonic() >= deadline:
                    os.close(fd)
                    self._thread.release()
                    return False
                time.sleep(0.2)

    def release(self) -> None:
        fd, self._fd = self._fd, None
        os.close(fd)
        self._thread.release()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()


# Serialise all beet invocations — beet's SQLite DB does not tolerate concurrent writers
_beet_lock = BeetLock()

# How long a web request will wait for the lock before giving up. An import can
# hold it for hours, and a request that blocks that long occupies a worker until
# gunicorn's arbiter kills the worker for a missed heartbeat — which also kills
# the in-flight `beet import`, which crash recovery then re-queues. That is the
# import-churn loop seen on 2026-07-25; failing fast is what breaks it.
BEET_LOCK_TIMEOUT = 10


class BeetBusy(RuntimeError):
    """The beet lock is held by a running import; the caller should retry later."""


# Config overlay applied whenever the user has explicitly chosen an MB release ID.
# Sets strong_rec_thresh: 1.0 so beet auto-applies the match regardless of
# track-length differences between pressings. The user already made the call.
_MB_ID_CONFIG = os.path.join(BEETSDIR, "rematch-config.yaml")


def run_beet_command(
    cmd: list[str],
    *,
    timeout: int = 60,
    input: str | None = None,
    lock_timeout: float = BEET_LOCK_TIMEOUT,
) -> subprocess.CompletedProcess:
    """Run an arbitrary beet subcommand under the serialisation lock.

    Use this for any beet call outside the main import path (e.g. fetchart,
    remove) so all beet processes share the same SQLite-write lock and avoid
    database corruption from concurrent writes.

    Raises BeetBusy if the lock is not free within *lock_timeout* seconds, so
    a request never waits on a running import — see BEET_LOCK_TIMEOUT.
    """
    if not _beet_lock.acquire(timeout=lock_timeout):
        raise BeetBusy("a beets import is currently running")
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            input=input,
            env={**os.environ, "BEETSDIR": BEETSDIR},
        )
    finally:
        _beet_lock.release()


@dataclass
class ImportResult:
    """Return value from run_beet_import. status is one of: imported | nomatch | duplicate | timeout."""

    status: str  # "imported" | "nomatch" | "duplicate" | "timeout"
    output: str


def run_beet_import(
    path: str,
    mb_id: str | None,
    noincremental: bool = True,
    move: bool = False,
) -> ImportResult:
    """Run beet import under the serialisation lock; return a structured ImportResult.

    When mb_id is set the user has explicitly chosen the release — bypass beet's
    quality threshold by loading the rematch config overlay (strong_rec_thresh: 1.0).
    Automatic imports (mb_id=None) use the standard config thresholds.
    """
    cmd = ["beet"]
    if mb_id:
        # User-selected release: accept any match distance.
        cmd += ["-c", _MB_ID_CONFIG]
    cmd += ["import", "--quiet"]
    if noincremental:
        cmd.append("--noincremental")
    if move:
        cmd.append("--move")
    if mb_id:
        cmd += ["--search-id", mb_id]
    else:
        cmd.append("--noautotag")
    cmd.append(path)

    started = datetime.now()
    with _beet_lock:
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=21600,
                env={**os.environ, "BEETSDIR": BEETSDIR},
            )
        except subprocess.TimeoutExpired:
            return ImportResult(status="timeout", output="")

    output = result.stdout + result.stderr

    if result.returncode != 0:
        msg = output.strip() or "[no output]"
        log.error("beet exited %d for %s: %s", result.returncode, path, msg)
        return ImportResult(
            status="nomatch",
            output=f"[beet error — exit {result.returncode}]\n{output}",
        )

    if "Skipping." in output:
        return ImportResult(status="nomatch", output=output)
    if "No files imported" in output:
        return ImportResult(status="duplicate", output=output)

    if not output.strip():
        log.error("beet silent failure for %s — no output produced", path)
        return ImportResult(
            status="nomatch",
            output="[beet silent failure — no output]",
        )

    if not mb_id:
        _write_tags_added_since(started)
    return ImportResult(status="imported", output=output)


def _write_tags_added_since(started: datetime) -> None:
    """Write DB tags into the files of albums added since *started*.

    --noautotag imports never write tags, so genres set by lastgenre during the
    import would otherwise exist only in the beets DB, not in the files Navidrome reads.
    """
    query = f"added:{started:%Y-%m-%dT%H:%M:%S}.."
    try:
        result = run_beet_command(["beet", "write", query], timeout=600, lock_timeout=600)
    except BeetBusy:
        log.error("beet write skipped for %s: beet lock busy", query)
        return
    if result.returncode != 0:
        log.error("beet write failed for %s: %s", query, (result.stdout + result.stderr).strip())
