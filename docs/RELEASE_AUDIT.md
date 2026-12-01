# V1 release validation

The release audit on 1 December 2026 reported 33 passing Python tests. All six weekly aggregate forecast series were independently reconciled to the supplied synthetic CSVs and archived evaluation results.

| Data integrity | Result |
| --- | ---: |
| Held-out opportunity-week records | 89,939 |
| Unique opportunities in held-out records | 6,992 |
| Weekly evaluation dates | 60 |
| Duplicate opportunity-date records | 0 |

## Latest simulated snapshot — 25 September 2026

| Metric | Value |
| --- | ---: |
| Sales pipeline | AED 125,392,096.65 |
| Opportunities | 1,438 |
| Realized revenue over the next 60 days | AED 21,390,379.49 |
| Historical-stage forecast | AED 20,739,286.41 |
| Forecast difference (forecast minus actual) | −AED 651,093.08 |
| Pipeline in the same stage for at least 90 days | AED 21,100,567.40 |
| Aged share | 16.8277% |

The archived release audit checked probability bounds, finite nonnegative amounts, dimensional keys, chronological label maturity, and the agreement of weekly and aggregate model metrics. This does not prove the absence of every possible leakage mechanism.

The author subsequently confirmed all six Power BI pages opened, cross-page forecast and date synchronization worked, the comparison retained six models, and data refresh succeeded.

## Limitations

The main dataset is synthetic. The 20 independent simulation experiments and separate Olist recorded-conversion study are archived results; they were not rerun in full for this release. No live-company forecast performance or production deployment is claimed. Aging is an inspection signal, not a loss probability. Overlapping 60-day evaluation windows must not be added together as independent revenue observations.

The full executable source, CSVs and machine-readable audit are pending transfer to this repository.
