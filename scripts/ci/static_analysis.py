"""Run the repository's Semgrep rules and print only paths, lines and rule IDs."""

import json
import subprocess

scan = subprocess.run([
    "pysemgrep", "scan", "--config", ".github/semgrep.yml", "--metrics=off", "--disable-version-check",
    "--disable-nosem", "--no-git-ignore", "--strict", "--error", "--quiet", "--json",
    "backend/app", "frontend/app", "frontend/components", "frontend/middleware.ts",
], capture_output=True, text=True, encoding="utf-8", check=False)
try:
    report = json.loads(scan.stdout)
except ValueError:
    raise SystemExit("Semgrep failed to produce a report. Run the same rule set locally to diagnose.") from None
for finding in report.get("results", []):
    print(f"{finding['path']}:{finding['start']['line']} {finding['check_id']}")
if report.get("errors"):
    print("Semgrep reported a scan or configuration error.")
files = report.get("paths", {}).get("scanned", [])
if not files:
    raise SystemExit("Semgrep did not scan application files.")
print(f"Semgrep scanned {len(files)} files and reported {len(report.get('results', []))} findings.")
raise SystemExit(scan.returncode or int(bool(report.get("errors"))))
