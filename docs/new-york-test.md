# A second real shutdown: the warning worked, the range did not

**When New York closed its building sites in March 2020, the warning opened within a week, with no false alarm in 2019. Given the reopening date, the forecast had 63% to 72% less error than the flow model. The range meant to cover every date failed: it held 9 of 12 outcomes, and the mark was 80%.**

The [plan](new-york-protocol.md) and pass marks were published in commit [`a29b101`](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/commit/a29b101af4a634b1f2d570ba07700cda5d1ce319) before the data was downloaded. Three changes to how the file is read were published in [`bae573a`](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/commit/bae573af5248d80692e4f12b1ec86d1280cc5f57) before any 2019 or 2020 result was computed. The test was run once.

![Permits issued against forecasts with and without the reopening date](../screenshots/new-york-shutdown.png)

## Results against the pass marks

| Check | Pass mark | By value | By number | |
|---|---|---:|---:|---|
| Was there a slowdown? | 80% of normal speed or less | | 51% | Yes |
| Warning, 2020 | Opens by 22 May | | 3 April | Pass |
| Warning, 2019 | At most one | | None | Pass |
| **Range across recovery dates** | Holds 80% of outcomes, on both | 75% | 75% | **Fail** |
| **True reopening date, against the flow model** | At least 20% less error, on both | 63% less | 72% less | Pass |

The date check covers 10 Fridays and the range check 12. They overlap, so they are closer to one or two separate tests than to ten. No interval is given for that reason.

## Error for each method

| | Original | Flow model | Given the true date |
|---|---:|---:|---:|
| Under a caution before 8 June, by value | 53.4% | 47.1% | 17.3% |
| Under a caution before 8 June, by number | 63.1% | 47.6% | 13.5% |
| All 40 Fridays, by value | 22.2% | 24.6% | |
| All 40 Fridays, by number | 22.8% | 21.1% | |
| 2019, by value | 4.8% | 4.1% | |
| 2019, by number | 4.0% | 4.4% | |

**With no date, the flow model was no better than the original overall.** It lost by value and won slightly by number. [San Francisco](permit-test.md) also showed that one corrected number is not enough after a sudden stop.

The [correction for forecasts that lean one way](robustness-protocol.md) never switched on, because past forecasts were less than 10% off. This test says nothing about it.

## Why the range failed

**This section was written after seeing the results.** It explains them and is not evidence for a fix.

All three misses were on the first three Fridays, 3 to 17 April, and all were too high. On 3 April the lowest end was 1,344 permits, and 493 were issued.

| Speed against normal | Filed | With an examiner | Approved, waiting for a permit |
|---|---:|---:|---:|
| 27 March to 17 April | 72% | 63% | **16%** |
| 24 April to 5 June | 83% | 73% | **21%** |
| 12 June to 31 July | 88% | 91% | 124% |

Examiners kept working. The last step, the one that counts as a win, almost stopped. The model measures one speed for all stages, so it saw about half speed and expected far too many wins.

A sales team could see the same thing if reps keep running demos while customers stop signing. **Measuring speed stage by stage was the obvious next idea. It was tried and [rejected](stage-speed.md):** it repaired this range and made others worse. The app now says when the last stage has almost stopped, shows each stage's speed beside the forecast, and warns that this range can miss low in the first weeks of a sudden stop.

## What this does not show

- Permits are not sales, and everyone knew the sites had closed.
- The true date uses hindsight. Nobody knew it in March or April.
- The file shows applications as they stand today, not as they were recorded.
- Many new applications moved to a newer city system that this file leaves out.
- The plan and the test came from the same person within the hour. Nobody else checked the plan.

## Check it

Every actual figure and every percentage in the first table was recomputed with separately written code and matched. The weekly totals are in `results/new_york/`.

```bash
python scripts/new_york_test.py evaluate --weekly results/new_york/weekly.csv
```

The stage speeds come from `python scripts/new_york_review.py stages --jobs new-york.csv`.

To start from the city's file, download it from the link that `python scripts/new_york_test.py link` prints. It is updated regularly, so a new copy can differ slightly from the one used here (24 December 2026, 705,993 rows, md5 `e29be91ff4126e4ddff2f68c3fd51f53`).
