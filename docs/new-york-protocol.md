# A second real shutdown: plan published in advance

**Status: planned, not run.** This page and the code were committed before the data was downloaded. The result will be published whichever way it goes.

## Question

[San Francisco's shutdown](permit-test.md) showed that one corrected number fails after a sudden stop. That led to [one forecast for each recovery date](recovery.md), which has only been tested in simulation. Do the warning and those forecasts hold up on a real shutdown they have never seen?

## Data

New York City's [building job applications](https://data.cityofnewyork.us/d/ic3t-wcy2), filed from 2015 to 2020. The city [suspended all non-essential construction](https://www.nyc.gov/assets/buildings/newsletters/DOB_BN_033020.html) in the last days of March 2020 and [reopened on 8 June](https://www.nyc.gov/site/buildings/dob/pr-restart-phase-1.page). This is not B2B sales. It is a real queue where each case has a value, waits, moves through stages and ends.

| Sales idea | In the city's data |
|---|---|
| Deal | An application that a city examiner reviews. Self-certified plans are left out |
| Stages | Filed, with an examiner, approved |
| Won | Fully permitted |
| Lost | Withdrawn, or not permitted within two years |
| Value | Initial cost, capped at $1 million. Many applications show $0 and count for nothing by value |

The download holds 14 columns, with no names or addresses.

## Test

Forecasts cover 60 days. Methods and settings are the published ones, and nothing is tuned here.

| Period | Learned from | Scored |
|---|---|---|
| Shutdown | 2018 and 2019 | 40 Fridays, 27 March to 25 December 2020 |
| Steady | 2017 and 2018 | 52 Fridays, 4 January to 27 December 2019 |

Error is the total gap between forecast and actual, as a share of what was permitted. It is measured by value and by number.

| Check | Pass mark |
|---|---|
| Was there a slowdown? | Forward moves at 80% of normal or less, over the 8 Fridays from 3 April. If not, this is not a shutdown test |
| Warning, 2020 | A caution opens between 27 March and 22 May |
| Warning, 2019 | No more than one caution opens |
| **Range across recovery dates**, on Fridays under a caution | Holds the outcome at least 80% of the time, by value and by number |
| **The forecast for the true reopening date**, on Fridays under a caution before 8 June | At least 20% less error than the flow model, by value and by number |

**Reported without a pass mark:** the original and flow forecasts, and the [correction for forecasts that lean one way](robustness-protocol.md).

## What I expect

- The flow model alone will probably lose to the original after the reopening, as it did in San Francisco.
- The slowdown check could fail. Building sites closed, but the city may have kept approving plans.

## What it cannot show

- One city and one shock. About a dozen Fridays fall before the reopening, and they overlap, so they are closer to one or two separate tests. No interval is given for that reason.
- The true date uses hindsight. Nobody knew it in March.
- The file shows applications as they stand today.
- New York was moving applications to a newer system that this file leaves out, so it shrinks every year.

## Known before the test

These are the only things looked at. They came from the city's site, before any download.

- The names of the columns, and ten single records.
- Applications for each filing year, with how many were ever approved and permitted. They fall from 139,581 in 2017 to 75,259 in 2020.

The code was tried on invented applications with a known shutdown.

## Before the test

1. Check the code on 2017 and 2018, with every later date hidden. Real files hold surprises, so this may change how the file is read.
2. Commit any change here with its reason.
3. Run the test once. After that nothing changes.

```bash
python scripts/new_york_test.py link
python scripts/new_york_test.py practice --jobs new-york.csv
python scripts/new_york_test.py test --jobs new-york.csv --weekly results/new_york/weekly.csv
```
