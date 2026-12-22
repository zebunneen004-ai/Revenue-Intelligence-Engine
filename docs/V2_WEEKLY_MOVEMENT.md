# Weekly pipeline movement

Run from the repository root:

```powershell
$env:PYTHONPATH = "src"
py -3 -m revenue_engine.weekly_movement --demo
```

The standalone fictional example exercises all seven movement categories.
Its dates and records are illustrative, not historical Salesforce captures.
It stores its output separately in ignored build/movement_demo. It neither
uses credentials nor changes Salesforce.

For actual captures, pass --previous and --current with two completed
snapshot folder paths from the same developer organization and matching
scope/currency. The date must increase; same-day captures are not a
weekly comparison. The loader verifies file hashes and reconciles manifest
counts and totals. It cannot independently verify that both captures came
from the same organization or that record visibility remained unchanged.
A missing record is flagged for review rather than categorized as a loss.
The report measures movements of open pipeline, not revenue recognized.
