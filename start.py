"""One-command start: create the environment, install packages, run the app."""
import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

os.chdir(ROOT)
if not PYTHON.exists():
    if not (3, 11) <= sys.version_info[:2] <= (3, 13):
        sys.exit(f"Python 3.11, 3.12 or 3.13 is needed. This is {sys.version.split()[0]}.")
    print("Creating the Python environment...")
    subprocess.check_call([sys.executable, "-m", "venv", str(VENV)])
stamp = VENV / "installed.txt"
wanted = hashlib.sha256((ROOT / "requirements.txt").read_bytes()).hexdigest()
if not stamp.exists() or stamp.read_text() != wanted:
    print("Installing packages. The first time takes a few minutes...")
    subprocess.check_call([str(PYTHON), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", "requirements.txt"])
    stamp.write_text(wanted)
try:
    sys.exit(subprocess.call([str(PYTHON), "-m", "app"]))
except KeyboardInterrupt:
    pass
