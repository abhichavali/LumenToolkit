"""What differs between macOS, Linux and Windows: priorities, processes, locks, and whether the disk notes when a file was read."""
import contextlib
import os
import sys

WINDOWS = sys.platform == "win32"


def lower_priority(n):
    """Make way for the user's own programs: n as for `nice`, 10 or 15."""
    if not WINDOWS:
        now = os.nice(0)
        if now < n:
            os.nice(n - now)
        return
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    k.SetPriorityClass(k.GetCurrentProcess(), 0x40 if n >= 15 else 0x4000)     # idle, or below normal


def alive(pid):
    """Is a process with this number running? (On Windows os.kill(pid, 0) isn't a question: it sends Ctrl-C.)"""
    if not WINDOWS:
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype, k.OpenProcess.argtypes = ctypes.c_void_p, [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.OpenProcess(0x1000, 0, pid)
    if not h:
        return False
    code = ctypes.c_uint32()
    k.GetExitCodeProcess(h, ctypes.byref(code))
    k.CloseHandle(h)
    return code.value == 259     # still active


def detached():
    """Keyword arguments for subprocess.Popen: a process that outlives this one and opens no window."""
    if not WINDOWS:
        return {"start_new_session": True}
    import subprocess
    return {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}


@contextlib.contextmanager
def locked(f, waiting=None):
    """Hold an open file as a lock between processes. waiting() is called once if somebody else has it. Not reentrant."""
    if WINDOWS:
        import msvcrt
        import time

        def take():
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)

        def free():
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        told = False
        while True:
            try:
                take()
                break
            except OSError:
                if waiting and not told:
                    waiting()
                told = True
                time.sleep(.2)
        try:
            yield
        finally:
            free()
        return
    import fcntl
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        if waiting:
            waiting()
        fcntl.flock(f, fcntl.LOCK_EX)
    except OSError:     # a disk without locks
        pass
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            fcntl.flock(f, fcntl.LOCK_UN)


class NoLookup:
    """Goes before a server from http.server, which looks up a name for this computer when it starts, and never uses it. On a Mac whose network knows
    no such name that takes half a minute."""

    def server_bind(self):
        import socketserver
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


_notes = {}


def notes_reading(folder):
    """Does the disk record when a file is read? macOS and Linux usually do; Windows and disks mounted `noatime` don't."""
    if folder not in _notes:
        p = os.path.join(folder, ".probe")
        try:
            with open(p, "wb") as f:
                f.write(b"x")
            t = os.stat(p).st_mtime
            os.utime(p, (t - 200, t - 100))     # read before it was last written: some disks only note the first reading after that
            with open(p, "rb") as f:
                f.read()
            _notes[folder] = os.stat(p).st_atime > t - 100
            os.remove(p)
        except OSError:
            _notes[folder] = False
    return _notes[folder]
