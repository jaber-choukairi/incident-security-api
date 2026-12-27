"""Block publication when Trivy reports any critical vulnerability."""
import json
import sys
from pathlib import Path

report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
results = report.get("Results")
if not isinstance(results, list) or not report.get("ArtifactName"):
    raise SystemExit("Invalid Trivy report; inspect scanner logs.")
vulnerabilities = [v for result in results for v in (result.get("Vulnerabilities") or [])]
critical = [v for v in vulnerabilities if v.get("Severity") == "CRITICAL"]
print(f"Trivy: {len(vulnerabilities)} findings in selected severities, {len(critical)} critical.")
for v in critical:
    print(v.get("VulnerabilityID"), v.get("PkgName"), v.get("InstalledVersion"), v.get("FixedVersion"))
raise SystemExit(1 if critical else 0)
