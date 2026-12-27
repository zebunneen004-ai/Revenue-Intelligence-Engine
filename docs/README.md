# Documentation

## Use it

- [The app: five screens on one set of deals](app.md)
- [Compare two CRM exports in the older single-page tool](browser-tool.md)
- [Run the forecast on your own CRM history](outlook.md)
- [Test it on your own pipeline](try-your-data.md)
- [Try it with four people: a planned trial](pilot.md). Not run yet
- [How to run a weekly pipeline review](pipeline-review.md)
- [Is your team big enough for the alarm?](detection-limits.md)

## The evidence

- [Every test, every limit and the main decisions, on one page](evidence.md)
- [How reliable was the 60-day forecast?](forecast-ranges.md)
- [When a revenue range stops covering outcomes](range-stress-test.md)
- [Forecasting study and Power BI report](forecasting-study.md)
- [Catching a failing forecast early](early-warning.md)
- [Watching large deals on their own](large-deals.md)
- [Which forecasting method holds up best?](method-contest.md)
- [What happened on real loan data](real-data-test.md)
- [A real shutdown: what the flow model could and could not do](permit-test.md)
- [A second real shutdown: New York](new-york-test.md)
- [When only signing stops](stage-speed.md)
- [200 different businesses: the correction passed](robustness-test.md)
- [Forecasting through a sudden stop](recovery.md)
- [The maths: what a slowdown does to a 60-day forecast](slowdown-theory.md)
- [Has this been done before?](related-work.md)

## Plans published before each test

Each results page links to the commit that published its plan. The commit history was rewritten on 24 December 2026 to change names in old files and commit details. Commit IDs changed, and these links were updated. The plans, results, dates and order did not change. GitHub does not vouch for any of that, so treat the dates as the author's own record.

- [Different businesses](robustness-protocol.md)
- [Early warning](early-warning-protocol.md)
- [Large deals](large-deals-protocol.md)
- [Loan data](real-data-protocol.md)
- [Method contest](method-contest-protocol.md)
- [New York's shutdown](new-york-protocol.md)
- [Real shutdown](permit-protocol.md)
- [Recovery scenarios](recovery-protocol.md)

## Reference

- [Data dictionary](data_dictionary.md)
- [Simulator design](simulator_design.md)
- [Data sources and licences](DATA_SOURCES_AND_LICENSES.md)
- [Power BI Desktop setup](DESKTOP_RELEASE.md)

## Research record

[Start here](history/README.md): what each dated note is, and what "MVP", "phase" and "V2" mean.

- [Phase 1 findings](history/mvp_findings.md), [phase 2](history/phase2_validation.md), [phase 3](history/phase3_validation.md), [phase 4 checkpoint](history/phase4_checkpoint.md), [phase 4 real data](history/phase4_real_validation.md), [phase 5 real data](history/phase5_real_validation.md)
- [Scale validation](history/scale_validation.md), [full-state oracle](history/true_oracle_design.md), [checkpoint history](history/research_checkpoint_history.md)
- [Release audit](history/RELEASE_AUDIT.md), [tested environment](history/tested_environment.md)

## Development notes: Salesforce capture and commercial reports

- [Advanced commercial capture](development/advanced-commercial.md)
- [Advanced dashboard milestone](development/advanced-dashboard.md)
- [Local commercial dashboard (V2)](development/commercial-dashboard.md)
- [V2 product positioning and review queue](development/commercial-risk.md)
- [Commercial snapshot (V2)](development/commercial-snapshot.md)
- [V2 — Commercial Intelligence (development)](development/development.md)
- [Enriched synthetic batch (V2)](development/enriched-seed.md)
- [Executive interface redesign requirements](development/executive-design-requirements.md)
- [Executive insights (V2)](development/executive-insights.md)
- [V2 lead conversion analytical foundation](development/lead-analytics.md)
- [Historical leadership briefing](development/leadership-brief.md)
- [Offline management brief (V2)](development/management-brief.md)
- [Salesforce developer connection — initial V2 smoke test](development/salesforce-connection.md)
- [V2 synthetic snapshot export](development/snapshot-export.md)
- [V2 synthetic Salesforce seed (development)](development/synthetic-seed.md)
- [Weekly pipeline movement](development/weekly-movement.md)

## Development notes: experimental assistant

Optional code in `src/revenue_engine/assistant/`. No report depends on it.

- [Local AI evaluation — initial development benchmark](assistant/ai-benchmark.md)
- [Optional AI query interpretation (synthetic development only)](assistant/ai-query-router.md)
- [Experimental AI tool selection](assistant/ai-tool-planner.md)
- [Commercial analyst interface — first redesign increment](assistant/analyst-design.md)
- [Local Revenue Analyst workspace](assistant/analyst-workspace.md)
- [Forecast-category comparison acceptance checkpoint](assistant/business-acceptance.md)
- [Composite analytical plans](assistant/composite-plan.md)
- [Bounded conversational follow-ups](assistant/conversation-scope.md)
- [Country ranking (first increment)](assistant/country-ranking.md)
- [Grounded query tools](assistant/grounded-query.md)
- [Historical analyst integration](assistant/historical-analyst.md)
- [Local AI mode (no paid API required)](assistant/local-ai.md)
- [Management-ready comparison explanations](assistant/management-summaries.md)
- [Multi-query analyst (experimental)](assistant/multi-query.md)
- [Local AI tool selection benchmark](assistant/tool-benchmark.md)

## What is in each folder

| Folder | Contents |
|---|---|
| `src/revenue_engine/` | The app, forecasting engine, simulator and read-only Salesforce capture |
| `tests/` | Automated checks, including many of the published figures |
| `scripts/` | The published tests, the practice cases and the release check |
| `research/` | Runners for the earlier forecasting study |
| `results/` | Archived outputs behind the published numbers |
| `powerbi/` | An earlier six-page Power BI report from the [forecasting study](forecasting-study.md) |
| `docs/` | Guides, studies, test plans and the research record |
