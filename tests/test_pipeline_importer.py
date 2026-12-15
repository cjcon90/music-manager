import subprocess
from unittest.mock import MagicMock, patch

import pytest

from app.pipeline.importer import ImportResult, _MB_ID_CONFIG, run_beet_command, run_beet_import


def _mock_run(stdout: str = "", returncode: int = 0) -> MagicMock:
    m = MagicMock()
    m.stdout = stdout
    m.stderr = ""
    m.returncode = returncode
    return m


@patch("app.pipeline.importer.subprocess.run")
def test_search_id_success(mock_run):
    mock_run.return_value = _mock_run("Importing /stage/album\nMatch (98.1%)\n")
    result = run_beet_import("/stage/album", mb_id="mb-123")
    assert result.status == "imported"
    cmd = mock_run.call_args[0][0]
    assert "--search-id" in cmd
    assert "mb-123" in cmd
    assert "--noautotag" not in cmd


@patch("app.pipeline.importer.subprocess.run")
def test_search_id_skip(mock_run):
    mock_run.return_value = _mock_run("Skipping.\n")
    result = run_beet_import("/stage/album", mb_id="mb-123")
    assert result.status == "nomatch"


@patch("app.pipeline.importer.subprocess.run")
def test_noautotag_success(mock_run):
    mock_run.return_value = _mock_run("/stage/album -> /media/music/Artist/Album\n")
    result = run_beet_import("/stage/album", mb_id=None)
    assert result.status == "imported"
    cmd = mock_run.call_args_list[0][0][0]
    assert "--noautotag" in cmd
    assert "--search-id" not in cmd


@patch("app.pipeline.importer.subprocess.run")
def test_noautotag_success_writes_tags_to_files(mock_run):
    """As-is imports never write tags, so lastgenre's genres would stay DB-only.

    After a successful --noautotag import, the albums it added get `beet write`.
    """
    mock_run.return_value = _mock_run("/stage/album -> /media/music/Artist/Album\n")
    run_beet_import("/stage/album", mb_id=None)
    assert mock_run.call_count == 2
    cmd = mock_run.call_args_list[1][0][0]
    assert cmd[:2] == ["beet", "write"]
    assert cmd[2].startswith("added:") and cmd[2].endswith("..")


@patch("app.pipeline.importer.subprocess.run")
def test_search_id_import_does_not_write_again(mock_run):
    """--search-id imports apply metadata and write files themselves."""
    mock_run.return_value = _mock_run("Importing /stage/album\nMatch (98.1%)\n")
    run_beet_import("/stage/album", mb_id="mb-123")
    assert mock_run.call_count == 1


@patch("app.pipeline.importer.subprocess.run")
def test_noautotag_duplicate_does_not_write(mock_run):
    mock_run.return_value = _mock_run("No files imported\n")
    run_beet_import("/stage/album", mb_id=None)
    assert mock_run.call_count == 1


@patch("app.pipeline.importer.subprocess.run")
def test_duplicate(mock_run):
    mock_run.return_value = _mock_run("No files imported\n")
    result = run_beet_import("/stage/album", mb_id=None)
    assert result.status == "duplicate"


@patch("app.pipeline.importer.subprocess.run")
def test_timeout(mock_run):
    mock_run.side_effect = subprocess.TimeoutExpired(cmd="beet", timeout=21600)
    result = run_beet_import("/stage/album", mb_id=None)
    assert result.status == "timeout"
    assert result.output == ""


@patch("app.pipeline.importer.subprocess.run")
def test_noincremental_flag(mock_run):
    mock_run.return_value = _mock_run("")
    run_beet_import("/stage/album", mb_id=None, noincremental=True)
    cmd = mock_run.call_args[0][0]
    assert "--noincremental" in cmd


@patch("app.pipeline.importer.subprocess.run")
def test_no_noincremental_flag(mock_run):
    mock_run.return_value = _mock_run("")
    run_beet_import("/stage/album", mb_id=None, noincremental=False)
    cmd = mock_run.call_args[0][0]
    assert "--noincremental" not in cmd


@patch("app.pipeline.importer.subprocess.run")
def test_move_rematch_success(mock_run):
    """--move rematch: beet outputs the destination path, not the source.

    This was the bug: the old `path not in output` check classified every
    successful move-rematch as a silent failure because beet's output only
    references the new library path after relocation.
    """
    mock_run.return_value = _mock_run(
        "Tagging:\n    The Who - Tommy\n(Similarity: 99.7%) (ID: cc6adf85) The Who - Tommy\nMoving 1 items\n"
    )
    result = run_beet_import("/data/music/The Who/Tommy (1996)", mb_id="cc6adf85", move=True)
    assert result.status == "imported"
    cmd = mock_run.call_args[0][0]
    assert "--move" in cmd


@patch("app.pipeline.importer.subprocess.run")
def test_mb_id_uses_config_overlay(mock_run):
    """Any explicit mb_id — downloads or library — must load the config overlay.

    Manual match is authoritative: the user identified the release, so beet must
    apply it regardless of track-length distance between pressings.
    """
    mock_run.return_value = _mock_run("Importing /stage/album\n")
    run_beet_import("/stage/album", mb_id="abc-123", move=False)
    cmd = mock_run.call_args[0][0]
    assert "-c" in cmd
    assert _MB_ID_CONFIG in cmd


@patch("app.pipeline.importer.subprocess.run")
def test_mb_id_uses_config_overlay_on_rematch(mock_run):
    """Library rematch (move=True + mb_id) also loads the config overlay."""
    mock_run.return_value = _mock_run("Moving 1 items\n")
    run_beet_import("/data/music/The Who/Tommy (1996)", mb_id="abc-123", move=True)
    cmd = mock_run.call_args[0][0]
    assert "-c" in cmd
    assert _MB_ID_CONFIG in cmd


@patch("app.pipeline.importer.subprocess.run")
def test_no_mb_id_does_not_use_config_overlay(mock_run):
    """Automatic imports (mb_id=None) must NOT load the config overlay."""
    mock_run.return_value = _mock_run("Importing /stage/album\n")
    run_beet_import("/stage/album", mb_id=None, move=False)
    cmd = mock_run.call_args_list[0][0][0]
    assert "-c" not in cmd


@patch("app.pipeline.importer.subprocess.run")
def test_silent_failure_no_output(mock_run):
    """Beet exits 0 but produces empty output — silent crash, must be nomatch."""
    mock_run.return_value = _mock_run("")
    result = run_beet_import("/stage/album", mb_id="mb-123")
    assert result.status == "nomatch"


@patch("app.pipeline.importer.subprocess.run")
def test_output_combines_stdout_stderr(mock_run):
    m = MagicMock()
    m.stdout = "Tagging:\n    Artist - Album\n"
    m.stderr = "some warning\n"
    m.returncode = 0
    mock_run.return_value = m
    result = run_beet_import("/stage/album", mb_id=None)
    assert result.status == "imported"
    assert "Tagging" in result.output
    assert "some warning" in result.output


@patch("app.pipeline.importer.subprocess.run")
def test_run_beet_command_sets_beetsdir(mock_run):
    """run_beet_command must set BEETSDIR in the subprocess environment."""
    mock_run.return_value = MagicMock(returncode=0)
    run_beet_command(["beet", "fetchart"])
    call_kwargs = mock_run.call_args.kwargs
    assert "BEETSDIR" in call_kwargs["env"]


@patch("app.pipeline.importer.subprocess.run")
def test_run_beet_command_accepts_input(mock_run):
    """run_beet_command must pass the input kwarg to subprocess."""
    mock_run.return_value = MagicMock(returncode=0)
    run_beet_command(["beet", "remove", "-d", "id:1"], input="yes\n")
    call_kwargs = mock_run.call_args.kwargs
    assert call_kwargs.get("input") == "yes\n"


def test_run_beet_command_raises_when_the_lock_is_held():
    """A request must never wait on a running import.

    Blocking here occupied the only worker until gunicorn's arbiter killed it,
    which also killed the in-flight `beet import` and started the re-queue loop.
    """
    from app.pipeline import importer

    importer._beet_lock.acquire()
    try:
        with pytest.raises(importer.BeetBusy):
            importer.run_beet_command(["beet", "version"], lock_timeout=0.05)
    finally:
        importer._beet_lock.release()


def test_run_beet_command_releases_the_lock_when_the_subprocess_raises():
    import subprocess
    from unittest.mock import patch

    from app.pipeline import importer

    with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("beet", 1)):
        with pytest.raises(subprocess.TimeoutExpired):
            importer.run_beet_command(["beet", "version"])

    assert importer._beet_lock.acquire(timeout=0.05), "lock was not released"
    importer._beet_lock.release()


def test_run_beet_command_waits_for_another_process_holding_the_lock_file(beet_lock_file):
    """The agents genre job writes beets from another process and takes the same file lock."""
    import fcntl

    from app.pipeline import importer

    with open(beet_lock_file, "w") as other:
        fcntl.flock(other, fcntl.LOCK_EX)
        with pytest.raises(importer.BeetBusy):
            importer.run_beet_command(["beet", "version"], lock_timeout=0.3)

    assert importer._beet_lock.acquire(timeout=0.05), "lock was not released"
    importer._beet_lock.release()


def test_run_beet_command_frees_the_lock_file_afterwards(beet_lock_file):
    import fcntl
    from unittest.mock import patch

    from app.pipeline import importer

    with patch("subprocess.run"):
        importer.run_beet_command(["beet", "version"])

    with open(beet_lock_file, "w") as other:
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
