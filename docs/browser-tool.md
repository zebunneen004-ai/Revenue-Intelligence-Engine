# The older comparison tool

The [app](app.md) now does this and more, with the same file reader. This page stays because the published example review was made with it.

[`docs/compare.html`](compare.html) is a single page that compares two exports of the same CRM report and shows which deals moved the weighted pipeline. Right-click [this link](https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/main/docs/compare.html) and choose **Save link as**. Open the saved file in a browser and choose **Try it with sample exports**.

## What you need

Two CSV exports of the same report, taken on different dates, with one row per deal. Include won and lost deals. If the report hides them, a win looks like a deal that vanished.

| Column | Needed? | Without it |
|---|---|---|
| Deal ID, amount, stage, close date, owner | Yes | The review is not built |
| Probability | Optional | Weighted totals are withheld |
| Market, forecast category, next step, currency | Optional | The related checks are switched off, and the report says so |

Columns are matched by name, and you can change any match. Supported currencies are AED, SAR, QAR, USD, EUR, GBP and INR. Currencies with three decimal places, such as KWD, BHD and OMR, are not supported yet. Neither are Excel workbooks, so save as CSV first.

## Your data

The files are read inside the browser tab. The page has no upload feature, and its content security policy blocks requests to other servers. This was checked by trying to send data out from the page. A saved report contains your deal data, so treat it like the export itself. Follow your employer's rules on CRM data before using real files.

## How it handles untidy files

It reads amounts such as `AED 1,200,000.00`, day-first or month-first dates, comma, semicolon or tab separators, and footer lines.

It stops and explains when it finds an unreadable amount, date or probability, a missing ID, mixed currencies, or one deal listed twice with different details. It asks when a date such as 03/04/2026, an amount such as 50.000 or a stage such as "Closed" could be read more than one way. Blank amounts, repeated rows and anything else it assumed are listed in the report.

## Is the arithmetic right?

The browser code is a second implementation of the Python review. Tests run both on the sample files and on 60 random portfolios, and every total must match to the last unit.

It has been tested on fictional exports only. If a real export fails, an issue with the column names and a made-up row would help.

## Rebuild

```bash
python -m revenue_engine.browser_review
```
