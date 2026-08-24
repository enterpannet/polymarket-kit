import os
import subprocess
import sys

from src.single_instance import acquire_lock, release_lock


def test_acquire_release_cycle(tmp_path):
    assert acquire_lock(tmp_path) is True
    assert acquire_lock(tmp_path) is False
    release_lock(tmp_path)
    assert acquire_lock(tmp_path) is True
    release_lock(tmp_path)


def test_steals_lock_of_dead_process(tmp_path):
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()

    (tmp_path / "bot.lock").write_text(str(proc.pid), encoding="utf-8")
    assert acquire_lock(tmp_path) is True
    release_lock(tmp_path)


def test_respects_live_owner(tmp_path):
    live = subprocess.Popen([sys.executable, "-c", "input()"])
    try:
        (tmp_path / "bot.lock").write_text(str(live.pid), encoding="utf-8")
        assert acquire_lock(tmp_path) is False
    finally:
        live.kill()
        live.wait()
    release_lock(tmp_path)
    (tmp_path / "bot.lock").unlink(missing_ok=True)
