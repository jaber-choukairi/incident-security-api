"""Fail on any high-risk ZAP finding or if a valid report was not produced."""
import json
import sys
from pathlib import Path

report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
sites = report.get("site")
if not isinstance(sites, list) or not sites or not all(isinstance(s.get("alerts"), list) for s in sites):
    raise SystemExit("Invalid or empty ZAP site report; inspect scanner logs.")
alerts = [alert for site in sites for alert in site["alerts"]]
high = [alert for alert in alerts if int(alert["riskcode"]) >= 3]
print(f"ZAP report: {len(alerts)} alert types; {len(high)} high risk.")
for alert in high:
    print("HIGH:", alert.get("alert", alert.get("name", "unknown")))
raise SystemExit(1 if high else 0)
