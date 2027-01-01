from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def test_windows_launcher_has_ascii_crlf():
    data = (ROOT / "start_game.cmd").read_bytes()
    data.decode("ascii")
    assert data.startswith(b"@echo off\r\n")
    assert data.endswith(b"\r\n")
    remainder = data.replace(b"\r\n", b"")
    assert b"\r" not in remainder and b"\n" not in remainder


def test_python_version_probe():
    result = subprocess.run([sys.executable, str(ROOT / "tools" / "check_python.py")],
                            capture_output=True, check=False)
    assert result.returncode == (0 if sys.version_info >= (3, 10) else 1)
