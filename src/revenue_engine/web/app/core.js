"use strict";
/* Everything the app calculates. No screen code, no network. Money is BigInt hundredths, as in csv_review.js,
   which does the reconciliation. tests/test_app.py checks these results against separately written Python. */
const Core = (() => {
  const C = typeof CsvReview !== "undefined" ? CsvReview : require("../csv_review.js");
  const EXTRA = [
    {key: "name", label: "Deal name", names: ["opportunity name", "deal name", "dealname", "deal - title", "name", "topic"]},
    {key: "days", label: "Days in stage", names: ["stage duration", "days in stage", "time in stage"]},
    {key: "activity", label: "Last activity", names: ["last activity", "last activity date", "last contacted", "notes last contacted", "deal - last activity date"]},
  ];
  const DAY = 864e5,
    MIN_SHARE = 10n,
    DIFFERENT = 0.1; // share of deals or value on which the history and the export may disagree before the forecast is withheld
  const abs = n => (n < 0n ? -n : n);
  const sum = xs => xs.reduce((a, b) => a + b, 0n);
  const byText = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  const clean = s =>
    s
      .toLowerCase()
      .replace(/[_\s]+/g, " ")
      .trim();
  const isOpen = d => !!d && d.status === "open";
  const daysBetween = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / DAY);
  const plural = (n, one, many) => n.toLocaleString("en-US") + " " + (n === 1 ? one : many || one + "s");

  /* ---- Words and numbers ---- */
  const MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
  ];
  function date(iso, form) {
    const [y, m, d] = iso.split("-").map(Number),
      month = MONTHS[m - 1];
    return form === "short" ? d + " " + month.slice(0, 3) : form === "month" ? d + " " + month : d + " " + month + " " + y;
  }
  /* 149423400 -> 1.49M. Rounds half up on the exact amount, never through a float. */
  function short(h) {
    const n = abs(h),
      sign = h < 0n ? "\u2212" : "";
    const scaled = (unit, places) => {
      const k = 10n ** BigInt(places),
        v = (n * k * 2n + unit) / (unit * 2n);
      return places ? (v / k).toLocaleString("en-US") + "." + String(v % k).padStart(places, "0") : v.toLocaleString("en-US");
    };
    if (n >= 99950000000n) return sign + scaled(100000000000n, 2) + "bn";
    if (n >= 99950000n) return sign + scaled(100000000n, 2) + "M";
    if (n >= 100000n) return sign + scaled(100000n, 0) + "k";
    return sign + scaled(100n, 0);
  }
  const full = h => (h < 0n ? "\u2212" : "") + ((abs(h) + 50n) / 100n).toLocaleString("en-US");
  const signed = (h, f = short) => (h > 0n ? "+" : "") + f(h);
  const percent = x => Math.round(100 * x) + "%";
  const rate = r => (r === null ? "Not set" : (r / 1e6).toLocaleString("en-US", {maximumFractionDigits: 1}) + "%");
  const list = xs => (xs.length < 2 ? xs.join("") : xs.slice(0, -1).join(", ") + " and " + xs[xs.length - 1]);

  /* ---- Reading ---- */
  function guessExtra(headers, used) {
    const taken = new Set(Object.values(used)),
      out = {};
    for (const f of EXTRA) {
      const hit = f.names.map(n => headers.find(h => !taken.has(h) && clean(h) === n)).find(Boolean);
      if (hit) {
        out[f.key] = hit;
        taken.add(hit);
      }
    }
    return out;
  }

  /* The columns the reconciliation does not need, by deal. */
  function facts(table, map, extra, order) {
    const at = k => {
      const h = map[k] || extra[k];
      return h ? table.headers.indexOf(h) : -1;
    };
    const [id, name, stage, next, days, activity] = ["id", "name", "stage", "next", "days", "activity"].map(at);
    const out = new Map(),
      seen = new Set(),
      repeats = [];
    for (const r of table.rows) {
      const key = r[id].trim();
      if (seen.has(key)) {
        repeats.push(key);
        continue;
      }
      seen.add(key);
      const n = days < 0 ? NaN : parseFloat(r[days].replace(/,/g, ""));
      out.set(key, {
        name: name < 0 ? "" : r[name].trim(),
        stage: r[stage].trim(),
        next: next < 0 || C.NOTHING.test(r[next].trim()) ? "" : r[next].trim(),
        days: Number.isFinite(n) && n >= 0 ? Math.floor(n) : null,
        activity: activity < 0 ? null : C.isoDate(r[activity], order) || null,
      });
    }
    return {deals: out, repeats, has: {name: name >= 0, days: days >= 0, activity: activity >= 0, next: next >= 0}};
  }

  function open(input) {
    const result = C.review(input.tables, input);
    const told = input.forecast && input.forecast.currency;
    if (told && told !== input.currency)
      result.errors.push("The stage history is in " + told + " but the exports are in " + input.currency + ".");
    if (result.errors.length) return {errors: result.errors, notes: result.notes, model: null};
    const read = result.tables.map((t, i) => facts(t, input.maps[i], input.extras[i], input.order));
    const [previous, current] = input.dates,
      waits = {};
    for (const [id, d] of result.sides[1]) {
      const f = read[1].deals.get(id);
      if (isOpen(d) && f.days !== null) (waits[f.stage] ||= []).push(f.days);
    }
    const typical = Object.fromEntries(Object.entries(waits).map(([s, xs]) => [s, xs.sort((a, b) => a - b)[xs.length >> 1]]));
    const present = new Set(input.tables.flatMap((_, i) => Object.keys(input.maps[i]).filter(k => input.maps[i][k])));
    const model = {
      currency: input.currency,
      previous,
      current,
      sides: result.sides,
      facts: read,
      notes: result.notes,
      alerts: result.alerts,
      typical,
      present,
      forecast: input.forecast || null,
      cache: new Map(),
    };
    const lapsed = blanks(model);
    if (lapsed) model.alerts = [...model.alerts, lapsed];
    const names = k => [...new Set(result.sides.flatMap(s => [...s.values()].filter(isOpen).map(d => d[k])))].sort(byText);
    model.markets = present.has("market") ? names("market") : [];
    model.owners = present.has("owner") ? names("owner") : [];
    return {errors: [], notes: result.notes, model};
  }

  /* Deals whose amount is blank in one export and not in the other. The change in their value is not known. */
  function blanks(model) {
    const [before, after] = model.sides,
      went = [],
      came = [];
    for (const [id, b] of after) {
      const a = before.get(id);
      if (!isOpen(a) || !isOpen(b) || a.blank === b.blank) continue;
      if (b.blank && a.amount) went.push(a.amount);
      if (a.blank && b.amount) came.push(b.amount);
    }
    const said = [
      went.length &&
        plural(went.length, "open deal") +
          " worth " +
          model.currency +
          "\u00a0" +
          full(sum(went)) +
          " on " +
          date(model.previous, "month") +
          (went.length === 1 ? " has" : " have") +
          " no amount in the later export. Nobody can tell from the files whether that value is gone.",
      came.length &&
        plural(came.length, "open deal") +
          " had no amount before and " +
          (came.length === 1 ? "is" : "are") +
          " now worth " +
          model.currency +
          "\u00a0" +
          full(sum(came)) +
          ". That is a gap filled in, not growth.",
    ].filter(Boolean);
    return said.length ? said.join(" ") + " Totals count a blank as zero, and the chart of causes keeps these deals apart." : "";
  }

  /* What had to be assumed about the stage history, and how each stage name was read. */
  function historyNotes(model) {
    const n = (model.forecast && model.forecast.read) || {};
    return [
      n.short_rows && plural(n.short_rows, "row") + " with no deal ID or with missing columns skipped.",
      n.blank_amounts && plural(n.blank_amounts, "change") + " without an amount. The deal's previous amount was kept.",
      n.reopened &&
        plural(n.reopened, "lost deal was", "lost deals were") + " reopened. Each counts as a new deal from that day.",
      n.latest_amounts &&
        plural(n.latest_amounts, "deal") + " with only the latest amount, so past forecasts look better than they would have at the time.",
      n.no_stage_dates && plural(n.no_stage_dates, "deal") + " without any stage date left out.",
      n.market_changes && plural(n.market_changes, "deal") + " changed market. All of their history counts in the latest one.",
      n.changes_after_closing && plural(n.changes_after_closing, "change") + " after a deal had closed, ignored.",
    ]
      .filter(Boolean)
      .map(x => "Stage history: " + x);
  }
  function stageReadings(model) {
    const found = {open: new Set(), won: new Set(), lost: new Set()};
    model.sides.forEach((side, i) => {
      for (const [id, d] of side) found[d.status].add(model.facts[i].deals.get(id).stage || "(blank)");
    });
    return ["open", "won", "lost"].filter(k => found[k].size).map(k => ({status: k, names: [...found[k]].sort(byText)}));
  }

  /* ---- Views ---- */
  const matches = f => d => (!f.market || d.market === f.market) && (!f.owner || d.owner === f.owner);
  const label = f => (f.market && f.owner ? f.owner + " in " + f.market : f.market || f.owner || "All markets");

  const CAUSES = {...C.LABELS, first: "New in the export"};

  function view(model, filter = {}) {
    const key = JSON.stringify([filter.market || "", filter.owner || ""]);
    if (model.cache.has(key)) return model.cache.get(key);
    const test = matches(filter),
      v = C.scoped(model.sides, test, label(filter));
    const within = d => isOpen(d) && test(d),
      [before, after] = model.sides;
    const start = BigInt(v.start.open),
      end = BigInt(v.end.open);
    const groups = {open: {}, weighted: {}};
    for (const r of v.rows) {
      const a = before.get(r.id),
        b = after.get(r.id),
        was = within(a),
        is = within(b);
      const change = (is ? b.amount : 0n) - (was ? a.amount : 0n);
      const left = () => (!b ? "missing" : isOpen(b) ? "out" : b.status),
        came = () => (!a ? "first" : isOpen(a) ? "in" : "reopen");
      const cause = !is ? left() : !was ? came() : a.blank === b.blank ? "size" : "blank";
      if (change || cause !== "size") (groups.open[cause] ||= []).push({id: r.id, amount: change});
      for (const k in r.effects || {}) (groups.weighted[k] ||= []).push({id: r.id, amount: BigInt(r.effects[k])});
    }
    const causes = Object.keys(C.LABELS)
      .filter(k => groups.open[k])
      .map(k => ({key: k, label: CAUSES[k], amount: sum(groups.open[k].map(x => x.amount)), items: groups.open[k]}));
    if (start + sum(causes.map(c => c.amount)) !== end) throw new Error("Open pipeline does not reconcile");
    const weighted =
      v.drivers &&
      v.drivers.map(d => ({key: d.key, label: CAUSES[d.key], amount: BigInt(d.amount), items: groups.weighted[d.key]}));
    const out = {
      name: label(filter),
      rows: v.rows,
      open: {start, end, change: end - start, causes, rounding: 0n},
      weighted: weighted && {
        start: BigInt(v.start.weighted),
        end: BigInt(v.end.weighted),
        change: BigInt(v.weighted_delta),
        causes: weighted,
        rounding: BigInt(v.rounding),
      },
      count: {start: v.start.count, end: v.end.count},
      covered: v.end.covered,
    };
    model.cache.set(key, out);
    return out;
  }

  /* A change without the deals whose amount is blank in one export. */
  const known = part => part.change - sum(part.causes.filter(c => c.key === "blank").map(c => c.amount));

  const openIds = (model, filter) => [...model.sides[1]].filter(([, d]) => isOpen(d) && matches(filter)(d)).map(([id]) => id);
  const worth = d => (d.rate === null ? null : C.rounded(2n * d.amount * BigInt(d.rate)));

  /* Before and after for one deal. */
  function deal(model, id) {
    const pair = model.sides.map(s => s.get(id) || null),
      read = model.facts.map(f => f.deals.get(id) || null);
    return {id, name: (read[1] || read[0]).name || id, pair, read, now: pair[1] || pair[0]};
  }

  /* ---- Deals to check ---- */
  const REASONS = {
    late: "Close date passed",
    undated: "No close date",
    nostep: "No next step",
    soon: "Due soon, low odds",
    pushed: "Close date moved back",
    cut: "Amount cut",
    blank: "Amount went blank",
    odds: "Probability cut",
    stuck: "Stuck in stage",
    quiet: "No recent activity",
  };
  function reasons(model, id) {
    const {
        pair: [a, b],
        read: [, f],
      } = deal(model, id),
      out = [];
    if (!isOpen(b)) return out;
    const add = (key, text, serious = false) => out.push({key, text, serious});
    const left = b.close ? daysBetween(model.current, b.close) : NaN, // every comparison below is false without a date
      forecast = /^(commit|best case)$/i.test(b.category),
      due = left === 0 ? "Due today" : "Due in " + plural(left, "day");
    if (!b.close) add("undated", "No close date");
    if (left < 0) add("late", "Close date passed " + plural(-left, "day") + " ago", true);
    if (b.next === false && forecast) add("nostep", "Forecast as " + b.category + " with no next step", true);
    else if (b.due_without_step) add("nostep", due + " with no next step");
    if (left >= 0 && left <= 14 && b.rate !== null && b.rate < 50e6) add("soon", due + " at " + rate(b.rate));
    if (isOpen(a)) {
      const push = a.close && b.close ? daysBetween(a.close, b.close) : 0;
      if (push > 0) add("pushed", "Close date moved back " + plural(push, "day"));
      if (b.blank && a.amount) add("blank", "Amount is blank. It was " + short(a.amount));
      else if (a.amount > b.amount && (a.amount - b.amount) * MIN_SHARE >= a.amount)
        add("cut", "Amount cut from " + short(a.amount) + " to " + short(b.amount));
      if (a.rate !== null && b.rate !== null && a.rate - b.rate >= 10e6)
        add("odds", "Probability cut from " + rate(a.rate) + " to " + rate(b.rate));
    }
    const usual = model.typical[f.stage];
    if (f.days !== null && f.days >= 60 && f.days >= 2 * usual)
      add("stuck", "In " + f.stage + " for " + plural(f.days, "day") + ". Half of deals there have waited " + usual + " or less");
    if (f.activity) {
      const idle = daysBetween(f.activity, model.current);
      if (idle >= 30) add("quiet", "No activity for " + plural(idle, "day"));
    }
    return out;
  }
  /* Deals with a serious reason first, then the largest. No hidden score. */
  function toCheck(model, filter = {}) {
    return openIds(model, filter)
      .map(id => ({id, reasons: reasons(model, id), amount: model.sides[1].get(id).amount}))
      .filter(x => x.reasons.length)
      .sort(
        (a, b) =>
          b.reasons.some(r => r.serious) - a.reasons.some(r => r.serious) ||
          (b.amount > a.amount ? 1 : b.amount < a.amount ? -1 : 0) ||
          byText(a.id, b.id),
      );
  }

  /* Was an urgent deal already urgent in the earlier export? `high` is the same rule, applied on that day. */
  const wasUrgent = (model, id) => {
    const p = model.sides[0].get(id);
    return isOpen(p) && p.high;
  };
  function urgency(model, filter = {}) {
    const now = toCheck(model, filter).filter(x => x.reasons.some(r => r.serious)),
      fresh = now.filter(x => !wasUrgent(model, x.id));
    const ids = new Set(now.map(x => x.id)),
      gone = [...model.sides[0]]
        .filter(([id, d]) => isOpen(d) && d.high && matches(filter)(d) && !ids.has(id))
        .map(([id]) => model.sides[1].get(id));
    const settled = gone.filter(d => isOpen(d) && matches(filter)(d) && !d.high).length;
    return {
      now: now.length,
      fresh: fresh.map(x => x.id),
      repeated: now.length - fresh.length,
      settled,
      closed: gone.filter(d => d && !isOpen(d)).length,
    };
  }

  /* What the CRM's own probabilities say about deals due by a date. Null when a probability is missing. */
  function due(model, filter, until) {
    const deals = openIds(model, filter)
      .map(id => model.sides[1].get(id))
      .filter(d => d.close && d.close <= until);
    return {
      count: deals.length,
      weighted: deals.some(d => d.rate === null) ? null : C.rounded(sum(deals.map(d => 2n * d.amount * BigInt(d.rate)))),
    };
  }

  /* ---- Data quality ---- */
  function quality(model, filter = {}) {
    const ids = openIds(model, filter),
      now = model.sides[1],
      read = model.facts[1],
      at = id => now.get(id),
      has = k => model.present.has(k);
    const check = (key, name, fix, bad, skipped) => ({key, name, fix, ids: skipped ? [] : ids.filter(bad), skipped: !!skipped});
    const twins = new Map();
    for (const id of ids) {
      const n = clean(read.deals.get(id).name);
      if (n) twins.set(n, [...(twins.get(n) || []), id]);
    }
    const alike = id =>
      (twins.get(clean(read.deals.get(id).name)) || []).some(
        o =>
          o !== id &&
          abs(at(o).amount - at(id).amount) * MIN_SHARE <= (at(o).amount > at(id).amount ? at(o).amount : at(id).amount),
      );
    const repeated = [...new Set(read.repeats)].filter(id => ids.includes(id));
    return [
      check("amount", "No amount", "Not known, and counted as zero, so the pipeline is understated.", id => at(id).blank),
      check("zero", "Amount of zero", "Someone typed 0. Check that it is meant.", id => !at(id).blank && at(id).amount === 0n),
      check(
        "rate",
        "No probability",
        "Weighted totals that include these deals are withheld.",
        id => at(id).rate === null,
        !has("probability"),
      ),
      check(
        "late",
        "Close date in the past",
        "Ask the owner for a real date, or close the deal.",
        id => !!at(id).close && at(id).close < model.current,
      ),
      check("undated", "No close date", "Cannot be checked for being late or due soon.", id => !at(id).close),
      check("next", "No next step", "Nobody has said what happens next.", id => at(id).next === false, !has("next")),
      check("owner", "No owner", "Nobody is accountable for these deals.", id => at(id).owner === "No owner", !has("owner")),
      check("market", "No market", "Missing from every market total.", id => at(id).market === "No market", !has("market")),
      check("twin", "Possible duplicates", "Same name, and amounts within 10%. Check that both are real.", alike, !read.has.name),
      {key: "repeat", name: "Repeated rows", fix: "Identical rows were counted once.", ids: repeated, skipped: false},
    ];
  }

  /* Do the forecast and the pipeline describe the same deals? Matched by ID, then by stage and amount.
     Two different sets of deals can have the same count and the same total, so those prove nothing. */
  const stageKey = s => clean(s.replace(/-/g, " "));
  function match(model, market) {
    const f = model.forecast,
      key = "match\u0000" + (market || "");
    if (!f || !f.open) return null;
    if (model.cache.has(key)) return model.cache.get(key);
    const ours = new Map([...model.sides[1]].filter(([, d]) => isOpen(d) && (!market || d.market === market))),
      full15 = new Map([...ours.keys()].filter(id => /^[A-Za-z0-9]{15}$/.test(id)).map(id => [C.longId(id), id])),
      long = id => (/^[A-Za-z0-9]{15}$/.test(id) ? C.longId(id) : id),
      same = id => (ours.has(id) ? id : ours.has(long(id)) ? long(id) : full15.get(id) || id);
    const theirs = new Map(
      Object.entries(f.open.deals)
        .filter(([, d]) => !market || d[2] === market)
        .map(([id, d]) => [same(id), d]),
    );
    const out = {onlyExport: [], onlyHistory: [], stage: [], amount: []};
    let gap = 0n,
      mine = 0n,
      other = 0n;
    for (const id of new Set([...ours.keys(), ...theirs.keys()])) {
      const a = ours.get(id),
        h = theirs.get(id),
        x = a ? a.amount : 0n,
        y = h ? BigInt(h[1]) : 0n;
      mine += x;
      other += y;
      gap += abs(x - y);
      if (!h) out.onlyExport.push(id);
      else if (!a) out.onlyHistory.push(id);
      else {
        if (f.open.stages[stageKey(model.facts[1].deals.get(id).stage)] !== h[0]) out.stage.push(id);
        if (abs(x - y) > 1n) out.amount.push(id);
      }
    }
    const all = new Set([...ours.keys(), ...theirs.keys()]).size,
      off = out.onlyExport.length + out.onlyHistory.length + out.stage.length,
      most = mine > other ? mine : other;
    Object.assign(out, {
      newest: f.open.newest,
      deals: theirs.size - ours.size,
      value: other - mine,
      shared: all - out.onlyExport.length - out.onlyHistory.length,
      all,
      gap,
      share: Math.max(all ? off / all : 0, most ? Number((gap * 10000n) / most) / 10000 : 0),
      same: !off && !out.amount.length,
    });
    model.cache.set(key, out);
    return out;
  }
  /* Null when there is no forecast to compare with. */
  const agreement = (model, filter = {}) =>
    filter.owner || !model.forecast || !source(model, filter.market) ? null : match(model, filter.market);

  /* ---- Forecast ---- */
  const source = (model, market) => (market ? model.forecast.markets[market] : model.forecast.all);
  function forecastFor(model, filter = {}) {
    if (!model.forecast) return {state: "none"};
    if (filter.owner) return {state: "owner", data: null};
    const m = match(model, filter.market),
      data = source(model, filter.market);
    if (!data) return {state: "missing", data: null};
    if (m && m.share > DIFFERENT) return {state: "withheld", data: {withheld: "different"}};
    return {state: data.withheld ? "withheld" : data.caution ? "caution" : "ready", data};
  }

  /* ---- The opening sentence ---- */
  /* title: what happened. why: the full explanation. lead: its first sentence. warning: a market or business that has slowed down. */
  function story(model, filter = {}) {
    const v = view(model, filter),
      cur = model.currency + "\u00a0",
      o = known(v.open),
      w = v.weighted && known(v.weighted),
      partly = v.open.causes.some(c => c.key === "blank" && c.amount);
    const verb = n => (n > 0n ? "rose " + cur + short(n) : n < 0n ? "fell " + cur + short(-n) : "did not change");
    const flip = w !== null && ((o > 0n && w < 0n) || (o < 0n && w > 0n));
    const said =
      !v.count.start && !v.count.end
        ? "No open deals here"
        : w === null
          ? "Open pipeline " + verb(o)
          : flip
            ? "Open pipeline " + verb(o) + ", but its weighted value " + verb(w)
            : o === 0n && w === 0n
              ? "The pipeline did not change"
              : "Open pipeline " + verb(o) + " and its weighted value " + verb(w);
    const title = partly ? "Where amounts are known, " + said[0].toLowerCase() + said.slice(1) : said;
    const why = [];
    let lead = "",
      warning = "";
    /* One deal that is at least half of its cause is worth a name. Size and probability changes can pull both ways, so they are left out. */
    const single = cause => {
      if (["size", "rate"].includes(cause.key) || !cause.items.length) return "";
      const top = cause.items.reduce((a, b) =>
          abs(b.amount) > abs(a.amount) || (abs(b.amount) === abs(a.amount) && b.id < a.id) ? b : a,
        ),
        name = deal(model, top.id).name;
      return cause.items.length === 1
        ? " It was \u201c" + name + "\u201d."
        : abs(top.amount) * 2n >= abs(cause.amount)
          ? " One deal, \u201c" + name + "\u201d, was " + cur + short(abs(top.amount)) + " of that."
          : "";
    };
    if (w) {
      /* Causes that pushed the same way as the total, largest first. On a tie a win never leads. */
      const together = v.weighted.causes
        .filter(c => c.key !== "blank" && c.amount && c.amount > 0n === w > 0n)
        .sort((a, b) =>
          abs(b.amount) > abs(a.amount) ? 1 : abs(b.amount) < abs(a.amount) ? -1 : (a.key === "won") - (b.key === "won"),
        );
      const main = together[0],
        won = together.find(c => c.key === "won"),
        large = won && abs(won.amount) * 2n >= abs(w);
      const winning = won && "Winning " + plural(won.items.length, "deal") + " took ";
      if (large && main === won) {
        lead = winning + cur + short(abs(won.amount)) + " out of the pipeline.";
        why.push(
          lead +
            " That is " +
            (abs(won.amount) > abs(w)
              ? "more than the whole fall."
              : abs(won.amount) === abs(w)
                ? "the whole fall."
                : "more than half of the fall.") +
            single(won),
        );
      } else if (main) {
        lead =
          "The largest cause was " +
          CAUSE[main.key] +
          ": " +
          (main.amount > 0n ? "+" : "\u2212") +
          cur +
          short(abs(main.amount)) +
          " across " +
          plural(main.items.length, "deal") +
          ".";
        why.push(lead + single(main));
        if (large) why.push(winning + "out another " + cur + short(abs(won.amount)) + ".");
      }
    }
    const slow = slowest(model, filter);
    if (slow) {
      warning =
        (slow.name || "The business") +
        " is moving at " +
        percent(slow.speed) +
        " of normal speed, so its forecast depends on when that recovers.";
      why.push(warning);
    }
    return {title, why, lead, warning};
  }
  const headline = (model, filter) => {
    const {title, why} = story(model, filter);
    return {title, why};
  };
  const CAUSE = {
    first: "new deals",
    reopen: "reopened deals",
    in: "deals moved in",
    size: "changes in deal size",
    rate: "changes in CRM probability",
    won: "deals won",
    lost: "deals lost",
    out: "deals moved out",
    missing: "deals no longer in the export",
  };

  function slowest(model, filter) {
    if (!model.forecast || filter.owner) return null;
    if (filter.market) {
      const f = forecastFor(model, filter);
      return f.state === "caution" ? {name: filter.market, speed: f.data.speed} : null;
    }
    const found = Object.keys(model.forecast.markets)
      .map(m => [m, forecastFor(model, {market: m}).data])
      .filter(([, d]) => !d.withheld && d.caution)
      .map(([name, d]) => ({name, speed: d.speed}))
      .sort((a, b) => a.speed - b.speed);
    return found[0] || (forecastFor(model, {}).state === "caution" ? {name: "", speed: forecastFor(model, {}).data.speed} : null);
  }

  /* ---- Export ---- */
  function csv(model, ids) {
    const safe = v => {
      v = String(v ?? "");
      if (/^[=+\-@\t\r]/.test(v)) v = "'" + v;
      return /[",\n\r]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
    };
    const head = [
      "Deal ID",
      "Deal name",
      "Owner",
      "Market",
      "Stage",
      "Currency",
      "Amount",
      "Probability %",
      "Close date",
      "Why check it",
    ];
    const amount = h => String(h / 100n) + "." + String(h % 100n).padStart(2, "0");
    return (
      "\ufeff" +
      [
        head,
        ...ids.map(id => {
          const d = deal(model, id),
            n = d.now;
          return [
            id,
            d.name,
            n.owner,
            n.market,
            (d.read[1] || d.read[0]).stage,
            model.currency,
            n.blank ? "" : amount(n.amount),
            n.rate === null ? "" : n.rate / 1e6,
            n.close || "",
            reasons(model, id)
              .map(r => r.text)
              .join("; "),
          ];
        }),
      ]
        .map(r => r.map(safe).join(","))
        .join("\r\n") +
      "\r\n"
    );
  }

  return {
    DIFFERENT,
    EXTRA,
    REASONS,
    CAUSES,
    open,
    historyNotes,
    stageReadings,
    view,
    deal,
    reasons,
    known,
    toCheck,
    wasUrgent,
    urgency,
    due,
    quality,
    agreement,
    forecastFor,
    headline,
    story,
    slowest,
    guessExtra,
    facts,
    worth,
    csv,
    openIds,
    label,
    date,
    short,
    full,
    signed,
    percent,
    rate,
    plural,
    list,
    daysBetween,
    abs,
    sum,
    isOpen,
  };
})();
if (typeof module !== "undefined") module.exports = Core;
