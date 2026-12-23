# Method contest: plan published in advance

This page was committed before the test businesses were generated. Results will be published whichever method wins.

## Question

Scaling a forecast by deal pace [worked in simulation](early-warning.md). That was measured against simple alternatives. Does it survive a comparison with established methods, and is there something better?

## The methods

| Name | How it forecasts the next 60 days |
|---|---|
| Original | Win rate for each stage, from the first training year |
| Rescaled by results | Original, times actual over forecast for the last 8 completed results |
| Refreshed rates | Win rate for each stage, from the last 26 weeks of completed results |
| Multi-state chain | Weekly moves by stage and weeks in stage, learned from all history before monitoring |
| Recent multi-state chain | The same, learned from the last 26 weeks only |
| Pace | Original, times actual over expected deal progress for the last 8 weeks |
| **Flow model** | Multi-state chain, with three live corrections described below |

The chain is a discrete-time survival model with competing risks: each week a deal can move, win, be lost or wait.

The flow model multiplies forward moves and losses by how they are running against history. Old weeks fade by 10% a week, and thin evidence pulls back toward normal. It then multiplies by how much won deals close for, against their value a week earlier. The code is in [`flow_forecast.py`](../src/revenue_engine/flow_forecast.py).

No method sees anything later than the Friday it forecasts from. [Related work](related-work.md) covers where these ideas come from.

## Test

60 new simulated businesses, seeds 93001 to 93060, each under the same seven scenarios as before. Errors count from the week after the change date.

The main score is total error as a share of actual revenue, averaged over six scenarios. **Discounting is left out of it**, because only the flow model watches closing prices and would gain an unfair advantage. It is scored separately.

| Check | Pass mark |
|---|---|
| Flow model against each of the five rivals: pace, refreshed, chain, recent chain, rescaled | Lower main score, with a 95% interval entirely below zero |
| After a large slowdown, against the original | At least 20% less error, interval below zero |
| With discounting, against the original | At least 20% less error, interval below zero |
| Stable businesses, against the original | No more than 2% extra error |

Intervals resample whole businesses 5,000 times. Unlike the [loan test](real-data-protocol.md), a method cannot pass on a point estimate that might be luck.

**If the flow model does not beat pace**, the simpler method stays the recommended one.

## Development

Settings were chosen on the 40 development businesses, seeds 71001 to 71040. Seven versions of the live corrections were compared, along with chains using 13 and 26 recent weeks and refreshed rates using 13 and 26. The 26-week versions of the rivals are used because they did better overall.

On those businesses the flow model's main score was 23.9%, against 24.7% for pace and 25.3% for the recent chain. The lead over pace is small, so this check could fail. Lower development error is expected for a model chosen there.

## Loan data

The methods will also be run on the [real loan log](real-data-test.md). Its second half has already been examined, so that comparison is exploratory and has no pass mark.

## Limits known before the test

- Every method is tested on the same simulator, which moves deals through stages. That suits stage-based models, including the rivals.
- The simulated discount appears in the CRM when the deal closes. If a company does not record closing prices properly, the price check sees nothing.
- Machine learning models that score single deals are not included. An earlier [study](forecasting-study.md) found no consistent gain from a richer model here.
