# Research record

These notes are kept as they were written. Their figures describe the project on that day, not now. Only links and the notice on the release audit have changed.

## What the old names mean

| Name | Meaning |
|---|---|
| MVP, or phase 1 | The first forecasting study on simulated deals, comparing stage rates with richer models |
| Phase 2 and 3 | The same study with fairer updating, 20 independent repeats and a check against the simulator's true chances |
| Phase 4 and 5 | The separate study of Olist seller sign-ups, which is real data |
| Phase 6 | The Power BI report |
| V2 | The Salesforce capture and commercial reports that came next. Notes are in [development](../development/development.md) |

The [forecasting study](../forecasting-study.md) summarises phases 1 to 6. The current app and tests came later and use none of these names.

## Running the old commands

The notes say `python run_phase2.py`. Those five scripts are now in `research/`, so run `python research/run_phase2.py` from the project folder. `results/artifact_manifest.json` also lists the older paths, because it records an earlier release.
