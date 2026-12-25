# Run the forecast on your own CRM history

One command reads your CRM's stage history and writes a one-page report. It shows how fast deals are moving, whether the caution is open, and the revenue forecast for the next 60 days.

```bash
revenue-outlook --demo --output build/outlook
```

Open `build/outlook/outlook.html`. The example is a simulated business whose deals have just slowed down.

![The outlook report during a slowdown](../screenshots/outlook.png)

## With your own data

You need a CSV with **one row for every stage or amount change**. CRMs usually offer this as a history report, such as Salesforce's Opportunity History. It needs four columns:

| Column | Names it recognises |
|---|---|
| Deal ID | Opportunity ID, Deal ID, Record ID, ID |
| Stage after the change | To Stage, Stage, Deal Stage, New Value |
| Date of the change | Last Modified, Last Modified Date, Date, Edit Date |
| Amount at that time | Amount, Deal Amount, Value, To Amount |

**The order of the rows does not matter.** If a deal changes twice in one day, the time decides. Without times on that day, the app works out whether the file runs oldest or newest first.

**HubSpot** exports one row per deal instead, with a **Date entered** column for each stage. That works too. It has two gaps, because HubSpot's export keeps only one date per stage and only the latest amount:

- A deal that went back to an earlier stage loses its first visit.
- Past forecasts use the final amounts, so they look better than they would have at the time. The report says so.

```bash
revenue-outlook --history stage-history.csv \
  --stages "Discovery,Demo+Trial,Proposal,Negotiation" \
  --won "Closed Won" --lost "Closed Lost" \
  --date-order dmy --currency AED --output build/my-outlook
```

- **`--stages`** lists your open stages in order, at most four. Join extra ones with `+` to treat them as one stage.
- **`--date-order`** is needed only for dates such as 03/04/2026. Forms such as 30-Dec-26 and 30/12/26 are read without it.
- **`--decimal dot`** or **`--decimal comma`** is needed only when every amount looks like 50.000, which could be fifty or fifty thousand.
- **`--columns id="Deal Ref" date="Changed"`** names columns it does not recognise.
- **`--as-of 2026-11-27`** reports for an earlier Friday, using only what was known then. Without it, the report is for the last Friday the file covers.

## What it needs

- **The day each stage really changed.** If a team updates its stages once a month, three weeks in four look like a standstill and the fourth like a rush. Speed cannot be read from that. So when more than 60% of a year's stage changes fall in a quarter of the weeks, there is no forecast and no caution. In the demo that share is 29%, and with month-end updates it is 100%. Scattered late updates are not caught, and they look like a slowdown.
- **At least 74 weeks of history.** The first 8 let the pipeline fill, at least 40 define normal, and the last 26 are checked against it.
- **Every deal that changed in that time, whenever it was created.** Filtering the report by created date leaves out the older deals, and normal then looks faster than it is. In a quick check on 8 steady simulated businesses, that filter raised false cautions from 0.5 to 1.1 per half-year. To repeat it, run `python scripts/history_cut_check.py`.
- **Enough deals.** With fewer than about 10 expected to move forward each week, only a severe slowdown would show, so no report is made. The app uses the same rule. [Is your team big enough?](detection-limits.md)
- **Stages updated when things happen.** If reps update the CRM once a month, that looks like a slowdown.

## What it does with the forecast

- **No caution:** one forecast from the [flow model](method-contest.md), with a planning range wide enough to have held at least 8 in 10 of its own recent forecasts. That is not an 80% chance for the next one.
- **Scaled to its own past results:** the report adds up the forecasts from the earlier part of the history and the revenue that followed. If they were at least 10% apart, every forecast is multiplied by the difference, and the report says by how much. On [200 different simulated businesses](robustness-test.md) that cut the error by 20%.
- **Steady discounts:** if won deals close at least 5% below or above the amount recorded the week before, the report says so. The scaling takes off a large steady discount. When the total gap is under 10%, it is only named.
- **Caution open:** one forecast for each [recovery date](recovery.md). A single number would hide the main question.

## Your data

It runs on your computer and makes no network calls. The report and the JSON file beside it hold totals and stage names, with no deal names or IDs. Follow your employer's rules before using real CRM data.

## Is it the method that was tested?

Yes. A test sends one of the study's businesses through a CSV file and this command's own code. All 60 weekly forecasts, every scenario and the state of the caution match the [published study](recovery.md) to the nearest dirham.

A lost deal that is reopened counts as a new deal from that day, so a later win is not missed. Any change after a win is ignored and counted.

It has been run on simulated data only. To test it on yours, see [this page](try-your-data.md). If a real export fails, an issue with the column names and a made-up row would help.
