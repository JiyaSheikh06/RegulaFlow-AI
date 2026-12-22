"""Runs every test suite and saves a report.

  python -m scripts.run_all_tests              offline checks, security and deployment checks
  python -m scripts.run_all_tests --with-live  also runs the live checks (real Groq, takes several minutes)
"""
import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SUITES = [
    ("Knowledge base and RAG", "scripts.test_rag", []),
    ("User isolation (Phase 1)", "scripts.test_isolation", []),
    ("Business profile (Phase 2)", "scripts.test_business_profile", []),
    ("Requirement discovery (Phase 4)", "scripts.test_requirements", []),
    ("Documents (Phase 5)", "scripts.test_documents", []),
    ("Planning (Phase 6)", "scripts.test_planning", []),
    ("Dashboard and assistant (Phase 7)", "scripts.test_phase7", []),
    ("System (Phase 8)", "scripts.test_system", []),
    ("Security", "scripts.check_security", []),
    ("Deployment readiness", "scripts.check_deployment", []),
]
LIVE = [
    ("Requirement discovery (live)", "scripts.test_requirements", ["--live"]),
    ("Documents (live)", "scripts.test_documents", ["--live"]),
    ("Planning (live)", "scripts.test_planning", ["--live"]),
    ("Assistant (live)", "scripts.test_phase7", ["--live"]),
    ("System (live)", "scripts.test_system", ["--live"]),
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--with-live", action="store_true")
    args = parser.parse_args()
    suites = SUITES + (LIVE if args.with_live else [])
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    lines, report, failed = [], [], False

    for label, module, extra in suites:
        print(f"Running {label} ...", flush=True)
        try:
            run = subprocess.run([sys.executable, "-m", module, *extra], capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", env=env, timeout=1200)
            output, code = run.stdout + run.stderr, run.returncode
        except subprocess.TimeoutExpired:
            output, code = "TIMED OUT", 1
        rows = output.splitlines()
        count = lambda prefix: sum(1 for r in rows if r.startswith(prefix))
        passed, failures, skipped, warned = count("PASS:"), count("FAIL:"), count("SKIP:"), count("WARN:")
        verdict = "OK" if code == 0 else "FAILED"
        failed = failed or code != 0
        lines.append(f"{verdict:7} {label:36} pass {passed:3}  fail {failures:2}  skip {skipped:2}  warn {warned:2}")
        report.append(f"===== {label} ({module} {' '.join(extra)}) exit code {code}\n{output}")
        for row in rows:
            if row.startswith("FAIL:") or (code != 0 and "Traceback" in row):
                print("   " + row)

    summary = "\n".join(lines)
    print("\n" + summary)
    folder = Path("data/test_reports")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"test_report_{datetime.now():%Y%m%d_%H%M}.txt"
    path.write_text(summary + "\n\n" + "\n\n".join(report), encoding="utf-8")
    print(f"\nFull report saved to {path}")
    print("Some checks need a database, a Groq key or a knowledge base and show SKIP when those are missing.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()