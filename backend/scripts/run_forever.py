"""Runs the backend and restarts it when the developer console asks for a reload.

Start the backend with:   python scripts/run_forever.py
(instead of python app.py). Stop it with Ctrl+C.
"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
RESTART_CODE = 3  # the developer console's Reload service exits with this code


def main():
    try:
        while True:
            env = dict(os.environ, EDU_SUPERVISED="1")
            code = subprocess.call([sys.executable, str(HERE / "app.py")], cwd=str(HERE), env=env)
            if code == RESTART_CODE:
                print("Restarting the backend...", flush=True)
                continue
            return code
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
