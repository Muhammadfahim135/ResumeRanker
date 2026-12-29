"""Runs ResumeRanker on this computer without Docker.

    python dev.py           install what is missing, then start the database, the API and the web app
    python dev.py --demo    the same, and fill an empty installation with sample data first

Needs Python 3.12 or 3.13, and Node 24.15 or later. Everything it installs stays inside this folder.
Press Ctrl+C to stop the API and the web app.
"""

import argparse
import hashlib
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND, FRONTEND = ROOT / "backend", ROOT / "frontend"
WINDOWS = os.name == "nt"
VENV_PYTHON = BACKEND / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
WEB_URL = "http://localhost:5173"
REQUIREMENTS = ("requirements.txt", "requirements-dev.txt", "constraints.txt")


def find_python() -> list[str]:
    """A supported interpreter: this one, or another one that is installed."""
    candidates = [[sys.executable], ["python3.12"], ["python3.13"], ["py", "-3.12"], ["py", "-3.13"]]
    for command in candidates:
        if not shutil.which(command[0]):
            continue
        found = subprocess.run([*command, "-c", "import sys; print(*sys.version_info[:2])"],
                               capture_output=True, text=True)
        if found.stdout.split() in (["3", "12"], ["3", "13"]):
            return command
    sys.exit("Python 3.12 or 3.13 is needed. Install it from https://www.python.org/downloads/ and try again.")


def install() -> None:
    npm = shutil.which("npm")
    if not npm:
        sys.exit("Node 24.15 or later is needed. Install it from https://nodejs.org and try again.")
    # Written after a complete install, so an interrupted or outdated one is finished next time.
    marker = BACKEND / ".venv" / "installed.txt"
    wanted = hashlib.sha256(b"".join((BACKEND / name).read_bytes() for name in REQUIREMENTS)).hexdigest()
    if not marker.exists() or marker.read_text() != wanted:
        print("Installing the Python packages. The first time takes 10 to 20 minutes.", flush=True)
        if not VENV_PYTHON.exists():
            subprocess.run([*find_python(), "-m", "venv", str(BACKEND / ".venv")], check=True)
        subprocess.run([str(VENV_PYTHON), "-m", "pip", "install", "-r", "requirements-dev.txt",
                        "-c", "constraints.txt"], cwd=BACKEND, check=True)
        marker.write_text(wanted)
    if not (FRONTEND / "node_modules" / ".package-lock.json").exists():
        print("Installing the web packages.", flush=True)
        subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=FRONTEND, check=True)
    if not (ROOT / ".env").exists() or not (BACKEND / ".models" / "tessdata").exists():
        manage("setup")
    else:
        manage("db", "start")
        manage("migrate")


def manage(*args: str) -> None:
    subprocess.run([str(VENV_PYTHON), "manage.py", *args], cwd=BACKEND, check=True)


def check_ports() -> None:
    for port, name in ((8000, "API"), (5173, "web app")):
        with socket.socket() as probe:
            probe.settimeout(1)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                sys.exit(f"Port {port} is in use, so the {name} cannot start. Is ResumeRanker already running?")


def wait_for_api(api: subprocess.Popen) -> None:
    while api.poll() is None:
        try:
            urllib.request.urlopen("http://127.0.0.1:8000/api/health", timeout=2)
            return
        except OSError:
            time.sleep(0.5)
    sys.exit("The API stopped while starting. The messages above say why.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="add sample accounts, jobs and resumes")
    args = parser.parse_args()

    check_ports()
    install()
    if args.demo:
        manage("demo")
    api = subprocess.Popen([str(VENV_PYTHON), "-m", "uvicorn", "app.main:app", "--port", "8000"], cwd=BACKEND)
    web = None
    try:
        wait_for_api(api)
        web = subprocess.Popen(["node", "node_modules/vite/bin/vite.js"], cwd=FRONTEND)
        print(f"\nResumeRanker: {WEB_URL}   API documentation: http://localhost:8000/api/docs"
              "\nThe first scoring after a start waits about half a minute for the language models."
              "\nPress Ctrl+C to stop.\n", flush=True)
        while api.poll() is None and web.poll() is None:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping")
    finally:
        for process in filter(None, (web, api)):
            process.terminate()
            process.wait()
    print("The database keeps running. Stop it with: python backend/manage.py db stop")


if __name__ == "__main__":
    main()
