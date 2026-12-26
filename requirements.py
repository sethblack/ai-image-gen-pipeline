"""Install the renderer's pinned dependencies into the current Python environment."""

import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    pins = Path(__file__).resolve().with_name("requirements.txt")
    subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(pins)], check=True)
