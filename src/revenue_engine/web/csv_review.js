"use strict";
/* Read two CRM exports and rebuild the pipeline review. No dependencies, no network.
   Money is held in hundredths and probability in millionths of a percent, as BigInt.
   tests/test_csv_review.py checks every total against the Python implementation. */
const CsvReview = (() => {
  const TICKS = 200000000n,
    HALF = 100000000n;
  const LABELS = {
    first: "Newly observed",
    reopen: "Reopened",
    in: "Transfers in",
    size: "Deal size",
    rate: "CRM probability",
    blank: "Amount blank in one export",
    won: "Closed won",
    lost: "Closed lost",
    out: "Transfers out",
    missing: "No longer visible",
  };
  const CURRENCIES = ["AED", "SAR", "QAR", "KWD", "BHD", "OMR", "USD", "EUR", "GBP", "INR"];
  const FIELDS = [
    {
      key: "id",
      label: "Deal ID",
      required: true,
      names: ["opportunity id", "deal id", "record id", "id", "deal - id", "hs object id", "opportunity name", "deal name", "dealname", "deal - title"],
    },
    {
      key: "amount",
      label: "Amount",
      required: true,
      names: [
        "amount",
        "deal value",
        "value",
        "opportunity amount",
        "total amount",
        "amount converted",
        "deal - value",
        "est. revenue",
        "estimated revenue",
        "close value",
      ],
    },
    {
      key: "stage",
      label: "Stage or status",
      required: true,
      names: ["deal - status", "stage", "stage name", "stagename", "deal stage", "deal stage label", "dealstage", "status"],
    },
    {
      key: "close",
      label: "Close date",
      required: true,
      names: [
        "close date",
        "closedate",
        "expected close date",
        "expected close",
        "closing date",
        "est. close date",
        "estimated close date",
        "deal - expected close date",
      ],
    },
    {
      key: "owner",
      label: "Owner",
      names: [
        "opportunity owner",
        "deal owner",
        "owner",
        "owner name",
        "owner id",
        "ownerid",
        "hubspot owner id",
        "sales rep",
        "sales agent",
        "deal - owner",
      ],
    },
    {
      key: "probability",
      label: "Probability",
      names: ["probability", "probability (%)", "deal probability", "win probability", "probability %", "deal - probability"],
    },
    {
      key: "market",
      label: "Market or country",
      names: ["billing country", "billing country/territory", "country", "market", "region", "territory"],
    },
    {key: "category", label: "Forecast category", names: ["forecast category", "forecastcategoryname", "forecast category name"]},
    {key: "next", label: "Next step", names: ["next step", "nextstep", "next activity", "next action"]},
    {
      key: "currency",
      label: "Currency",
      names: [
        "currency",
        "opportunity currency",
        "deal currency",
        "deal currency code",
        "amount currency",
        "currencyisocode",
        "deal - currency",
        "deal - currency of value",
      ],
    },
  ];
  /* Not a field to match. A second pipeline in the file changes what the totals mean. */
  const LANE = {key: "lane", label: "Pipeline", names: ["pipeline", "pipeline label", "deal - pipeline", "pipeline name"]};
  const abs = n => (n < 0n ? -n : n);
  const rounded = t => (t === null ? null : (t >= 0n ? 1n : -1n) * ((abs(t) + HALF) / TICKS));
  const byText = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  const plural = (n, word) => n + " " + word + (n === 1 ? "" : "s");
  const listed = ids => ids.slice(0, 5).join(", ") + (ids.length > 5 ? " and " + (ids.length - 5) + " more" : "");

  class InputError extends Error {}

  function decode(bytes) {
    const b = new Uint8Array(bytes);
    if (b[0] === 0x50 && b[1] === 0x4b) throw new InputError("This is an Excel workbook. In Excel, choose Save As and pick CSV.");
    if (b[0] === 0xff && b[1] === 0xfe) return new TextDecoder("utf-16le").decode(b);
    if (b[0] === 0xfe && b[1] === 0xff) return new TextDecoder("utf-16be").decode(b);
    try {
      return new TextDecoder("utf-8", {fatal: true}).decode(b);
    } catch {
      return new TextDecoder("windows-1252").decode(b);
    }
  }

  function parse(text) {
    text = text.replace(/^\ufeff/, "");
    // The first line with a separator settles it. Salesforce reports open with title lines that have none.
    const first = text.split(/[\r\n]+/, 40).find(line => /[,;\t]/.test(line)) || "";
    const count = c => first.split(c).length;
    const sep = [",", ";", "\t"].reduce((a, b) => (count(b) > count(a) ? b : a));
    const rows = [];
    let row = [],
      cell = "",
      quoted = false,
      wasQuoted = false;
    const endCell = () => {
      row.push(wasQuoted ? cell : cell.trim());
      cell = "";
      wasQuoted = false;
    };
    const endRow = () => {
      endCell();
      rows.push(row);
      row = [];
    };
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (quoted) {
        if (c !== '"') cell += c;
        else if (text[i + 1] === '"') {
          cell += '"';
          i++;
        } else quoted = false;
      } else if (c === '"' && !cell.trim()) {
        cell = "";
        quoted = wasQuoted = true;
      } else if (c === sep) endCell();
      else if (c === "\n" || c === "\r") {
        if (c === "\r" && text[i + 1] === "\n") i++;
        endRow();
      } else cell += c;
    }
    if (quoted) throw new InputError("A quoted value is never closed. The file may be cut off.");
    if (cell || row.length) endRow();
    const filled = rows.filter(r => r.some(c => c.trim())),
      width = r => r.filter(c => c.trim()).length;
    // Report exports can start with a title and filters, one or two cells to a line, above the real headings.
    const top = filled.slice(0, 40).findIndex(r => width(r) >= 4),
      titles = top > 0 && filled.slice(0, top).every(r => width(r) < 3) ? top : 0;
    filled.splice(0, titles);
    if (filled.length < 2) throw new InputError("No data rows found.");
    const headers = filled[0].map(h => h.trim());
    const repeat = headers.find((h, i) => h && headers.indexOf(h) !== i);
    if (repeat) throw new InputError('Two columns are both called "' + repeat + '". Remove or rename one.');
    const body = filled.slice(1);
    // Report exports end with lines such as "Confidential Information" in one cell, or a grand total.
    let footer = 0;
    const closing = r => width(r) < 2 || (TOTAL.test(r.find(c => c.trim())) && width(r) * 2 < headers.length);
    while (headers.length > 2 && body.length && closing(body[body.length - 1])) {
      body.pop();
      footer++;
    }
    const long = body.findIndex(r => r.length > headers.length && r.slice(headers.length).some(c => c.trim()));
    if (long >= 0) throw new InputError("Data row " + (long + 1) + " has more values than there are columns.");
    if (!body.length) throw new InputError("No data rows found.");
    return {headers, footer, titles, rows: body.map(r => headers.map((_, i) => r[i] ?? ""))};
  }

  const TOTAL = /^\s*(grand |sub ?)?totals?\b/i;
  const clean = s =>
    s
      .toLowerCase()
      .replace(/[_\s]+/g, " ")
      .trim();
  function guess(headers) {
    const out = {},
      used = new Set();
    for (const f of FIELDS) {
      const hit = f.names.map(n => headers.findIndex((h, i) => !used.has(i) && clean(h) === n)).find(i => i >= 0);
      if (hit !== undefined) {
        out[f.key] = headers[hit];
        used.add(hit);
      }
    }
    return out;
  }

  /* Is a stage open, won or lost? Null means the name does not settle it, and the user has to say.
     A lost deal read as a win, or as still open, is worse than one extra question. */
  const DOUBT =
    /\b(not|no longer|never|non|nearly|almost|maybe|may|might|possible|possibly|probable|likely|if|pending|risk|win back|winback|reopen(ed)?|recover(y|ed)?)\b/;
  const NUMBERED = /^(stage )?\d+$/; // an internal code, not a name
  const LOST = /\b(lost|disqualified|cancell?ed|abandoned)\b/;
  const ENDED =
    /\b(closed?|unwon|win|wins|signed|complete[d]?|finished|done|dead|declined|reject(ed)?|withdrawn|expired|deleted|archived|inactive|terminated|void|failed|unsuccessful|successful|success|paid|invoiced|booked|converted|dropped|will not|no decision|no bid|no go|no budget|no interest|no response|not interested|unresponsive|ghosted|live|confirmed|delivered|shipped|installed|onboarded|onboarding|implementation|implemented|activated|renewed|churned|order(ed)?|purchased|unqualified|fulfilled|contracted)\b/;
  const NOTHING = /^(n ?\/ ?a|none|nil|null|no|no next steps?|tbc|tbd|tba|unknown|not set|blank|[-–—.?_ ]*)$/i; // typed where a next step should be
  function guessStatus(raw) {
    const v = raw
      .replace(/([a-z])([A-Z])/g, "$1 $2")
      .toLowerCase()
      .replace(/\bwon['\u2019]?t\b/g, "will not")
      .replace(/[^\p{L}\p{N}]+/gu, " ")
      .trim()
      .replace(/\bclosed(won|lost)\b/, "closed $1");
    if (/^((closed|deal|opportunity) )?(not won|unwon)$/.test(v)) return "lost";
    const won = /\bwon\b/.test(v),
      lost = LOST.test(v);
    if (won || lost) return (won && lost) || DOUBT.test(v) ? null : won ? "won" : "lost";
    return !/[a-z]/.test(v) || NUMBERED.test(v) || ENDED.test(v) ? null : "open"; // a name in another script, or a bare number, is asked about
  }
  /* Stages whose name does not say whether the deal is still open. */
  const unsureStages = names => names.filter(s => guessStatus(s) === null);
  const stages = (table, column) => {
    const i = table.headers.indexOf(column);
    return i < 0 ? [] : [...new Set(table.rows.map(r => r[i].trim()))].sort(byText);
  };

  /* The currency written in or around an amount, such as "USD 1,000" or "€500". Null when there is none. */
  const SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "₹": "INR"};
  function currencyOf(raw) {
    if (!/\d/.test(raw)) return null; // "TBC" is not a currency
    const m = /^([A-Za-z]{3}|[$€£₹])|([A-Za-z]{3}|[$€£₹])$/.exec(raw.replace(/[\s\u00a0]/g, ""));
    return m ? SYMBOLS[m[0]] || m[0].toUpperCase() : null;
  }

  /* Every currency named in a file, in its currency column or inside its amounts. */
  function currencies(table, map) {
    const named = (column(table, map, "currency") || []).map(v => v.trim().toUpperCase());
    return [...new Set([...named, ...(column(table, map, "amount") || []).map(currencyOf)].filter(Boolean))].sort(byText);
  }

  /* Is 0.8 in this file 80%, or 0.8%? A value above 1 or a % sign settles it. Otherwise "ones" means every value is 0 or 1,
     and "disputed" means the values look like fractions under a heading that says percent. */
  function scaleOf(values, heading) {
    const numbers = (values || []).map(v => v.trim()).filter(Boolean);
    if (!numbers.some(v => /[1-9]/.test(v))) return "empty";
    if (numbers.some(v => !/^(0|1|0?\.\d+|[01]\.0+)$/.test(v))) return "percent";
    if (!numbers.some(v => /^0?\.\d*[1-9]/.test(v))) return "ones";
    return /%|percent|\bpct\b/i.test(heading || "") ? "disputed" : "fraction";
  }

  /* Both files come from one report, so a clear file can settle an unclear one. Null means the user has to say.
     A file of values such as 0.5 beside one with 50 is not unclear but in conflict, so it is always asked about. */
  function scales(tables, maps, chosen) {
    const found = tables.map((t, i) => scaleOf(column(t, maps[i], "probability"), maps[i].probability));
    const has = s => found.includes(s),
      clash = has("fraction") && (has("percent") || has("disputed"));
    return found.map(s => {
      if (s === "empty" || s === "percent") return "percent";
      if (s === "fraction" && !clash) return "fraction";
      if (!clash && has("percent") && s !== "disputed") return "percent";
      if (s === "ones" && has("fraction") && !clash) return "fraction";
      return chosen || null;
    });
  }

  /* An amount without its spaces and currency. */
  const bare = raw => raw.replace(/[\s\u00a0]/g, "").replace(/^(?:[A-Za-z]{3}|[$€£₹])|(?:[A-Za-z]{3}|[$€£₹])$/g, "");

  /* 50.000 is fifty in some countries and fifty thousand in others. True when the files have such an amount
     and nothing else in them, such as 1200.50 or 1,200, shows that a dot marks the decimals. */
  function dotted(tables, maps) {
    const values = tables.flatMap((t, i) => column(t, maps[i], "amount") || []).map(bare);
    return (
      values.some(v => /^[1-9]\d{0,2}\.\d{3}$/.test(v)) &&
      !values.some(v => /^[\d,]*\.(\d{1,2}|\d{4,})$|^\d{1,3}(,\d{3})+(\.\d+)?$|^\d{4,}\.\d{3}$/.test(v))
    );
  }

  function money(raw, thousands) {
    if (!raw.trim()) return null;
    let s = bare(raw);
    if (thousands) s = s.replace(/[.,]/g, c => (c === "." ? "," : "."));
    const m = /^(\d{1,3}(?:,\d{3})+|\d{1,13})(?:\.(\d+))?$/.exec(s);
    if (!m) return undefined;
    const digits = (m[2] || "").padEnd(3, "0");
    return BigInt(m[1].replace(/,/g, "")) * 100n + BigInt(digits.slice(0, 2)) + (digits[2] >= "5" ? 1n : 0n);
  }

  function percent(raw, fraction) {
    const s = raw.trim().replace(/\s*%$/, "");
    if (!s) return null;
    const m = /^(?=\.?\d)(\d{0,3})(?:\.(\d+))?$/.exec(s);
    if (!m) return undefined;
    const places = fraction ? 8 : 6,
      digits = (m[2] || "").padEnd(places + 1, "0");
    const v = BigInt((m[1] || "0") + digits.slice(0, places)) + (digits[places] >= "5" ? 1n : 0n);
    return v <= 100000000n ? Number(v) : undefined;
  }

  const MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split(" ");
  /* The same formats as parse_day in outlook.py. A two-digit year is in this century. */
  function isoDate(raw, order) {
    const s = raw.trim();
    let y, m, d, p;
    if ((p = /^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[T ].*)?$/.exec(s))) [, y, m, d] = p.map(Number);
    else if ((p = /^(\d{1,2})[-/ ]([A-Za-z]{3})[a-z]*[-/ ,]+(\d{4}|\d{2})(?:[ ,].*)?$/.exec(s))) {
      d = +p[1];
      m = MONTHS.indexOf(p[2].toLowerCase()) + 1;
      y = +p[3];
    } else if ((p = /^([A-Za-z]{3})[a-z]* (\d{1,2}),? (\d{4})(?:[ ,].*)?$/.exec(s))) {
      d = +p[2];
      m = MONTHS.indexOf(p[1].toLowerCase()) + 1;
      y = +p[3];
    } else if ((p = /^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?:[ ,].*)?$/.exec(s))) {
      [d, m] = order === "mdy" ? [+p[2], +p[1]] : [+p[1], +p[2]];
      y = +p[3];
    } else return undefined;
    if (y < 100) y += 2000;
    const t = new Date(Date.UTC(y, m - 1, d));
    if (t.getUTCFullYear() !== y || t.getUTCMonth() !== m - 1 || t.getUTCDate() !== d) return undefined;
    return t.toISOString().slice(0, 10);
  }

  /* Day-first or month-first? Returns null when the dates alone cannot settle it. */
  function dateOrder(values) {
    let day = false,
      month = false,
      numeric = false;
    for (const v of values) {
      const p = /^(\d{1,2})[-/.](\d{1,2})[-/.](?:\d{4}|\d{2})(?:[ ,]|$)/.exec(v.trim());
      if (!p) continue;
      numeric = true;
      if (+p[1] > 12) day = true;
      if (+p[2] > 12) month = true;
    }
    if (day && month) throw new InputError("Close dates mix day-first and month-first formats.");
    return !numeric || day ? "dmy" : month ? "mdy" : null;
  }

  function column(table, map, key) {
    const i = map[key] ? table.headers.indexOf(map[key]) : -1;
    return i < 0 ? null : table.rows.map(r => r[i]);
  }

  /* Salesforce reports show a deal's 15-character ID and other exports show 18. The last three characters only record
     which letters are capitals, so the short form can be completed exactly. */
  const LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ012345";
  const longId = id =>
    id +
    [0, 5, 10].map(i => LETTERS[[...id.slice(i, i + 5)].reduce((n, c, k) => n | (/[A-Z]/.test(c) ? 1 << k : 0), 0)]).join("");
  function matchIds(tables, maps) {
    const ids = tables.map((t, i) => (column(t, maps[i], "id") || []).map(v => v.trim()));
    const long = new Set(ids.flat().filter(v => /^[A-Za-z0-9]{18}$/.test(v) && longId(v.slice(0, 15)) === v));
    const complete = v => (/^[A-Za-z0-9]{15}$/.test(v) && long.has(longId(v)) ? longId(v) : v);
    const changed = new Set(ids.flat().filter(v => complete(v) !== v)).size;
    if (!changed) return {tables, changed};
    return {
      changed,
      tables: tables.map((t, i) => {
        const at = t.headers.indexOf(maps[i].id);
        return {...t, rows: t.rows.map(r => r.map((v, k) => (k === at ? complete(v.trim()) : v)))};
      }),
    };
  }

  /* One export to deals. Nothing is dropped or repaired without a note. */
  function normalise(table, map, options, asOf) {
    const errors = [],
      notes = [],
      col = {},
      unsure = new Set();
    for (const f of FIELDS) {
      col[f.key] = column(table, map, f.key);
      if (f.required && !col[f.key]) errors.push("Choose a column for " + f.label + ".");
    }
    if (errors.length) return {errors, notes, deals: new Map()};
    if (table.footer) notes.push("Ignored " + plural(table.footer, "footer line") + " at the end of the file.");
    if (table.titles) notes.push("Ignored " + plural(table.titles, "title line") + " above the column headings.");
    const certain = new Map(); // open stages whose deals are all at 0% or all at 100%
    const problem = {},
      add = (k, id) => (problem[k] ||= []).push(id);
    const deals = new Map(),
      raw = new Map(),
      seen = currencies(table, map);
    const day = Date.parse(asOf);
    table.rows.forEach((cells, i) => {
      const id = col.id[i].trim(),
        at = id || "row " + (i + 2);
      if (!id) return add("noId", at);
      if (TOTAL.test(id) && !col.stage[i].trim()) return add("total", at);
      const same = JSON.stringify(cells);
      if (deals.has(id)) return add(raw.get(id) === same ? "copy" : "clash", id);
      const stage = col.stage[i].trim(),
        status = options.status[stage] || guessStatus(stage) || "unsure";
      if (status === "unsure") unsure.add(stage || "(blank)");
      const open = status === "open";
      let amount = money(col.amount[i], options.thousands);
      if (amount === undefined) {
        add("amount", at + " (" + col.amount[i].trim().slice(0, 20) + ")");
        amount = 0n;
      } else if (amount !== null && /[1-9]/.test((bare(col.amount[i]).split(options.thousands ? "," : ".")[1] || "").slice(2)))
        add("fine", at);
      const blank = amount === null; // not known, which is not the same as zero
      if (blank) {
        if (open) add("blankAmount", at);
        amount = 0n;
      }
      let rate = col.probability ? percent(col.probability[i], options.fraction) : null;
      if (rate === undefined) {
        add("probability", at + " (" + col.probability[i].trim().slice(0, 20) + ")");
        rate = null;
      }
      if (rate === null && open && col.probability) add("blankProbability", at);
      if (open) certain.set(stage, (rate === 0 || rate === 1e8) && (certain.get(stage) ?? rate) === rate ? rate : -1);
      if (open && !options.fraction && rate > 0 && rate < 1e6 && !/%/.test(col.probability[i])) add("tiny", at);
      const close = col.close[i].trim() ? isoDate(col.close[i], options.order) : null;
      if (close === undefined) add("close", at + " (" + col.close[i].trim().slice(0, 20) + ")");
      if (close === null && open) add("blankClose", at);
      const owner = col.owner ? col.owner[i].trim() || "No owner" : "Not provided";
      const market = col.market ? col.market[i].trim() || "No market" : "Not provided";
      const category = col.category ? col.category[i].trim() || "Not set" : "Not provided";
      const next = col.next ? !NOTHING.test(col.next[i].trim()) : null;
      const days = close ? (Date.parse(close) - day) / 864e5 : 0;
      deals.set(id, {
        market,
        owner,
        status,
        amount,
        blank: blank || undefined,
        rate,
        close,
        category,
        due_without_step: open && next === false && days >= 0 && days <= 30,
        next,
        high: open && (days < 0 || (next === false && /^(commit|best case)$/i.test(category))),
      });
      raw.set(id, same);
    });
    const say = (list, k, text) => {
      if (problem[k]) list.push(text(plural(problem[k].length, "deal"), listed(problem[k])));
    };
    say(errors, "total", (_, l) => "Some rows are totals, not deals: " + l + ". Export the details only.");
    say(errors, "noId", (_, l) => "Some rows have no deal ID: " + l + ".");
    say(
      errors,
      "clash",
      (_, l) => "These deals appear more than once with different details: " + l + ". Export one row per deal.",
    );
    say(errors, "amount", (_, l) => "Cannot read the amount for " + l + ". Use plain numbers such as 120000 or 120,000.50.");
    say(errors, "probability", (_, l) => "Cannot read the probability for " + l + ". Use 0 to 100.");
    say(errors, "close", (_, l) => "Cannot read the close date for " + l + ".");
    if (seen.length > 1)
      errors.push("The file mixes currencies (" + seen.join(", ") + "). Export one currency, or a converted amount.");
    if (seen.length === 1 && seen[0] !== options.currency)
      errors.push("The file is in " + seen[0] + " but the review is set to " + options.currency + ".");
    if (!seen.length) notes.push("No currency is named in the file. Amounts are read as " + options.currency + ".");
    say(
      notes,
      "tiny",
      (n, l) => n + " with a probability under 1%: " + l + ". Check these are not fractions, such as 0.8 for 80%.",
    );
    say(notes, "copy", (n, l) => "Ignored identical repeated rows for " + n + ": " + l + ".");
    say(notes, "fine", (n, l) => n + " with an amount rounded to two decimals: " + l + ".");
    say(notes, "blankClose", (n, l) => n + " open with no close date: " + l + ". They cannot be checked for being late or due soon.");
    say(notes, "blankAmount", (n, l) => n + " open with no amount, counted as zero: " + l + ".");
    say(
      notes,
      "blankProbability",
      (n, l) => n + " open with no probability: " + l + ". Weighted totals that include them are withheld.",
    );
    for (const [stage, rate] of certain)
      if (rate >= 0)
        notes.push(
          'Stage "' +
            stage +
            '" is read as open, but every deal in it is at ' +
            (rate ? "100%" : "0%") +
            ". Check that these deals are not closed.",
        );
    if (!col.probability) notes.push("No probability column, so weighted totals are withheld.");
    const read = [...certain.keys()].filter(s => !options.status[s]).sort(byText);
    if (read.length) notes.push("Stages read as open: " + read.join(", ") + ". If one of these means won or lost, change it where you chose the files.");
    if (!col.owner) notes.push("No owner column, so deals are not split by owner.");
    if (!col.next) notes.push("No next step column, so missing next steps are not checked.");
    if (!col.category) notes.push("No forecast category column, so high priority means overdue only.");
    return {errors, notes, deals, unsure};
  }

  function scopes(d) {
    return d && d.status === "open" ? ["portfolio\u0000All markets", "market\u0000" + d.market, "owner\u0000" + d.owner] : [];
  }

  function boundary(a, b, insideBefore) {
    if (insideBefore) return !b ? "missing" : b.status === "open" ? "out" : b.status;
    return !a ? "first" : a.status === "open" ? "in" : "reopen";
  }

  function summarise(records, within, ids, kind, name) {
    const ends = [0, 1].map(() => ({count: 0, open: 0n, covered: 0, ticks: 0n}));
    const high = {amount: 0n, count: 0},
      totals = {},
      counts = {},
      rows = [];
    for (const k in LABELS) {
      totals[k] = 0n;
      counts[k] = 0;
    }
    for (const id of ids) {
      const pair = records.get(id),
        inside = pair.map(within),
        values = [0n, 0n];
      pair.forEach((d, i) => {
        if (!inside[i]) return;
        const e = ends[i];
        e.count++;
        e.open += d.amount;
        if (d.rate === null) {
          values[i] = null;
          return;
        }
        values[i] = 2n * d.amount * BigInt(d.rate);
        e.covered++;
        e.ticks += values[i];
      });
      if (inside[1] && pair[1].high) {
        high.amount += pair[1].amount;
        high.count++;
      }
      let effects = null;
      if (values[0] !== null && values[1] !== null) {
        const [a, b] = pair,
          change = values[1] - values[0];
        effects = {};
        if (inside[0] && inside[1] && a.blank !== b.blank) {
          if (change) effects.blank = change; // an amount that came or went is not a change in size
        } else if (inside[0] && inside[1]) {
          const p = BigInt(a.rate),
            q = BigInt(b.rate);
          const size = (b.amount - a.amount) * (p + q),
            rate = (q - p) * (a.amount + b.amount);
          if (size) effects.size = size;
          if (rate) effects.rate = rate;
        } else effects[boundary(a, b, inside[0])] = change;
        if (Object.values(effects).reduce((s, x) => s + x, 0n) !== change) throw new Error("Deal attribution does not balance");
        for (const k in effects) {
          totals[k] += effects[k];
          counts[k]++;
        }
      }
      const net = effects && rounded(Object.values(effects).reduce((s, x) => s + x, 0n));
      rows.push({
        id,
        inside,
        effects: effects && Object.fromEntries(Object.entries(effects).map(([k, x]) => [k, String(rounded(x))])),
        net: net === null ? null : String(net),
      });
    }
    const [a, b] = ends;
    for (const e of ends) {
      if (e.covered !== e.count) e.ticks = null;
      e.weighted = rounded(e.ticks);
    }
    const known = a.ticks !== null && b.ticks !== null;
    let drivers = null,
      split = null,
      delta = null,
      adjustment = null;
    if (known) {
      const sum = Object.values(totals).reduce((s, x) => s + x, 0n);
      if (a.ticks + sum !== b.ticks) throw new Error("Scope attribution does not balance");
      const used = Object.keys(LABELS).filter(k => counts[k]);
      drivers = used.map(k => ({key: k, label: LABELS[k], count: counts[k], amount: String(rounded(totals[k]))}));
      delta = b.weighted - a.weighted;
      adjustment = Number(delta - used.reduce((s, k) => s + rounded(totals[k]), 0n));
      const won = rounded(totals.won),
        other = rounded(sum - totals.won);
      split = {won: String(won), other: String(other), rounding: String(delta - won - other)};
    }
    const show = e => ({
      count: e.count,
      open: String(e.open),
      covered: e.covered,
      weighted: e.weighted === null ? null : String(e.weighted),
    });
    return {
      ends,
      view: {
        kind,
        name,
        start: show(a),
        end: show(b),
        open_delta: String(b.open - a.open),
        weighted_delta: delta === null ? null : String(delta),
        rounding: adjustment,
        drivers,
        exit_split: split,
        high: {amount: String(high.amount), count: high.count},
        rows,
      },
    };
  }

  /* The same reconciled view for any group of open deals, such as one owner in one market. */
  function scoped([before, after], test, name) {
    const within = d => !!d && d.status === "open" && test(d),
      records = new Map();
    for (const id of [...new Set([...before.keys(), ...after.keys()])].sort(byText)) {
      const pair = [before.get(id) ?? null, after.get(id) ?? null];
      if (pair.some(within)) records.set(id, pair);
    }
    return summarise(records, within, [...records.keys()], "scope", name).view;
  }

  /* Same payload that the Python report writer produces. */
  function build(before, after, meta) {
    const records = new Map(),
      groups = new Map([["portfolio\u0000All markets", []]]);
    for (const id of [...new Set([...before.keys(), ...after.keys()])].sort(byText)) {
      const pair = [before.get(id) ?? null, after.get(id) ?? null];
      const keys = new Set([...scopes(pair[0]), ...scopes(pair[1])]);
      if (!keys.size) continue;
      records.set(id, pair);
      for (const k of keys) {
        if (!groups.has(k)) groups.set(k, []);
        groups.get(k).push(id);
      }
    }
    const [all, ...rest] = [...groups.keys()];
    const results = [all, ...rest.sort(byText)].map(k =>
      summarise(records, d => scopes(d).includes(k), groups.get(k), ...k.split("\u0000")),
    );
    for (const i of [0, 1])
      for (const kind of ["market", "owner"]) {
        const parts = results.filter(r => r.view.kind === kind).map(r => r.ends[i]),
          whole = results[0].ends[i];
        if (parts.reduce((s, e) => s + e.open, 0n) !== whole.open) throw new Error("Segments do not reconcile");
      }
    const plain = Object.create(null);
    for (const [id, pair] of records) plain[id] = pair.map(d => d && {...d, amount: String(d.amount)});
    return {
      version: 1,
      currency: meta.currency,
      previous: meta.previous,
      current: meta.current,
      ticks_per_minor_unit: Number(TICKS),
      records: plain,
      views: results.map(r => r.view),
      sources: [],
      source: "csv_export",
      notes: meta.notes,
      labels: LABELS,
    };
  }

  /* Checks that need both files. */
  function compareFiles(before, after) {
    const notes = [],
      open = [...before].filter(([, d]) => d.status === "open").map(([id]) => id);
    const gone = open.filter(id => !after.has(id)),
      closed = [...after.values()].some(d => d.status !== "open");
    if (open.length && gone.length * 2 > open.length)
      notes.push(
        "More than half of the earlier open deals are missing from the later file. Check that both exports use the same report and filters.",
      );
    if (gone.length && !closed)
      notes.push(
        "The later file has no won or lost deals. If your report filters them out, wins will show as no longer visible.",
      );
    return notes;
  }

  /* files: [{table}, {table}], options: {maps, dates, currency, status, order, scale} */
  function review(tables, options) {
    const matched = matchIds(tables, options.maps),
      errors = [],
      notes = [],
      [previous, current] = options.dates;
    tables = matched.tables;
    if (!isoDate(previous || "") || !isoDate(current || "")) errors.push("Enter the date each file was exported.");
    else if (previous >= current) errors.push("The later export must have a later date than the earlier one.");
    if (!CURRENCIES.includes(options.currency)) errors.push("Choose a supported currency.");
    const scale = scales(tables, options.maps, options.scale);
    if (scale.includes(null))
      errors.push("A file has no probability above 1, so its scale is unclear. Choose whether 1 means 1% or 100%.");
    const dots = dotted(tables, options.maps),
      unsure = new Set();
    if (dots && !["decimal", "thousands"].includes(options.dots))
      errors.push("An amount such as 50.000 could mean 50 or 50,000. Choose which.");
    const thousands = dots && options.dots === "thousands";
    const sides = tables.map((t, i) => {
      const fraction = scale[i] === "fraction";
      const side = normalise(t, options.maps[i], {...options, fraction, thousands}, options.dates[i]);
      for (const s of side.unsure || []) unsure.add(s);
      const name = i ? "Later file: " : "Earlier file: ";
      errors.push(...side.errors.map(e => name + e));
      if (fraction) side.notes.unshift("Probabilities are read as fractions, so 0.8 is read as 80%.");
      notes.push(...side.notes.map(n => name + n));
      return side.deals;
    });
    if (options.maps.length === 2)
      for (const f of FIELDS) {
        if (!f.required && !!options.maps[0][f.key] !== !!options.maps[1][f.key])
          errors.push(f.label + " is matched in only one file. Match it in both or neither.");
      }
    if (unsure.size)
      errors.push(
        "Say whether " +
          (unsure.size === 1 ? "this stage is" : "these stages are") +
          " open, won or lost: " +
          listed([...unsure].sort(byText)) +
          ".",
      );
    if (errors.length) return {errors, notes, data: null};
    if (thousands) notes.push("Dots in amounts are read as thousands, so 50.000 is read as 50,000.");
    if (options.maps.some(m => /\bname$/.test(clean(m.id))))
      notes.push("There is no deal ID, so deals are matched by name. A renamed deal shows as one gone and one new.");
    if (matched.changed)
      notes.push(
        "One file uses 15-character Salesforce IDs and the other uses 18. " +
          plural(matched.changed, "deal") +
          " matched across both.",
      );
    const alerts = compareFiles(...sides),
      lane = tables[1].headers.find(h => LANE.names.includes(clean(h))),
      lanes = lane ? stages(tables[1], lane).filter(Boolean) : [];
    if (lanes.length > 1 && !options.maps.some(m => m.market === lane))
      alerts.push(
        "The file holds " + lanes.length + " pipelines, added together: " + listed(lanes) + '. To see each alone, match Market to "' + lane + '".',
      );
    notes.push(...alerts);
    return {errors, notes, alerts, sides, tables, data: build(...sides, {previous, current, currency: options.currency, notes})};
  }

  return {
    FIELDS,
    CURRENCIES,
    InputError,
    decode,
    parse,
    guess,
    NOTHING,
    guessStatus,
    unsureStages,
    dotted,
    stages,
    dateOrder,
    column,
    currencies,
    currencyOf,
    scales,
    review,
    build,
    scoped,
    scopes,
    longId,
    money,
    percent,
    isoDate,
    rounded,
    LABELS,
    TICKS,
  };
})();
if (typeof module !== "undefined") module.exports = CsvReview;
