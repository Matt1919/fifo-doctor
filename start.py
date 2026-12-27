"""Check local dependencies before opening the user's workbench."""
import runpy
import shutil
import sys
from lab.common import ROOT
if sys.version_info<(3,11):
    raise SystemExit("Python 3.11+ required")
for name in ("iverilog","vvp","yosys","verilator_bin"):
    if not (shutil.which(name) or name=="verilator_bin" and shutil.which("verilator")):
        raise SystemExit("Missing "+name+" - see README.md and set PHASE_TOOLS.")
try:
    import requests
except ImportError:
    raise SystemExit("Install requests: python -m pip install requests")
from agent import available
print("FIFO Doctor   |   "+("Qwen 7B ready" if available() else "Rules only, see README.md"))
if "--check" not in sys.argv:
    sys.argv=["server.py","--port","0","--open"]
    runpy.run_path(str(ROOT/"server.py"),run_name="__main__")
