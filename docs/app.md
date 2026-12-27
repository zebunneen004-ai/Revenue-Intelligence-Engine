# The app

One page, five screens, one set of deals. It answers the questions a weekly pipeline meeting starts with: what changed, why, what to expect, and what to do about it.

[Open the live demo](https://zebunneen004-ai.github.io/Revenue-Intelligence-Engine/), or build it yourself:

```bash
revenue-app --demo --output build/app.html
```

![The overview screen](../screenshots/app.png)

| Screen | What it answers |
|---|---|
| **Overview** | What changed, the forecast, how many deals need checking, and the three largest |
| **What moved** | Every cause of the change, by market, by owner and deal by deal |
| **Forecast** | How fast deals are moving, the next 60 days, and how good past forecasts were |
| **Deals to check** | Which deals need attention, and exactly why. There is no hidden score |
| **Data quality** | What is missing or doubtful, what was not checked, and how the files were read |

- **Pipeline numbers with a dotted underline open the deals that add up to them.**
- The market and owner filters apply to every screen and are kept in the address, so the back button works. The address holds their place in the menu, never a name.
- When a pipeline total has one main cause, and one deal is at least half of it, the opening sentence names that deal.
- When the largest fifth of deals slow down and the rest do not, the first screen [says so](large-deals.md).
- When forecasts over the earlier history were at least 10% too high or too low in total, later ones are [scaled to fit](robustness-test.md), and the Forecast screen says by how much.
- When recent forecasts still ran at least 10% too high or too low in total, the first screen says so.
- The urgent list says how many of its deals were already urgent in the earlier export, so a review can see whether it is repeating itself. A deal that leaves the list has stopped meeting the rule. That does not prove its problem was solved.
- **Get the briefing** makes a one-page summary to print, save as PDF or save as a file.

## With your own data

What you see depends on what you have.

| You have | You get |
|---|---|
| Two CRM exports, taken on different days | Everything except the forecast |
| The same, plus at least 74 weeks of stage history | Everything |

**Two exports.** Open the page and choose **Use your own exports**. Include won and lost deals, one row per deal.

| Column | Needed? | Without it |
|---|---|---|
| Deal ID, amount, stage, close date | Yes | Nothing is shown |
| Owner | Optional | Deals are not split by owner |
| Probability | Optional | Weighted totals are withheld |
| Market, forecast category, next step, deal name, days in stage, last activity, currency | Optional | The related checks are marked **Not checked** |

**A blank close date or amount does not stop the page.** Those deals are listed under Data quality. If an amount is blank in only one export, every screen says so, the change is kept apart from real changes in size, and the headline covers only the amounts that are known. A typed zero is a zero, and has its own check. Title lines above the headings and totals below them, as in a formatted Salesforce report, are skipped and counted. If the file mixes several pipelines, every screen says so.

Common headings from Salesforce, HubSpot and Pipedrive are matched by name, along with some from Zoho and Dynamics. Check the matches. If a required column is not found, the choices open by themselves. Without a deal ID, deals are matched by name, and Data quality says so. It also lists how every stage name was read, and anything skipped in the stage history. The short and long forms of a Salesforce ID are matched as one deal.

Currencies: AED, SAR, QAR, KWD, BHD, OMR, USD, EUR, GBP and INR, one at a time. Amounts are held to two decimals. If a third decimal had to be rounded, the page says so. That matters for KWD, BHD and OMR, which have three: totals there are exact only to the second decimal.

**With the forecast.** The forecasting engine is the tested Python one, so this takes a command:

```bash
revenue-app --previous last-week.csv --current this-week.csv --dates 2026-12-11 2026-12-18 \
  --history stage-history.csv --stages "Discovery,Demo,Proposal,Negotiation" \
  --output build/app.html
```

A market column in the history adds a forecast for each market. [What the history file needs](outlook.md#what-it-needs)

**Unused columns are left out.** The saved page keeps the values of columns the app reads and blanks the rest, such as phone numbers or notes. The command lists what it left out. Add `--keep "Heading"` to include one, for example if your market column has an unusual name.

## When it refuses to answer

- **Too few deals.** A market where fewer than 10 deals a week are expected to move forward gets no forecast. [Why 10](detection-limits.md)
- **Different deals.** The forecast comes from the history and the pipeline from the exports. They are matched by deal ID, then stage and amount, as of the day of the later export. Any difference is stated on every screen. Above 10% of the deals or of their value, the forecast is not shown. Ten percent is a choice, not a tested value. In the demo, a history one week out of date differs by 17%.
- **No wins.** If the history has no won deals, there is nothing to learn from, and the command says to check the stage names.
- **One owner.** There is never a forecast for a single person.
- **Caution open.** There is a forecast for each [recovery date](recovery.md), not one number. Choosing a date gives a range, because a what-if is not a promise.
- **Stages updated in batches.** If most stage changes fall on a few dates, deal speed cannot be measured, so there is no forecast. [Why](outlook.md#what-it-needs)
- **An unclear stage name.** "Closed" could be won or lost, and "No longer won" is not a win. The page asks. Names it reads as open are listed if every deal in them is at 0% or 100%.
- **An amount such as 50.000.** That is fifty in some countries and fifty thousand in others, so it asks, unless another amount in the files shows what the dot means.
- **Files that do not match.** If more than half of the earlier deals are missing from the later export, every screen says so.
- **Subtotals between deals.** They would be counted twice, so it asks for the details only.
- **Mixed currencies**, unreadable amounts or dates, and two different rows for one deal stop the page with a reason. It asks when a date could be read two ways, or when it cannot tell whether a probability of 0.5 means 50% or 0.5%. When every value is a fraction and the heading does not say percent, it reads 0.5 as 50% and says so.
- **A total that does not match its deals.** The page shows an error and no numbers.

## Your data

Files are read inside the browser tab. The page's security policy blocks every outgoing request, and it works offline. A page built with the command contains your deals, and so do the CSV downloads and the briefing, so treat them like the exports. Follow your employer's rules before using real CRM data.

## Is the arithmetic right?

- For all 140 combinations of market and owner in the demo, tests recalculate every total, cause, flag and missing-data count with separate Python code and exact fractions.
- The opening sentence names the largest cause of the change. Tests check that, and the deal it names, in the same 140 views and on 600 random portfolios.
- The count of urgent deals that were already urgent is checked in the same 140 views.
- In a real browser, tests click the totals and changes on the screens under five filters and check that the deals behind each add up to it.
- The forecast and the exports in the demo describe the same open deals, one by one and to the last fils. If yours do not, every screen says so.
- 10,000 deals open in about half a second on the machine used for testing.

## What it does not show

The demo business, its deals and its slowdown are invented. Its story is not scripted: the sentences are written from the calculated numbers. The demo is one random draw. Its past forecasts missed by 9%. In 16 other draws the middle value was 11%, and two missed by more than 20%. The app has not been used on real CRM exports or by a real sales team yet.

## Where the parts are

| Part | File |
|---|---|
| File reading and exact pipeline arithmetic | `src/revenue_engine/web/csv_review.js` |
| Views, flags, checks and the opening sentence | `src/revenue_engine/web/app/core.js` |
| Screens | `src/revenue_engine/web/app/ui.js` |
| Forecasts and the command | `src/revenue_engine/app.py`, `outlook.py`, `flow_forecast.py` |
| The demo business | `scripts/make_app_demo.py` |
