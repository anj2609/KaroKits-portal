"""AdForge backend.

Windows note: when Windows' application control (Smart App Control) blocks the database driver's bundled
DLL (psycopg_binary), use psycopg's pure-Python mode with a PostgreSQL client library Windows does trust:
LIBPQ_DIR if set, else the one pgAdmin 4 ships. This only runs on Windows and only before psycopg loads.
"""
import os
import sys

if sys.platform == "win32" and not os.environ.get("PSYCOPG_IMPL"):
    _candidates = [os.environ.get("LIBPQ_DIR", ""), r"C:\Program Files\pgAdmin 4\runtime", r"C:\Program Files\PostgreSQL\17\bin"]
    _dir = next((d for d in _candidates if d and os.path.isfile(os.path.join(d, "libpq.dll"))), None)
    if _dir:
        try:
            import psycopg_binary  # noqa: F401  # loads fine where Windows allows its DLL: keep the fast driver
        except ImportError:
            os.environ["PSYCOPG_IMPL"] = "python"
            os.environ["PATH"] = _dir + os.pathsep + os.environ.get("PATH", "")
            os.add_dll_directory(_dir)
