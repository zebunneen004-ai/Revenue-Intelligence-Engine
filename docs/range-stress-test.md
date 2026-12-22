# When a revenue range stops covering outcomes

**The 80% planning range covered 83.5% of outcomes in stable simulations and 63.8% in the slowdown scenario.** In 183 of the 188 slowdown misses, actual revenue fell below the lower bound. A manager using that bound as a spending floor would be exposed to shortfalls.

![Coverage in each pair of synthetic sales scenarios](../screenshots/forecast-stress.png)

## What changed?

We compared 20 **new** seed pairs, 53001–53020. Each pair contains a stable simulation and a simulation with a change on 3 April 2026. Each run contains 2,000 synthetic opportunities. This study tests the historical stage benchmark. The previous [10,000-opportunity model comparison](../results/fullscale_replication/10000_deals/per_seed_model_metrics.csv) reports aggregate errors and cannot supply the dated residuals needed here.

The treatment enables the existing [simulator](../src/revenue_engine/simulate.py) with its cycle multiplier of 1.22, conversion multiplier of 0.82 and lower activity logging propensity. The conversion multiplier enters the transition equations on a log scale, so actual wins need not fall by 18%. These effects are bundled. The experiment cannot identify which effect explains the shortfall.

We kept the [train and test dates](../config/scale20k.yaml) fixed and fit stage win rates only on training snapshots in each run. Each Friday, we multiplied current deal amounts by these rates and summed the results. The observed target is the final amount of opportunities won within 60 days among deals open on the forecast date. The error sample includes only forecasts whose 60 days have elapsed. See the [rank rule and scoring definitions](forecast-ranges.md#protocol).

## Outcomes after the change date

Each scenario supplies 20 seeds × 26 weekly dates, with the same calendar cutoff in the stable scenario. The expanding range uses all mature errors. The frozen range always uses the first 12 mature errors.

| Target and history | Stable coverage | Slowdown coverage | Difference in percentage points | Paired 95% bootstrap interval |
|---|---:|---:|---:|---:|
| 80% expanding | 83.46% | 63.85% | −19.62 | −30.19 to −8.65 |
| 80% frozen | 81.73% | 64.04% | −17.69 | −35.38 to +0.38 |
| 90% expanding | 92.12% | 77.69% | −14.42 | −22.12 to −6.73 |
| 90% frozen | 85.19% | 71.73% | −13.46 | −30.77 to +2.69 |

For the expanding 80% range, 15 pairs had lower coverage, four had higher coverage and one tied. Stable coverage itself varied from 57.7% to 100% between seeds, and 7 of 20 stable runs were below 80%. The slowdown scenario averaged **AED 1.75M** of width versus **AED 1.60M** under stable conditions. Even the wider range failed more often.

**The point forecast was the main problem.** After the change it averaged AED 2.18M against AED 1.54M of actual revenue, about 41% too high. In the stable runs over the same dates it averaged AED 2.17M against AED 2.03M, about 7% too high. A stage-rate forecast keeps applying old win rates, so a wider range alone cannot correct it. Mean absolute point error rose from about AED 439k to AED 715k.

| Issued forecasts at the 80% expanding setting | Dates per seed | Stable | Slowdown |
|---|---:|---:|---:|
| Entire outcome window before change | 6 | 77.50% | 80.83% |
| Issued before change, outcome window crosses it | 8 | 78.12% | 79.38% |
| First nine Fridays from change | 9 | 82.78% | 60.56% |
| Remaining Fridays | 17 | 83.82% | 65.59% |

**The delay matters.** A forecast issued on 3 April matures on 2 June. Until then, some earlier windows can contain the changed conditions but no fully post-change forecast can enter calibration. Updating the range did not restore target coverage over the remaining dates. This is a retrospective diagnostic. It assumes a known intervention date and does not detect a live change automatically.

## How much confidence should we put in this?

- The weekly windows share outcomes. We resampled **whole seed pairs** 5,000 times with replacement using random seed 2026, then took the 2.5th and 97.5th empirical percentiles of the mean coverage difference. This preserves within-run dependence. There are 20 pairs, not 520 independent observations.
- Each pair shares a generator seed. The simulator follows one deal's path before generating the next. Different paths consume different random draws, so even records before the cutoff can differ. The two arms represent related simulated worlds, not identical customer histories. Treat contrasts as descriptive stress evidence.
- The intervals reflect variation across these generated worlds only. The study is exploratory, with multiple comparisons and one specified slowdown. Real sales teams can have different processes, shocks and outcome delays. No causal claim or production alert threshold follows.
- For an operational trial, ask a sales manager what a downside miss costs, confirm the definition of won revenue, and assess coverage on untouched, approved data before setting alert or escalation rules.

## Reproduce or challenge the result

From the repository root, use the archived [2,400 weekly totals](../results/range_stress/weekly.csv) to reconstruct all 800 summary rows with the Python standard library.

```powershell
$env:PYTHONPATH = "src"
py -3 scripts/replicate_ranges.py --output build/range-check/by_seed.csv
py -3 -m unittest discover -s tests -p test_range_stress.py
```

For a fresh simulation after installing project dependencies, use new output paths.

```powershell
py -3 scripts/replicate_ranges.py --generate --workers 2 --weekly build/range-run/weekly.csv --output build/range-run/by_seed.csv
```

The published generation used Python 3.12.16, NumPy 2.3.5, pandas 2.2.3 and five workers. The [seed summaries](../results/range_stress/by_seed.csv) report counts, mean error, mean width and mean interval score in integer fils. The `post` row combines `first_9` and `later`. Never sum these three rows. The [tests](../tests/test_range_stress.py) independently check counts using weekly offsets and reject duplicate or incomplete runs. The shipped weekly totals do not include deal histories. A full rebuild reruns simulator and snapshot checks.
