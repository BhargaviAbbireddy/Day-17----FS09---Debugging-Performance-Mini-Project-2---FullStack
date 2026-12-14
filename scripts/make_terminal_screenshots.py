from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from capture_terminal import render_terminal_png

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / ".venv" / "Scripts" / "python.exe")
SHOTS = ROOT / "screenshots"


def run_and_capture(cmd: list[str], title: str, out_name: str, extra_header: str = "") -> str:
    proc = subprocess.run(
        cmd,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = (extra_header + "\n" if extra_header else "") + proc.stdout
    if proc.stderr.strip():
        output += "\n" + proc.stderr.strip()
    render_terminal_png(title, output, SHOTS / out_name)
    return output


def main() -> None:
    run_and_capture(
        [PY, "-m", "pytest", "-v", "backend/tests", "--cov=app", "--cov-report=term-missing"],
        "Day 17 | pytest --cov=app",
        "term_pytest_cov.png",
        "$ python -m pytest -v backend/tests --cov=app --cov-report=term-missing",
    )
    run_and_capture(
        [PY, "scripts/eval_retrieval.py"],
        "Day 17 | 10-query retrieval eval",
        "term_eval_10q.png",
        "$ python scripts/eval_retrieval.py",
    )
    run_and_capture(
        [PY, "scripts/profile_performance.py"],
        "Day 17 | async & N+1 profiling",
        "term_profile_perf.png",
        "$ python scripts/profile_performance.py",
    )
    run_and_capture(
        [PY, "scripts/debug_session.py"],
        "Day 17 | VS Code conditional breakpoint trace",
        "term_debug_vscode.png",
        "$ python scripts/debug_session.py",
    )

    # Also format real CDP trace JSON into a clean DevTools Protocol terminal capture if present
    cdp_bug_path = ROOT / "scripts" / "cdp_bug_trace.json"
    if cdp_bug_path.exists():
        data = json.loads(cdp_bug_path.read_text(encoding="utf-8"))
        lines = [
            "$ Chrome DevTools Protocol (Debugger + Network) live capture",
            "--- Debugger.paused (Breakpoints / Call Stack / Scope) ---",
            json.dumps(data.get("pausedData"), indent=2),
            "--- Network.responseReceived (Failed Request) ---",
            json.dumps([r for r in data.get("networkLog", []) if r.get("status", 0) >= 400], indent=2),
        ]
        render_terminal_png(
            "Day 17 | Chrome DevTools CDP trace (422 bug)",
            "\n".join(lines),
            SHOTS / "term_cdp_devtools.png",
        )
    print("Generated terminal screenshots in screenshots/.")


if __name__ == "__main__":
    main()
