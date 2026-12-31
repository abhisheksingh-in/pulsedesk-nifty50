"""Start with an existing installation, or install requirements into a private venv."""
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BASE = Path(os.getenv("LOCALAPPDATA", Path.home())) / "PulseDesk"
ENV = BASE / f"env-{sys.version_info.major}{sys.version_info.minor}"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
CORE = ["numpy>=1.24,<3", "pandas>=2.1,<4", "matplotlib>=3.8,<4"]


def ready(exe, demo):
    if not Path(exe).is_file():
        return False
    check = ("import tkinter, sqlite3, numpy, pandas, matplotlib; "
             "from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg; "
             "from packaging.version import Version as V; "
             "assert V(pandas.__version__)>=V('2.1') and V(matplotlib.__version__)>=V('3.8')")
    if not demo:
        check += "; import yfinance; assert V('0.2.66')<=V(yfinance.__version__)<V('2')"
    return subprocess.run([str(exe), "-c", check], cwd=HERE, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0


def launch(argv):
    if sys.version_info < (3, 10):
        print("Python 3.10 or later is required. Python 3.11-3.13 is recommended.")
        return 1
    print("PulseDesk  |  Checking Python and chart libraries ...", flush=True)
    demo = "--demo" in argv
    candidates = (PYTHON, Path(sys.executable))
    exe = next((p for p in candidates if ready(p, demo)), None)
    if not exe:
        print(f"Installing missing packages in {ENV}. Your base Python is unchanged.", flush=True)
        try:
            if not PYTHON.is_file():
                subprocess.check_call([sys.executable, "-m", "venv", "--system-site-packages", str(ENV)])
            packages = CORE if demo else ["-r", str(HERE / "requirements.txt")]
            subprocess.check_call([str(PYTHON), "-m", "pip", "install", "--disable-pip-version-check",
                                   *packages], cwd=HERE)
            if not ready(PYTHON, demo):
                raise RuntimeError("Could not import the new packages.")
            exe = PYTHON
        except (subprocess.CalledProcessError, RuntimeError, OSError) as exc:
            print(f"Setup failed: {exc}")
            exe = next((p for p in candidates if ready(p, True)), None)
            if not exe:
                return 1
            print("Online quotes unavailable. Opening the simulated demo.", flush=True)
            if not demo:
                argv = [*argv, "--demo"]
    return subprocess.call([str(exe), str(HERE / "app.py"), *argv], cwd=HERE)


if __name__ == "__main__":
    raise SystemExit(launch(sys.argv[1:]))
