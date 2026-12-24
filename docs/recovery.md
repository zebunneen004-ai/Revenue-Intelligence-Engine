# Forecasting through a sudden stop

**If a manager knows roughly when normal work will resume, the forecast error falls by 45% to 52%. Being two weeks wrong about the date still cuts it by 37% to 46%. This was measured on 60 simulated businesses the method had never seen.**

The [plan](recovery-protocol.md) was published in commit [`a3c606b`](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/commit/a3c606b0d86a30154cd000c9994c99603b3612b3) before those businesses were generated.

## The idea

A [real shutdown](permit-test.md) showed that no forecast can read the recovery date from past data. So the tool asks for it. While the caution is open, it gives one forecast for each date: now, in 2, 4 or 6 weeks, or not within 60 days. Try it with [`revenue-outlook`](outlook.md).

## Results against the pass marks

| Check | Pass mark | Sudden recovery | Gradual recovery | |
|---|---|---:|---:|---|
| Right date, against the flow model | ≤ −25%, interval below zero | −45% (−49% to −40%) | −52% (−56% to −47%) | Pass |
| Two weeks out, against the flow model | ≤ −10%, interval below zero | −37% (−40% to −33%) | −46% (−50% to −43%) | Pass |
| Four weeks out, against the flow model | Below 0%, interval below zero | −23% (−26% to −19%) | −35% (−39% to −31%) | Pass |
| Outcomes inside the range | ≥ 80% | 89% (85% to 92%) | 91% (88% to 94%) | Pass |
| Width, against the flow model's range | ≤ 1.6 times | 1.49 times | 1.50 times | Pass |

Percentages in the first three rows are the change in forecast error, with 95% intervals.

## Error while the caution was open

| | Original | Recent chain | Flow | Right date | Two weeks out | Four weeks out |
|---|---:|---:|---:|---:|---:|---:|
| Sudden recovery | 41.5% | 40.6% | 45.2% | 25.0% | 28.5% | 34.9% |
| Gradual recovery | 56.5% | 49.0% | 48.9% | 23.7% | 26.2% | 31.6% |

- **The flow model alone struggled here too.** After a sudden recovery it was worse than the original forecast, as it was for San Francisco's permits by number from August.
- **The flow model's own 80% range was far too narrow.** It held 58% and 61% of outcomes. The scenario range held 89% and 91%, by being about half as wide again.

## On San Francisco's permits

This is an illustration. The permits prompted the idea, so they cannot test it.

The caution was open on 17 Fridays in 2020. The range held the outcome on 15 of them, both by value and by number. **Early on it was too wide to help much:** on 27 March it ran from 55 to 240 permits, and 26 were issued. That miss was one of the two. The speed is averaged over two weeks, so on the first Friday it still included a partly normal week.

## What this does not show

- **It does not find the date.** The "right date" rows use hindsight to show what a correct date is worth.
- **Part of the gain needs no date at all.** Averaging the five scenarios, with no view on when work resumes, already cuts the error by 22% after a sudden recovery and 35% after a gradual one. Knowing the date adds the rest. This was worked out after the test, so it had no pass mark.
- The closures were simulated by slowing a clock. A real recovery may never return to the old speed. San Francisco's settled at about 80%.
- On a [second real shutdown](new-york-test.md), knowing the true date cut the error by 63% to 72%, but the range held only 75% of outcomes. It missed the first three weeks.

## Reproduce

```bash
python scripts/recovery_study.py evaluate --input results/recovery/weekly.csv
```

To simulate everything again, which takes about a minute, use a new output file:

```bash
python scripts/recovery_study.py generate --first-seed 94001 --runs 60 --output build/recovery.csv
```
