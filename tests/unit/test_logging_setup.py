import os
import sys
import shutil
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from core.logging_setup import setup_logging


def test_log_file_captures_print_output_immediately():
    """Regression: first version buffered writes and lost everything
    except the first line unless the process exited cleanly — bad for
    a log whose whole point is surviving crashes."""
    tmpdir = tempfile.mkdtemp()
    orig_stdout, orig_stderr = sys.stdout, sys.stderr
    try:
        log_path = setup_logging(log_dir=tmpdir)
        print("hello from test")
        # Deliberately do NOT flush/close anything manually — the fix
        # must auto-flush on every write, not rely on process exit.
        with open(log_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "hello from test" in content
    finally:
        sys.stdout, sys.stderr = orig_stdout, orig_stderr
        shutil.rmtree(tmpdir, ignore_errors=True)
