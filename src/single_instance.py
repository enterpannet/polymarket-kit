import ctypes
import os
import sys

_lock_fd = None


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        SYNCHRONIZE = 0x00100000
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(SYNCHRONIZE, False, pid)
        if not handle:
            return False
        try:
            WAIT_OBJECT_0 = 0
            WAIT_TIMEOUT = 0x00000102
            result = kernel32.WaitForSingleObject(handle, 0)
            return result == WAIT_TIMEOUT
        finally:
            kernel32.CloseHandle(handle)
    else:
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True


def acquire_lock(root) -> bool:
    global _lock_fd
    root = __import__("pathlib").Path(root)
    lock_path = root / "bot.lock"
    while True:
        try:
            _lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_RDWR)
            os.write(_lock_fd, str(os.getpid()).encode())
            return True
        except FileExistsError:
            pass
        try:
            holder = int(lock_path.read_text(encoding="utf-8").strip() or 0)
        except (ValueError, OSError):
            holder = 0
        if _pid_alive(holder):
            return False
        try:
            lock_path.unlink()
        except OSError:
            return False


def release_lock(root) -> None:
    global _lock_fd
    root = __import__("pathlib").Path(root)
    lock_path = root / "bot.lock"
    if _lock_fd is not None:
        try:
            os.close(_lock_fd)
        except OSError:
            pass
        _lock_fd = None
    try:
        lock_path.unlink()
    except OSError:
        pass
