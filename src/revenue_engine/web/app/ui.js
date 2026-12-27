"use strict";
(() => {
  const C = CsvReview,
    K = Core,
    $ = id => document.getElementById(id),
    data = JSON.parse($("data").textContent);
  const SCREENS = {
    overview: "Overview",
    moved: "What moved",
    forecast: "Forecast",
    deals: "Deals to check",
    quality: "Data quality",
  };
  const SHORT = {overview: "Overview", moved: "Moved", forecast: "Forecast", deals: "Deals", quality: "Data"}; // the tabs on a phone
  const PAGE = 25,
    PRINTED = 500,
    LARGE = 5000;
  const add = (n, kids) => {
    n.append(...kids.flat(9).filter(k => k !== null && k !== undefined && k !== false && k !== ""));
    return n;
  };
  const el = (tag, props = {}, ...kids) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) k in n && k !== "list" ? (n[k] = v) : n.setAttribute(k, v);
    return add(n, kids);
  };
  const svg = (tag, attrs = {}, ...kids) => {
    const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    return add(n, kids);
  };
  let model = null,
    simulated = false,
    notesOpen = null,
    printing = false,
    stack = [];
  let at = {screen: "overview", filter: {}, by: "weighted", back: null, why: "", shown: {}};

  /* ---- Small pieces ---- */
  const cur = () => model.currency + "\u00a0";
  const cash = h => (h < 0n ? "\u2212" : "") + cur() + K.short(K.abs(h));
  const change = h => (h > 0n ? "+" : h < 0n ? "\u2212" : "") + cur() + K.short(K.abs(h));
  const hundred = n => BigInt(Math.round(n)) * 100n; // forecasts arrive in whole currency units
  const tone = h => (h > 0n ? "up" : h < 0n ? "down" : "");
  const fig = (text, go, name) =>
    el("button", {type: "button", className: "fig", onclick: go, ariaLabel: name || text + ". Show the deals"}, text);
  const say = text => {
    $("live").textContent = text;
  };
  const section = (title, note, ...kids) =>
    el("section", {}, el("header", {}, el("h2", {}, title), note && el("p", {className: "note"}, note)), kids);
  const table = (heads, rows, name) =>
    el(
      "div",
      {className: "scroll"},
      el(
        "table",
        {ariaLabel: name || ""},
        el(
          "thead",
          {},
          el(
            "tr",
            {},
            heads.map(h => el("th", {scope: "col", className: (h.n ? "n" : "") + (h.wide ? " wide" : "")}, h.t ?? h)),
          ),
        ),
        el("tbody", {}, rows),
      ),
    );
  /* A recovery date is a belief about one group of deals, so it does not carry over to another market. */
  const go = (screen, more = {}) => {
    if (more.filter && (more.filter.market || "") !== (at.filter.market || "") && !("back" in more)) at.back = null;
    Object.assign(at, {shown: {}}, more, {screen});
    push();
    draw(true);
  };
  /* Change something on the same screen without losing the reader's place. */
  const stay = more => {
    const y = scrollY;
    Object.assign(at, {shown: {}}, more);
    push();
    draw();
    scrollTo(0, y);
    say($("view").querySelector("h1").textContent);
  };
  const dealLink = id => {
    const d = K.deal(model, id);
    return el("button", {type: "button", className: "fig", dir: "auto", onclick: () => showDeal(id)}, d.name);
  };
  const why = reasons =>
    el(
      "ul",
      {className: "why"},
      reasons.map(r => el("li", {className: r.serious ? "serious" : ""}, r.text)),
    );
  const place = d => [d.now.market, d.now.owner].filter(x => x !== "Not provided").join(", ");
  const save = (name, text, type) => {
    const url = URL.createObjectURL(new Blob([text], {type}));
    el("a", {href: url, download: name}).click();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    say("Saved " + name);
  };
  const span = () =>
    K.date(model.previous, model.previous.slice(0, 4) === model.current.slice(0, 4) ? "month" : "") +
    " to " +
    K.date(model.current);
  const urgent = x => x.reasons.some(r => r.serious);
  const more = (key, total) =>
    printing
      ? total > PRINTED && el("p", {className: "note"}, "The first " + PRINTED + " of " + total.toLocaleString("en-US") + ".")
      : (at.shown[key] || PAGE) < total &&
        el(
          "button",
          {
            type: "button",
            className: "plain more",
            onclick: () => {
              at.shown[key] = (at.shown[key] || PAGE) + PAGE * 2;
              draw();
            },
          },
          "Show more. " + (total - (at.shown[key] || PAGE)).toLocaleString("en-US") + " left",
        );
  const first = (key, xs) => xs.slice(0, printing ? PRINTED : at.shown[key] || PAGE);
  const odds = id => {
    const d = model.sides[1].get(id);
    return d.rate === null ? "no probability" : "at " + K.rate(d.rate);
  };
  const amountOf = (id, form) => {
    const d = model.sides[1].get(id);
    return d.blank ? "No amount" : form(d.amount);
  };
  /* Warnings about the files themselves. They change what every number means, so every screen shows them. */
  const alerts = () =>
    [...model.alerts, mismatch()]
      .filter(Boolean)
      .map(a => el("p", {className: "flag", role: "note"}, el("strong", {}, "Check the files. "), a));
  /* Where the stage history and the later export disagree, deal by deal. */
  function mismatch() {
    const m = K.agreement(model, at.filter);
    if (!m || m.same) return "";
    const n = (xs, words) => xs.length && xs.length.toLocaleString("en-US") + " " + words;
    return (
      "The forecast comes from the stage history, and it does not fully match the later export. Out of " +
      K.plural(m.all, "open deal") +
      ": " +
      K.list(
        [
          n(m.onlyExport, "only in the export"),
          n(m.onlyHistory, "only in the history"),
          n(m.stage, "in a different stage"),
          n(
            m.amount.filter(id => !m.stage.includes(id)),
            "with a different amount",
          ),
        ].filter(Boolean),
      ) +
      ". " +
      (m.newest < model.current
        ? "The history ends on " + K.date(m.newest, "month") + ". Export both on the same day."
        : "Check that both reports cover the same deals.") +
      (m.share > K.DIFFERENT ? " The forecast is not shown, because it would describe different deals." : "")
    );
  }

  /* ---- Address: every view can be bookmarked ---- */
  function push() {
    const q = new URLSearchParams();
    // By position, not by name, so browser history never holds a customer market or a colleague.
    for (const k of ["market", "owner"]) if (at.filter[k]) q.set(k, model[k + "s"].indexOf(at.filter[k]) + 1);
    if (at.by !== "weighted") q.set("by", at.by);
    if (at.back !== null) q.set("back", at.back);
    if (at.why) q.set("why", at.why);
    const hash = "#" + at.screen + (String(q) ? "?" + q : "");
    if (location.hash !== hash) history.pushState(null, "", hash);
  }
  function pull() {
    const [screen, query] = location.hash.slice(1).split("?"),
      q = new URLSearchParams(query || "");
    at.screen = screen in SCREENS || ["briefing", "files"].includes(screen) ? screen : "overview";
    at.filter = {};
    if (model)
      for (const k of ["market", "owner"]) {
        const name = model[k + "s"][q.get(k) - 1];
        if (name !== undefined) at.filter[k] = name;
      }
    at.by = q.get("by") === "open" ? "open" : "weighted";
    at.back = /^[0-4]$/.test(q.get("back") || "") ? +q.get("back") : null;
    at.why = ["all", "new"].includes(q.get("why")) || q.get("why") in K.REASONS ? q.get("why") : "";
    at.shown = {};
  }

  /* ---- The panel: the deals behind a number ---- */
  function panel(build, fresh) {
    if (fresh) stack = [];
    stack.push(build);
    paint();
    if (!$("panel").open) $("panel").showModal();
    $("panel").scrollTop = 0;
  }
  function paint() {
    const p = $("panel");
    p.replaceChildren(
      el(
        "div",
        {className: "panel"},
        el(
          "div",
          {className: "row"},
          stack.length > 1
            ? el(
                "button",
                {
                  type: "button",
                  className: "plain",
                  onclick: () => {
                    stack.pop();
                    paint();
                  },
                },
                "Back to the list",
              )
            : el("span"),
          el("button", {type: "button", className: "plain", onclick: () => p.close()}, "Close"),
        ),
        stack[stack.length - 1](),
      ),
    );
    p.querySelector("h2").id = "panelTitle";
  }
  function showItems(title, items, note, total) {
    let shown = 50;
    const sorted = items
      .slice()
      .sort((a, b) =>
        a.amount === null
          ? 1
          : b.amount === null
            ? -1
            : K.abs(b.amount) > K.abs(a.amount)
              ? 1
              : K.abs(b.amount) < K.abs(a.amount)
                ? -1
                : a.id < b.id
                  ? -1
                  : 1,
      );
    const counted = K.sum(items.map(x => x.amount || 0n)),
      gap = total === undefined || total === null ? 0n : total - counted;
    panel(
      () => [
        el("h2", {}, title),
        note && el("p", {className: "note"}, note),
        items.length
          ? el(
              "div",
              {className: "scroll", style: "margin-top:14px"},
              el(
                "table",
                {},
                el(
                  "thead",
                  {},
                  el("tr", {}, el("th", {scope: "col"}, "Deal"), el("th", {scope: "col", className: "n"}, model.currency)),
                ),
                el(
                  "tbody",
                  {},
                  sorted.slice(0, shown).map(x => {
                    const d = K.deal(model, x.id);
                    return el(
                      "tr",
                      {},
                      el("td", {}, dealLink(x.id), el("small", {}, place(d))),
                      el("td", {className: "n"}, x.amount === null || x.blank ? "Not known" : K.full(x.amount)),
                    );
                  }),
                ),
                el(
                  "tfoot",
                  {},
                  gap !== 0n &&
                    el("tr", {}, el("td", {}, "Rounding"), el("td", {className: "n"}, (Number(gap) / 100).toFixed(2))),
                  el("tr", {}, el("td", {}, K.plural(items.length, "deal")), el("td", {className: "n"}, K.full(counted + gap))),
                ),
              ),
            )
          : el("p", {style: "margin-top:14px"}, "No deals here."),
        el(
          "div",
          {className: "row more"},
          sorted.length > shown &&
            el(
              "button",
              {
                type: "button",
                className: "plain",
                onclick: () => {
                  shown += 200;
                  paint();
                },
              },
              "Show " + Math.min(200, sorted.length - shown) + " more",
            ),
          items.length > 0 &&
            el(
              "button",
              {
                type: "button",
                className: "plain",
                onclick: () =>
                  save(
                    "deals.csv",
                    K.csv(
                      model,
                      sorted.map(x => x.id),
                    ),
                    "text/csv",
                  ),
              },
              "Save these deals as CSV",
            ),
        ),
      ],
      true,
    );
  }
  function showDeal(id) {
    const fresh = !$("panel").open;
    panel(() => {
      const d = K.deal(model, id),
        rs = K.reasons(model, id),
        say2 = {open: "Open", won: "Won", lost: "Lost"};
      const row = (name, get) => {
        const v = d.pair.map((x, i) => (x ? get(x, d.read[i]) : null));
        if (v.every(x => x === null || x === undefined)) return null;
        const text = v.map(x => (x === null || x === undefined ? "Not in the export" : x)),
          moved = text[0] !== text[1];
        return el(
          "tr",
          {className: moved ? "moved" : ""},
          el("th", {scope: "row"}, name),
          text.map((t, i) => el("td", {className: "n", style: moved && i ? "font-weight:640" : ""}, t)),
        );
      };
      const net = K.view(model, {}).rows.find(r => r.id === id),
        names = K.CAUSES;
      return [
        el("h2", {dir: "auto"}, d.name),
        el("p", {className: "note"}, id + ", " + place(d)),
        rs.length > 0 && [el("h3", {style: "margin:18px 0 4px"}, "Why check it"), why(rs)],
        el("h3", {style: "margin:22px 0 0"}, "Before and after"),
        el(
          "div",
          {className: "scroll"},
          el(
            "table",
            {},
            el(
              "thead",
              {},
              el(
                "tr",
                {},
                el("th", {}, ""),
                [model.previous, model.current].map(x => el("th", {scope: "col", className: "n"}, K.date(x, "short"))),
              ),
            ),
            el(
              "tbody",
              {},
              row("Status", x => say2[x.status]),
              row("Stage", (x, f) => f.stage),
              row("Amount", x => (x.blank ? "Blank" : K.full(x.amount))),
              row("Probability", x => K.rate(x.rate)),
              row("Weighted value", x =>
                K.isOpen(x) ? (K.worth(x) === null || x.blank ? "Not known" : K.full(K.worth(x))) : "0",
              ),
              row("Close date", x => (x.close ? K.date(x.close) : "Not set")),
              model.present.has("category") && row("Forecast category", x => x.category),
              model.present.has("next") && row("Next step", (x, f) => f.next || "None"),
              row("Days in stage", (x, f) => (f.days === null ? null : String(f.days))),
              row("Last activity", (x, f) => f.activity && K.date(f.activity)),
              row("Owner", x => x.owner),
            ),
          ),
        ),
        net &&
          net.effects &&
          Object.keys(net.effects).length > 0 && [
            el("h3", {style: "margin:22px 0 6px"}, "Effect on weighted pipeline"),
            el(
              "ul",
              {className: "why"},
              Object.entries(net.effects).map(([k, v]) => el("li", {}, names[k] + ": " + K.signed(BigInt(v), K.full))),
            ),
          ],
      ];
    }, fresh);
  }
  const showOpen = (filter = at.filter, side = 1) => {
    const v = K.view(model, filter);
    showItems(
      "Open deals, " + K.date(side ? model.current : model.previous, "month"),
      [...model.sides[side]]
        .filter(
          ([, d]) => K.isOpen(d) && (!filter.market || d.market === filter.market) && (!filter.owner || d.owner === filter.owner),
        )
        .map(([id, d]) => ({id, amount: d.amount, blank: d.blank})),
      v.name,
      side ? v.open.end : v.open.start,
    );
  };
  const showWeighted = (filter = at.filter, side = 1) => {
    const v = K.view(model, filter);
    showItems(
      "Weighted value, " + K.date(side ? model.current : model.previous, "month"),
      [...model.sides[side]]
        .filter(
          ([, d]) => K.isOpen(d) && (!filter.market || d.market === filter.market) && (!filter.owner || d.owner === filter.owner),
        )
        .map(([id, d]) => ({id, amount: K.worth(d)})),
      v.name + ". Amount times CRM probability.",
      v.weighted && (side ? v.weighted.end : v.weighted.start),
    );
  };
  const showCause = (c, by, v) =>
    showItems(
      c.label,
      c.items,
      v.name +
        ". Effect on " +
        (by === "open" ? "open" : "weighted") +
        " pipeline, " +
        span() +
        "." +
        (c.key === "won"
          ? " In the later export these deals are recorded at " +
            cash(K.sum(c.items.map(x => model.sides[1].get(x.id).amount))) +
            ". That is the CRM amount, not booked revenue."
          : ""),
      c.amount,
    );
  /* A blank amount is not a change anyone can measure, so changes are shown without those deals, and say so. */
  const blanksOut = part => (part.causes.some(c => c.key === "blank" && c.amount) ? ", not counting blank amounts" : "");
  const showChange = (by, filter, name) => {
    const v = K.view(model, filter),
      all = new Map();
    for (const c of v[by].causes.filter(c => c.key !== "blank"))
      for (const x of c.items) all.set(x.id, (all.get(x.id) || 0n) + x.amount);
    showItems(
      "Change in " + (by === "open" ? "open" : "weighted") + " pipeline",
      [...all].filter(([, a]) => a).map(([id, amount]) => ({id, amount})),
      (name || v.name) + blanksOut(v[by]),
      K.known(v[by]),
    );
  };

  /* ---- Bridge ---- */
  function bridge(v, by, still) {
    const b = v[by];
    if (!b)
      return el(
        "p",
        {className: "note"},
        "Weighted totals are withheld because some open deals have no probability. ",
        still ? "" : el("button", {type: "button", className: "link", onclick: () => go("quality")}, "See which"),
      );
    const steps = [],
      causes = b.causes.slice().sort((x, y) => (x.amount < 0n) - (y.amount < 0n));
    let run = 0n,
      low = 0n,
      high = 0n;
    for (const c of causes) {
      const from = run;
      run += c.amount;
      steps.push([c, from, run]);
      if (run < low) low = run;
      if (run > high) high = run;
    }
    if (b.change < low) low = b.change;
    if (b.change > high) high = b.change;
    const width = Number(high - low) || 1,
      x = n => (100 * Number(n - low)) / width;
    const num = (text, f) => (still ? text : fig(text, f));
    const total = (name, amount, pos, f) => [
      el("div", {className: "name total"}, name),
      el("div", {className: "track total", ariaHidden: "true"}, el("u", {style: "left:" + x(pos) + "%"})),
      el("div", {className: "amount total"}, num(cash(amount), f)),
    ];
    const show = by === "open" ? showOpen : showWeighted;
    return el(
      "div",
      {className: "bridge"},
      total(K.date(model.previous, "month"), b.start, 0n, () => show(at.filter, 0)),
      steps.map(([c, from, to]) => {
        const kind = c.key === "won" ? "won" : c.amount < 0n ? "down" : "up",
          left = from < to ? from : to;
        return [
          el("div", {className: "name"}, c.label, el("small", {}, K.plural(c.items.length, "deal"))),
          el(
            "div",
            {className: "track", ariaHidden: "true"},
            el("u", {className: "base", style: "left:" + x(0n) + "%"}),
            el("b", {
              className: kind,
              style: "left:" + x(left) + "%;width:" + Math.max(0.3, (100 * Number(K.abs(c.amount))) / width) + "%",
            }),
          ),
          el(
            "div",
            {className: "amount " + kind},
            num(change(c.amount), () => showCause(c, by, v)),
          ),
        ];
      }),
      total(K.date(model.current, "month"), b.end, b.change, () => show(at.filter, 1)),
    );
  }
  const bridgeKey = () =>
    el(
      "p",
      {className: "key"},
      [
        ["Added", "--up"],
        ["Removed", "--down"],
        ["Won", "--won"],
      ].map(([t, c]) => el("span", {className: "k", style: "--c:var(" + c + ")"}, t)),
      "Bars show the change only. Each starts where the last one ended.",
    );

  /* ---- Forecast words ---- */
  function speedWord(d) {
    if (!d) return el("span", {className: "note"}, "No history");
    if (d.withheld)
      return el(
        "span",
        {className: "note"},
        {small: "Too few deals", batches: "Batched updates", different: "Different deals"}[d.withheld] || "Too little history",
      );
    return d.caution
      ? el("span", {className: "caution"}, K.percent(d.speed) + ", caution")
      : K.percent(d.speed) + ", normal range";
  }
  function forecastFigure() {
    const f = K.forecastFor(model, at.filter),
      d = f.data;
    if (f.state === "ready")
      return [
        cash(hundred(d.forecast.point)),
        "Planning range " + K.short(hundred(d.forecast.low)) + " to " + K.short(hundred(d.forecast.high)),
      ];
    if (f.state === "caution") {
      if (at.back === null)
        return [
          cur() + K.short(hundred(d.scenario_range.low)) + " to " + K.short(hundred(d.scenario_range.high)),
          "Depends on when deals speed up again",
        ];
      const s = d.scenarios[at.back],
        [low, high] = around(d, s);
      return [cur() + low + " to " + high, "If " + backText(s, true)];
    }
    return [
      "Not shown",
      {
        none: "Needs stage history",
        owner: "Too few deals for one owner",
        withheld:
          (d &&
            {
              small: "Too few deals to be reliable",
              batches: "Stages are updated in batches",
              different: "The history and the export hold different deals",
            }[d.withheld]) ||
          "Too little history",
        missing: "Not in the history file",
      }[f.state],
    ];
  }
  /* Say when the forecast was scaled to fit its own history, and by how much. */
  const corrected = d =>
    d.level === 1
      ? ""
      : " Over the earlier history, uncorrected forecasts ran " +
        K.percent(Math.abs(1 / d.level - 1)) +
        (d.level < 1 ? " too high" : " too low") +
        ", so every forecast here is multiplied by " +
        d.level.toFixed(2) +
        ".";
  /* A caution can open by chance. Say how often it has been open, so one line on the chart is not read as proof. */
  function pastCautions(d) {
    const weeks = d.weekly_speed.filter(x => x.caution).length;
    return weeks
      ? " The caution was open in " +
          weeks +
          " of these " +
          K.plural(d.weekly_speed.length, "week") +
          ". In simulated tests it also opened about once every year and a half with nothing wrong."
      : "";
  }
  /* A scenario is the middle of a range, never a promise: give or take the usual miss of past forecasts. */
  const around = (d, s) =>
    [1 - d.track_record.usual_miss, 1 + d.track_record.usual_miss].map(k => K.short(hundred(s.forecast * k)));
  const backText = (s, mid) =>
    s.weeks === 0
      ? mid
        ? "normal speed is already back"
        : "It is back already"
      : s.weeks === null
        ? mid
          ? "normal speed does not return in 60 days"
          : "Not in the next 60 days"
        : (mid ? "normal speed returns on " : "From ") + K.date(s.normal_from, "month");

  /* ---- Screens ---- */
  /* Whether past forecasts leaned one way. A steady lean is worth more attention than the average miss. */
  function lean(d) {
    const total = k => d.track_record.weeks.reduce((s, x) => s + x[k], 0),
      share = total("actual") ? total("forecast") / total("actual") - 1 : 0;
    return {
      share,
      words: "ran " + K.percent(Math.abs(share)) + (share > 0 ? " too high" : " too low"),
      large: Math.abs(share) >= 0.1,
    };
  }
  /* The largest deals have their own caution, because a slowdown among a few of them barely moves the count of all deals.
     Once the main caution is open, only the forecast screen repeats it. */
  function largeDeals(d, everywhere) {
    const big = d && (everywhere || !d.caution) && d.large_deals;
    return (
      big &&
      big.caution &&
      el(
        "p",
        {className: "flag", role: "note"},
        el("strong", {}, "Large deals have slowed. "),
        "Deals of " +
          cash(hundred(big.from)) +
          " or more made " +
          big.moved +
          " of the " +
          big.expected.toFixed(0) +
          " moves expected in the last four weeks." +
          (d.caution ? "" : " Deals as a whole look normal, so the forecast may be too high."),
      )
    );
  }
  /* Name a steady discount. The forecast allows for one only when it is being scaled to its own past results. */
  function discounts(d) {
    const gap = Math.abs(1 - d.closes_at);
    return (
      gap >= 0.05 &&
      el(
        "p",
        {className: "flag", role: "note"},
        el("strong", {}, "Won deals close " + (d.closes_at < 1 ? "below" : "above") + " their recorded amount. "),
        "They were won for " +
          K.percent(d.closes_at) +
          " of the amount in the CRM the week before. " +
          (d.level !== 1
            ? "The forecast is scaled to its own past results, which already allows for this."
            : d.closes_at < 1
              ? "The forecast does not take that off, which on its own makes it about " + K.percent(1 / d.closes_at - 1) + " too high."
              : "The forecast does not add that, which on its own makes it too low."),
      )
    );
  }
  /* One overall speed hides a stop in the last stage alone. The rule is `signing` in outlook.py. */
  function signingStopped(d) {
    const last = d.caution && d.signing;
    return (
      last &&
      last.stopped &&
      el(
        "p",
        {className: "flag", role: "note"},
        el("strong", {}, "Signing has almost stopped. "),
        d.stages[d.stages.length - 1].name.replace(/\+/g, " + ") +
          " moved " +
          K.plural(last.moved, "deal") +
          " in four weeks, against " +
          last.expected.toFixed(0) +
          " expected, while earlier stages ran at " +
          K.percent(last.others) +
          " of normal. These forecasts use one speed for every stage.",
      )
    );
  }
  function figures(still) {
    const v = K.view(model, at.filter),
      [big, small] = forecastFigure(),
      w = v.weighted,
      d = K.forecastFor(model, at.filter).data;
    const record =
      !still && d && d.track_record
        ? ". Rebuilt past forecasts missed by " +
          K.percent(d.track_record.average_error) +
          " on average" +
          (lean(d).large ? " and " + lean(d).words + " in total" : "")
        : "";
    const num = (t, f) => (still ? t : fig(t, f));
    return el(
      "dl",
      {className: "figures"},
      el(
        "div",
        {},
        el("dt", {}, "Open pipeline"),
        el(
          "dd",
          {},
          num(cash(v.open.end), () => showOpen()),
        ),
        el(
          "dd",
          {},
          K.known(v.open) ? num(change(K.known(v.open)), () => showChange("open", at.filter)) : "No change",
          blanksOut(v.open) + ", " + K.plural(v.count.end, "deal"),
        ),
      ),
      el(
        "div",
        {},
        el("dt", {}, "Weighted by CRM probability"),
        el("dd", {}, w ? num(cash(w.end), () => showWeighted()) : "Withheld"),
        el(
          "dd",
          {},
          w
            ? [K.known(w) ? num(change(K.known(w)), () => showChange("weighted", at.filter)) : "No change", blanksOut(w)]
            : model.present.has("probability")
              ? "Some deals have no probability"
              : "No probability column in the files",
        ),
      ),
      el(
        "div",
        {},
        el("dt", {}, "60-day bookings from open deals"),
        el("dd", {}, still ? big : fig(big, () => go("forecast"), big + ". Open the forecast")),
        el("dd", {}, small + record),
      ),
      !still && dealsFigure(),
    );
  }
  /* How many deals need someone today, beside the money. The briefing lists them instead. */
  function dealsFigure() {
    const u = K.urgency(model, at.filter);
    return el(
      "div",
      {},
      el("dt", {}, "Deals to check"),
      el(
        "dd",
        {},
        u.now
          ? fig(u.now.toLocaleString("en-US"), () => go("deals", {why: ""}), K.plural(u.now, "urgent deal") + ". Show them")
          : "0",
      ),
      el(
        "dd",
        {},
        u.now ? (u.fresh.length ? u.fresh.length.toLocaleString("en-US") : "None") + " new since " + K.date(model.previous, "month") : "Nothing urgent",
      ),
    );
  }
  /* What to know before trusting the figures above: a slowdown, and open deals with a gap. */
  function cautions(warning) {
    const n = new Set(K.quality(model, at.filter).flatMap(c => c.ids)).size;
    return (
      (warning || n > 0) &&
      el(
        "p",
        {className: "notice" + (warning ? " slow" : "")},
        warning && el("strong", {}, warning + " "),
        n > 0 && K.plural(n, "open deal") + (n === 1 ? " has" : " have") + " something missing or doubtful. ",
        n > 0 && el("button", {type: "button", className: "link", onclick: () => go("quality")}, "See the data checks"),
      )
    );
  }
  /* Is the urgent list the same one as last time? A review that repeats itself should say so. */
  function repeats() {
    const u = K.urgency(model, at.filter),
      day = K.date(model.previous, "month"),
      out = [];
    if (u.now)
      out.push(
        !u.fresh.length
          ? (u.now === 1 ? "The urgent deal was" : "All " + u.now.toLocaleString("en-US") + " urgent deals were") +
              " already urgent on " +
              day +
              "."
          : u.fresh.length.toLocaleString("en-US") +
              " of " +
              K.plural(u.now, "urgent deal") +
              (u.fresh.length === 1 ? " is" : " are") +
              " new since " +
              day +
              ".",
      );
    if (u.settled)
      out.push(
        K.plural(u.settled, "other") +
          (u.settled === 1 ? " has" : " have") +
          " stopped meeting the rule since then, which does not prove the problem was solved.",
      );
    return out.join(" ");
  }
  function actList(items) {
    return el(
      "ul",
      {className: "act"},
      items.map(x => {
        const d = K.deal(model, x.id);
        return el(
          "li",
          {},
          el("div", {}, dealLink(x.id), el("small", {className: "note"}, " " + place(d))),
          el("div", {className: "n"}, amountOf(x.id, cash), el("small", {}, odds(x.id))),
          why(x.reasons),
        );
      }),
    );
  }
  function marketRows(still) {
    return model.markets
      .filter(m => !at.filter.market || m === at.filter.market)
      .map(m => {
        const f = {...at.filter, market: m},
          v = K.view(model, f),
          d = model.forecast && !at.filter.owner && K.forecastFor(model, {market: m}).data;
        const u = still ? null : K.urgency(model, f).now;
        return {
          m,
          v,
          row: el(
            "tr",
            {},
            el(
              "th",
              {scope: "row"},
              still
                ? m
                : el(
                    "button",
                    {type: "button", className: "fig", onclick: () => go(at.screen, {filter: f}), ariaLabel: "Show only " + m},
                    m,
                  ),
            ),
            el("td", {className: "n"}, K.short(v.open.end)),
            el(
              "td",
              {className: "n " + (v.weighted ? tone(K.known(v.weighted)) : "")},
              v.weighted ? K.signed(K.known(v.weighted)) : "Withheld",
            ),
            model.forecast && !at.filter.owner && el("td", {}, speedWord(d)),
            !still &&
              el(
                "td",
                {className: "n wide"},
                u
                  ? el(
                      "button",
                      {
                        type: "button",
                        className: "fig",
                        onclick: () => go("deals", {filter: f, why: ""}),
                        ariaLabel: K.plural(u, "urgent deal") + " in " + m,
                      },
                      u.toLocaleString("en-US"),
                    )
                  : "0",
              ),
          ),
        };
      })
      .sort((a, b) => (b.v.open.end > a.v.open.end ? 1 : -1))
      .map(x => x.row);
  }
  const marketTable = still =>
    table(
      [
        "Market",
        {t: "Open, " + model.currency, n: 1},
        {t: "Weighted change", n: 1},
        ...(model.forecast && !at.filter.owner ? ["Deal speed"] : []),
        ...(still ? [] : [{t: "Urgent", n: 1, wide: 1}]),
      ],
      marketRows(still),
      "Markets",
    );

  const draws = {
    overview() {
      const h = K.story(model, at.filter),
        v = K.view(model, at.filter),
        check = K.toCheck(model, at.filter),
        w = v.weighted && K.known(v.weighted);
      return [
        el("h1", {}, h.title),
        h.lead && el("p", {className: "lead"}, h.lead),
        figures(),
        cautions(h.warning),
        largeDeals(K.forecastFor(model, at.filter).data),
        alerts(),
        section(
          w === null
            ? "Why the open pipeline moved"
            : w < 0n
              ? "Why the weighted value fell"
              : w > 0n
                ? "Why the weighted value rose"
                : "What moved",
          null,
          bridge(v, v.weighted ? "weighted" : "open"),
          bridgeKey(),
        ),
        el(
          "div",
          {className: model.markets.length > 1 ? "split" : ""},
          section(
            "Priority checks for the pipeline meeting",
            check.length > 3 && "The 3 largest.",
            check.length ? actList(check.slice(0, 3)) : el("p", {}, "No open deal needs checking."),
            check.length > 3 &&
              el(
                "button",
                {type: "button", className: "plain more", onclick: () => go("deals", {why: ""})},
                check.filter(urgent).length > 3
                  ? "See all " + check.filter(urgent).length.toLocaleString("en-US") + " urgent deals"
                  : "See all " + check.length.toLocaleString("en-US") + " deals to check",
              ),
          ),
          model.markets.length > 1 &&
            section("Markets", at.filter.market ? null : "Choose one to filter every screen.", marketTable()),
        ),
      ];
    },
    moved() {
      const by = at.by,
        story = K.story(model, at.filter),
        v = K.view(model, at.filter),
        b = v[by],
        net = new Map();
      if (b) for (const c of b.causes) for (const x of c.items) net.set(x.id, (net.get(x.id) || 0n) + x.amount);
      const rows = [...net].filter(([, a]) => a).sort((x, y) => (K.abs(y[1]) > K.abs(x[1]) ? 1 : -1));
      const side = (kind, names) =>
        section(
          "By " + kind,
          null,
          table(
            [kind === "market" ? "Market" : "Owner", {t: "Before", n: 1}, {t: "Now", n: 1}, {t: "Change", n: 1}],
            names
              .map(n => {
                const f = {...at.filter, [kind]: n},
                  s = K.view(model, f)[by];
                return s && (s.start || s.end)
                  ? {
                      s,
                      row: el(
                        "tr",
                        {},
                        el(
                          "th",
                          {scope: "row"},
                          el(
                            "button",
                            {
                              type: "button",
                              className: "fig",
                              onclick: () => go("moved", {filter: f}),
                              ariaLabel: "Show only " + n,
                            },
                            n,
                          ),
                        ),
                        el("td", {className: "n"}, K.short(s.start)),
                        el("td", {className: "n"}, K.short(s.end)),
                        el(
                          "td",
                          {className: "n " + tone(s.change)},
                          s.change ? fig(K.signed(s.change), () => showChange(by, f)) : "0",
                        ),
                      ),
                    }
                  : null;
              })
              .filter(Boolean)
              .sort((x, y) => (K.abs(y.s.change) > K.abs(x.s.change) ? 1 : -1))
              .map(x => x.row),
            "Change by " + kind,
          ),
        );
      return [
        el(
          "h1",
          {},
          b
            ? (by === "open" ? "Open pipeline" : "Weighted pipeline") +
                (K.known(b) ? (K.known(b) > 0n ? " rose " : " fell ") + cur() + K.short(K.abs(K.known(b))) : " did not change") +
                blanksOut(b)
            : "Weighted pipeline is withheld",
        ),
        el(
          "p",
          {className: "lead"},
          "From " +
            span() +
            ". " +
            (by === "open" ? "Every deal at its full amount." : "Each deal at its amount times its CRM probability."),
        ),
        el(
          "div",
          {className: "chips", style: "margin-top:24px", role: "group", ariaLabel: "Measure", id: "measure"},
          [
            ["weighted", "Weighted value"],
            ["open", "Open value"],
          ].map(([k, t]) =>
            el("button", {type: "button", id: "by-" + k, ariaPressed: String(by === k), onclick: () => stay({by: k})}, t),
          ),
        ),
        alerts(),
        section(
          "What added and what removed",
          by === "weighted" && story.why.filter(s => s !== story.warning).join(" "),
          bridge(v, by),
          b && bridgeKey(),
        ),
        b &&
          section(
            "Every deal that moved",
            K.plural(rows.length, "deal") + ", largest first.",
            rows.length
              ? table(
                  ["Deal", "What changed", {t: "Effect, " + model.currency, n: 1}],
                  first("moved", rows).map(([id, a]) => {
                    const d = K.deal(model, id);
                    return el(
                      "tr",
                      {},
                      el("td", {}, dealLink(id), el("small", {}, place(d))),
                      el(
                        "td",
                        {},
                        b.causes
                          .filter(c => c.items.some(x => x.id === id && x.amount))
                          .map(c => c.label)
                          .join(", "),
                      ),
                      el(
                        "td",
                        {className: "n " + (model.sides[1].get(id)?.status === "won" ? "won" : tone(a))},
                        K.signed(a, K.full),
                      ),
                    );
                  }),
                  "Deals that moved",
                )
              : el("p", {}, "Nothing moved."),
            more("moved", rows.length),
          ),
        b &&
          el(
            "div",
            {className: "split"},
            !at.filter.market && model.markets.length > 1 && side("market", model.markets),
            !at.filter.owner && side("owner", model.owners),
          ),
      ];
    },
    forecast() {
      const f = K.forecastFor(model, at.filter),
        d = f.data,
        name = at.filter.market || "the whole business";
      const others =
        model.forecast &&
        !at.filter.owner &&
        !at.filter.market &&
        Object.keys(model.forecast.markets).length > 1 &&
        section(
          "By market",
          "Each market is forecast from its own history, so the parts do not add up exactly to the total. Markets where fewer than 10 deals a week are expected to move are not forecast.",
          table(
            ["Market", "Deal speed", {t: "Next 60 days, " + model.currency, n: 1}],
            Object.keys(model.forecast.markets)
              .map(m => [m, K.forecastFor(model, {market: m}).data])
              .map(([m, x]) =>
                el(
                  "tr",
                  {},
                  el(
                    "th",
                    {scope: "row"},
                    el(
                      "button",
                      {
                        type: "button",
                        className: "fig",
                        onclick: () => go("forecast", {filter: {market: m}}),
                        ariaLabel: "Show only " + m,
                      },
                      m,
                    ),
                  ),
                  el("td", {}, speedWord(x)),
                  el(
                    "td",
                    {className: "n"},
                    x.withheld
                      ? "Not shown"
                      : x.caution
                        ? K.short(hundred(x.scenario_range.low)) + " to " + K.short(hundred(x.scenario_range.high))
                        : K.short(hundred(x.forecast.low)) + " to " + K.short(hundred(x.forecast.high)),
                  ),
                ),
              ),
            "Forecast by market",
          ),
        );
      if (f.state === "none")
        return [
          el("h1", {}, "The forecast needs stage history"),
          el(
            "p",
            {className: "lead"},
            "Two exports show what changed. They cannot show how fast deals usually move, so there is no honest forecast to give yet.",
          ),
          section(
            "What to add",
            null,
            el(
              "ul",
              {className: "points"},
              el("li", {}, "A CRM history report with one row for every stage or amount change."),
              el(
                "li",
                {},
                "At least 74 weeks of it. The first 48 teach the model what normal looks like, and the last 26 test it.",
              ),
              el(
                "li",
                {},
                "Every deal that changed in that time, whenever it was created. Leaving out older deals makes normal look faster than it is.",
              ),
              el("li", {}, "A market column, if you want a forecast for each market."),
            ),
            el("p", {style: "margin-top:16px"}, "The tested forecasting engine runs in Python, on your own computer:"),
            el(
              "pre",
              {tabIndex: 0},
              el(
                "code",
                {},
                "revenue-app --previous last-week.csv --current this-week.csv \\\n  --dates " +
                  model.previous +
                  " " +
                  model.current +
                  ' \\\n  --history stage-history.csv \\\n  --stages "Discovery,Demo,Proposal,Negotiation" --output app.html',
              ),
            ),
            el("p", {className: "note", style: "margin-top:12px"}, "It saves a copy of this app with the forecast filled in."),
          ),
        ];
      if (f.state === "owner")
        return [
          el("h1", {}, "No forecast for one owner"),
          el(
            "p",
            {className: "lead"},
            "One person's deals are too few to tell a slow month from bad luck. The forecast works for the whole business and for larger markets.",
          ),
          el(
            "p",
            {className: "more"},
            el(
              "button",
              {
                type: "button",
                className: "plain",
                onclick: () => go("forecast", {filter: at.filter.market ? {market: at.filter.market} : {}}),
              },
              "Show " + (at.filter.market || "the whole business"),
            ),
          ),
        ];
      if (f.state === "missing")
        return [
          el("h1", {}, name + " is not in the history file"),
          el("p", {className: "lead"}, "Check that both exports and the history use the same market names."),
        ];
      if (f.state === "withheld")
        return [
          el(
            "h1",
            {},
            d.withheld === "different"
              ? "The history and the export hold different deals"
              : d.withheld === "batches"
                ? "Stage dates are too bunched to forecast " + name
                : "Too little evidence to forecast " + name,
          ),
          el(
            "p",
            {className: "lead"},
            d.withheld === "different"
              ? mismatch()
              : d.withheld === "small"
                ? "About " +
                  d.moves.toFixed(0) +
                  " deals are expected to move forward each week. At that size, a normal quiet fortnight looks the same as a real slowdown. A forecast needs about " +
                  d.needed +
                  "."
                : d.reason + ".",
          ),
          at.filter.market &&
            el(
              "p",
              {className: "more"},
              el(
                "button",
                {type: "button", className: "plain", onclick: () => go("forecast", {filter: {}})},
                "Show the whole business",
              ),
            ),
          others,
        ];
      const leaning = lean(d);
      const rec = d.track_record,
        slow = f.state === "caution",
        top = Math.max(...d.scenarios.map(s => s.forecast)) || 1,
        s = d.sensitivity;
      const [big] = forecastFigure();
      const pick =
        slow &&
        section(
          "When will normal speed return?",
          "The data cannot answer this. Your team might. Choose the date you believe.",
          el(
            "fieldset",
            {className: "dates"},
            el("legend", {className: "live"}, "Normal speed returns"),
            el(
              "label",
              {},
              el("input", {
                type: "radio",
                name: "back",
                id: "back",
                checked: at.back === null,
                onchange: () => stay({back: null}),
              }),
              el("span", {}, "I don't know"),
              el("i", {style: "visibility:hidden"}),
              el(
                "span",
                {className: "n"},
                K.short(hundred(d.scenario_range.low)) + "\u2013" + K.short(hundred(d.scenario_range.high)),
              ),
            ),
            d.scenarios.map((x, i) =>
              el(
                "label",
                {},
                el("input", {
                  type: "radio",
                  name: "back",
                  id: "back" + i,
                  checked: at.back === i,
                  onchange: () => stay({back: i}),
                }),
                el("span", {}, backText(x)),
                el("i", {style: "width:" + (100 * x.forecast) / top + "%", ariaHidden: "true"}),
                el("span", {className: "n"}, K.short(hundred(x.forecast))),
              ),
            ),
          ),
          el(
            "p",
            {className: "note", style: "margin-top:12px"},
            "Each date keeps today's speed until then, and normal speed after. These are what-ifs, not promises. Each number is the middle of a range, give or take the usual miss of " +
              K.percent(rec.usual_miss) +
              ". In the first weeks of a sudden stop, results can fall below all of them. Check the last stage under Where are deals stuck.",
          ),
        );
      const until = K.due(model, at.filter, d.until),
        within = rec.weeks.filter(
          x => x.forecast > 0 && Math.abs(x.actual - x.forecast) / x.forecast <= rec.usual_miss + 5e-5,
        ).length;
      return [
        el(
          "h1",
          {},
          slow
            ? (at.filter.market || "Deals") +
                (at.filter.market ? " is" : " are") +
                " moving at " +
                K.percent(d.speed) +
                " of normal speed"
            : (at.filter.market ? at.filter.market + " is" : "Deals are") + " moving at a normal pace",
        ),
        el(
          "p",
          {className: "lead"},
          slow
            ? "The caution has been open since " +
                K.date(d.caution_since, "month") +
                ". One number would hide the main question, so there is one forecast for each recovery date."
            : "No unusual shortfall in recent weeks. The forecast allows for how fast deals are moving, how many are being lost and what won deals close for.",
        ),
        el(
          "p",
          {className: "note", style: "margin-top:30px"},
          "Expected bookings by " +
            K.date(d.until) +
            ", from deals open now" +
            (at.back !== null && slow ? ", if " + backText(d.scenarios[at.back], true) : ""),
        ),
        el("p", {className: "big", id: "answer"}, big),
        !slow &&
          el(
            "p",
            {className: "note"},
            "Planning range: " +
              cur() +
              K.short(hundred(d.forecast.low)) +
              " to " +
              K.short(hundred(d.forecast.high)) +
              ". Wide enough to have held at least 8 in 10 recent forecasts. It is not an 80% chance, and it fails when conditions change.",
          ),
        until.weighted !== null &&
          el(
            "p",
            {className: "note", style: "margin-top:14px"},
            "Your CRM's probabilities put " +
              cash(until.weighted) +
              " on the " +
              K.plural(until.count, "deal") +
              " due by then. This forecast uses how deals have actually moved instead.",
          ),
        signingStopped(d),
        largeDeals(d, true),
        discounts(d),
        alerts(),
        pick,
        el(
          "div",
          {className: "split"},
          section(
            "How good were past forecasts?",
            "These are rebuilt today from the history, not saved at the time. The last " +
              rec.forecasts +
              " whose 60 days are over missed by " +
              K.percent(rec.average_error) +
              " on average, and " +
              within +
              " of them by " +
              K.percent(rec.usual_miss) +
              " or less. " +
              (Math.abs(leaning.share) < 0.01
                ? "Added up, they came out about right."
                : "Added up, they " + leaning.words + ".") +
              (leaning.large && leaning.share > 0
                ? " The forecast counts deals, so it runs high when large deals win less often or more slowly than small ones. Allow for that before you use it."
                : "") +
              corrected(d),
            recordChart(d),
          ),
          section(
            "Where are deals stuck?",
            "The last four weeks.",
            table(
              ["Stage", {t: "Moved", n: 1}, {t: "Expected", n: 1}, {t: "Speed", n: 1}],
              d.stages.map(x =>
                el(
                  "tr",
                  {},
                  el("th", {scope: "row"}, x.name),
                  el("td", {className: "n"}, String(x.moved)),
                  el("td", {className: "n"}, x.expected.toFixed(0)),
                  el("td", {className: "n"}, x.expected >= 1 ? K.percent(x.moved / x.expected) : "Too few"),
                ),
              ),
            ),
          ),
        ),
        section(
          "How fast are deals moving?",
          "Deals moved forward each week, against the number expected from their stage, their wait so far and the time of quarter." +
            pastCautions(d),
          speedChart(d),
        ),
        others,
        section(
          "Before you rely on this",
          null,
          el(
            "ul",
            {className: "points"},
            el(
              "li",
              {},
              "With about " +
                s.expected_moves_per_week.toFixed(0) +
                " deals expected to move each week, the caution usually needs speed to stay below " +
                K.percent(s.speed_noticed) +
                " for a month. A milder slowdown can pass unnoticed.",
            ),
            el("li", {}, "Late CRM updates look the same as a slowdown. Check that first."),
            el("li", {}, "Deals created after " + K.date(d.as_of, "month") + " are not in the forecast."),
            el(
              "li",
              {},
              "Those " +
                rec.forecasts +
                " past forecasts overlap, so they say much less than " +
                rec.forecasts +
                " separate tests would. In simulated tests on smaller businesses, the average miss was 23% even in steady conditions.",
            ),
            el(
              "li",
              {},
              "The method was tested on simulated businesses and three public datasets. In two real shutdowns the warning worked, and a single corrected forecast did not. It has not been tested on real B2B sales.",
            ),
          ),
        ),
      ];
    },
    deals() {
      const all = K.toCheck(model, at.filter),
        counts = {};
      for (const x of all) for (const r of x.reasons) counts[r.key] = (counts[r.key] || 0) + 1;
      const serious = all.filter(urgent),
        fresh = new Set(K.urgency(model, at.filter).fresh),
        chosen =
          at.why === "new" && fresh.size
            ? "new"
            : at.why && at.why !== "all" && counts[at.why]
              ? at.why
              : at.why === "all" || !serious.length
                ? "all"
                : "";
      const rows =
          chosen === "all"
            ? all
            : chosen === "new"
              ? serious.filter(x => fresh.has(x.id))
              : chosen
                ? all.filter(x => x.reasons.some(r => r.key === chosen))
                : serious,
        worth = K.sum(serious.map(x => x.amount));
      return [
        el(
          "h1",
          {},
          serious.length
            ? K.plural(serious.length, "deal") +
                " worth " +
                cur() +
                K.short(worth) +
                (serious.length === 1 ? " needs" : " need") +
                " attention now"
            : all.length
              ? "Nothing urgent, " + K.plural(all.length, "deal") + " to look at"
              : "No open deal needs checking",
        ),
        el(
          "p",
          {className: "lead"},
          "Urgent means the close date has passed, or a deal forecast as Commit or Best Case has no next step. It is a prompt to check, not a predicted loss. " +
            repeats(),
        ),
        alerts(),
        all.length > 0 &&
          section(
            "Deals to check",
            null,
            el(
              "div",
              {className: "chips", role: "group", ariaLabel: "Reason"},
              serious.length > 0 &&
                el(
                  "button",
                  {type: "button", id: "why-", ariaPressed: String(!chosen), onclick: () => stay({why: ""})},
                  "Urgent " + serious.length.toLocaleString("en-US"),
                ),
              fresh.size > 0 &&
                el(
                  "button",
                  {type: "button", id: "why-new", ariaPressed: String(chosen === "new"), onclick: () => stay({why: "new"})},
                  "New since " + K.date(model.previous, "month") + " " + fresh.size.toLocaleString("en-US"),
                ),
              el(
                "button",
                {type: "button", id: "why-all", ariaPressed: String(chosen === "all"), onclick: () => stay({why: "all"})},
                "All " + all.length.toLocaleString("en-US"),
              ),
              Object.keys(K.REASONS)
                .filter(k => counts[k])
                .map(k =>
                  el(
                    "button",
                    {type: "button", id: "why-" + k, ariaPressed: String(chosen === k), onclick: () => stay({why: k})},
                    K.REASONS[k] + " " + counts[k].toLocaleString("en-US"),
                  ),
                ),
            ),
            el(
              "div",
              {className: "stack"},
              table(
                ["Deal", "Why check it", {t: "Amount, " + model.currency, n: 1}],
                first("deals", rows).map(x => {
                  const d = K.deal(model, x.id);
                  return el(
                    "tr",
                    {},
                    el("td", {}, dealLink(x.id), el("small", {}, place(d))),
                    el("td", {}, why(x.reasons)),
                    el("td", {className: "n"}, amountOf(x.id, K.full), el("small", {}, odds(x.id))),
                  );
                }),
                "Deals to check",
              ),
            ),
            el(
              "div",
              {className: "row noprint"},
              more("deals", rows.length),
              el(
                "button",
                {
                  type: "button",
                  className: "plain more",
                  onclick: () =>
                    save(
                      "deals-to-check.csv",
                      K.csv(
                        model,
                        rows.map(x => x.id),
                      ),
                      "text/csv",
                    ),
                },
                "Save this list as CSV",
              ),
            ),
          ),
      ];
    },
    quality() {
      const checks = K.quality(model, at.filter),
        found = checks.filter(c => c.ids.length),
        v = K.view(model, at.filter),
        a = K.agreement(model, at.filter),
        off = checks.filter(c => c.skipped);
      const touched = new Set(found.flatMap(c => c.ids)).size;
      return [
        el(
          "h1",
          {},
          touched
            ? K.plural(touched, "open deal") + (touched === 1 ? " has" : " have") + " something missing or doubtful"
            : "Nothing missing or doubtful was found",
        ),
        el(
          "p",
          {className: "lead"},
          K.plural(v.count.end, "open deal") +
            " checked" +
            (at.filter.market || at.filter.owner ? " for " + v.name : "") +
            ". These checks find gaps. They cannot tell you whether an amount or a probability is true.",
        ),
        alerts(),
        a &&
          a.same &&
          el(
            "p",
            {className: "flag", style: "border-color:var(--ink);background:var(--wash)"},
            "\u2713 The stage history and the later export hold the same " +
              K.plural(v.count.end, "open deal") +
              ", worth " +
              cash(v.open.end) +
              ". Every ID, stage and amount matches.",
          ),
        section(
          "How the files were read",
          null,
          el(
            "ul",
            {className: "points"},
            K.stageReadings(model).map(x => el("li", {}, "Read as " + x.status + ": " + x.names.join(", ") + ".")),
            [...model.notes.filter(n => !model.alerts.includes(n)), ...K.historyNotes(model)].map(n => el("li", {}, n)),
          ),
        ),
        section(
          "Checks",
          null,
          table(
            ["Check", {t: "Open deals", n: 1}, "Why it matters"],
            checks.map(c =>
              el(
                "tr",
                {},
                el("th", {scope: "row"}, c.name),
                el(
                  "td",
                  {className: "n"},
                  c.skipped
                    ? "Not checked"
                    : c.ids.length
                      ? fig(c.ids.length.toLocaleString("en-US"), () =>
                          showItems(
                            c.name,
                            c.ids.map(id => {
                              const {amount, blank} = model.sides[1].get(id);
                              return {id, amount, blank};
                            }),
                            c.fix,
                          ),
                        )
                      : "None",
                ),
                el("td", {}, c.skipped ? "The exports have no column for this." : c.fix),
              ),
            ),
            "Data checks",
          ),
          off.length > 0 && el("p", {className: "note more"}, "Checks marked as not checked are not a pass."),
        ),
        section(
          "How the numbers are made",
          null,
          el(
            "ul",
            {className: "points"},
            el("li", {}, "Weighted value is amount times CRM probability. Your CRM's probabilities are used as they are."),
            el("li", {}, "When a deal's size and probability both change, the effect is split so the order does not matter."),
            el(
              "li",
              {},
              "Every total is recalculated from its deals before it is shown. If one does not add up, the page shows an error and no numbers.",
            ),
            el(
              "li",
              {},
              "The maths, tests and published pass marks are in the ",
              el(
                "a",
                {href: "https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine", rel: "noopener"},
                "project repository",
              ),
              ".",
            ),
          ),
        ),
      ];
    },
    briefing() {
      const h = K.headline(model, at.filter),
        v = K.view(model, at.filter),
        check = K.toCheck(model, at.filter),
        f = K.forecastFor(model, at.filter),
        found = K.quality(model, at.filter).filter(c => c.ids.length),
        a = K.agreement(model, at.filter);
      const d = f.data,
        sheet = el(
          "article",
          {className: "sheet"},
          el(
            "p",
            {className: "stamp"},
            "Pipeline briefing" +
              (at.filter.market || at.filter.owner ? ", " + v.name : "") +
              ". " +
              span() +
              "." +
              (simulated ? " Simulated business." : ""),
          ),
          el("h1", {}, h.title),
          h.why.length > 0 && el("p", {className: "lead"}, h.why.join(" ")),
          figures(true),
          largeDeals(d),
          alerts(),
          section(
            "What moved the " + (v.weighted ? "weighted value" : "open pipeline"),
            null,
            bridge(v, v.weighted ? "weighted" : "open", true),
          ),
          f.state === "caution" &&
            section(
              "Forecast by recovery date, give or take " + K.percent(d.track_record.usual_miss),
              null,
              table(
                [
                  "Normal speed returns",
                  ...d.scenarios.map(x => ({
                    t: x.weeks === 0 ? "Already" : x.weeks === null ? "Not in 60 days" : K.date(x.normal_from, "short"),
                    n: 1,
                  })),
                ],
                [
                  el(
                    "tr",
                    {},
                    el("th", {scope: "row"}, "Next 60 days, " + model.currency),
                    d.scenarios.map((x, i) =>
                      el(
                        "td",
                        {className: "n", style: at.back === i ? "font-weight:680;text-decoration:underline" : ""},
                        K.short(hundred(x.forecast)),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          check.length > 0 &&
            section(
              "Priority checks for the pipeline meeting",
              null,
              table(
                ["Deal", "Why", {t: "Amount, " + model.currency, n: 1}],
                check.slice(0, 5).map(x => {
                  const d = K.deal(model, x.id);
                  return el(
                    "tr",
                    {},
                    el("th", {scope: "row"}, el("span", {dir: "auto"}, d.name), el("small", {}, place(d))),
                    el("td", {}, x.reasons.map(r => r.text).join(". ")),
                    el("td", {className: "n"}, amountOf(x.id, K.short) + " " + odds(x.id)),
                  );
                }),
                "Priority checks",
              ),
            ),
          el(
            "div",
            {className: model.markets.length > 1 && !at.filter.market ? "split" : ""},
            model.markets.length > 1 && !at.filter.market && section("Markets", null, marketTable(true)),
            section(
              "How far to trust this",
              null,
              el(
                "ul",
                {className: "points"},
                a &&
                  el(
                    "li",
                    {},
                    a.same
                      ? "The forecast and the pipeline use the same open deals."
                      : "The stage history and the export do not match exactly.",
                  ),
                !d && el("li", {}, "No forecast is shown. " + forecastFigure()[1] + "."),
                found.slice(0, 4).map(c => el("li", {}, c.name + ": " + K.plural(c.ids.length, "open deal") + ".")),
                d &&
                  !d.withheld &&
                  el("li", {}, "Rebuilt past forecasts missed by " + K.percent(d.track_record.average_error) + " on average."),
                el("li", {}, "CRM probabilities are used as recorded."),
              ),
            ),
          ),
        );
      return [
        el(
          "div",
          {className: "row noprint", style: "margin-bottom:28px"},
          el("button", {type: "button", className: "solid", onclick: () => print()}, "Print or save as PDF"),
          el(
            "button",
            {
              type: "button",
              className: "plain",
              onclick: () =>
                save(
                  "pipeline-briefing-" + model.current + ".html",
                  '<!doctype html><html lang="en"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; font-src data:"><title>Pipeline briefing</title><style>' +
                    document.querySelector("style").textContent +
                    '</style><main class="wrap">' +
                    sheet.outerHTML +
                    "</main></html>",
                  "text/html",
                ),
            },
            "Save the page",
          ),
          el("button", {type: "button", className: "link", onclick: () => go("overview")}, "Back to the overview"),
        ),
        sheet,
      ];
    },
  };

  /* ---- Charts. Each has a table for anyone who cannot use the picture. ---- */
  function chart(draw, name, heads, rows) {
    const box = el("div", {className: "chart"});
    const fill = () => {
      const w = Math.max(280, Math.round(box.clientWidth || 600));
      if (box.dataset.w !== String(w)) {
        box.dataset.w = w;
        const s = draw(w, box);
        s.setAttribute("role", "img");
        s.setAttribute("aria-label", name);
        box.replaceChildren(s);
      }
    };
    new ResizeObserver(fill).observe(box);
    return [
      box,
      el(
        "details",
        {},
        el("summary", {}, "Show the numbers"),
        table(
          heads,
          rows.map(r =>
            el(
              "tr",
              {},
              r.map((c, i) => el("td", {className: i ? "n" : ""}, c)),
            ),
          ),
          name,
        ),
      ),
    ];
  }
  function tips(box, node, x, y, text) {
    const off = () => box.querySelector(".tip")?.remove();
    node.addEventListener("pointerenter", () => {
      off();
      const t = el("div", {className: "tip"}, text);
      box.append(t);
      const half = t.offsetWidth / 2;
      t.style.left = Math.min(Math.max(x, half), box.clientWidth - half) + "px";
      t.style.top = y - 6 + "px";
    });
    node.addEventListener("pointerleave", off);
  }
  const speedChart = d =>
    chart(
      (w, box) => {
        const xs = d.weekly_speed,
          h = 200,
          left = 46,
          base = 168,
          step = (w - left) / xs.length,
          top = Math.max(1.5, ...xs.map(x => x.moved / x.expected)),
          y = r => base - (150 * r) / top;
        const every = Math.ceil(xs.length / (w < 520 ? 4 : 7));
        return svg(
          "svg",
          {viewBox: `0 0 ${w} ${h}`},
          xs.map((x, i) => {
            const r = x.moved / x.expected,
              bar = svg("rect", {
                x: left + i * step + 1.5,
                y: y(r),
                width: Math.max(2, step - 4),
                height: Math.max(1, base - y(r)),
                fill: x.caution ? "#d5121e" : "#8e8e95",
              });
            const hit = svg("rect", {x: left + i * step, y: 10, width: step, height: base - 10, fill: "transparent"});
            tips(
              box,
              hit,
              left + (i + 0.5) * step,
              y(r),
              K.date(x.friday, "short") + ": " + x.moved + " moved, " + x.expected.toFixed(0) + " expected",
            );
            return [bar, hit];
          }),
          svg("line", {
            x1: left,
            x2: w,
            y1: y(1),
            y2: y(1),
            stroke: "#111113",
            "stroke-dasharray": "5 4",
            "pointer-events": "none",
          }),
          svg("line", {x1: left, x2: w, y1: base, y2: base, stroke: "#111113"}),
          [
            [1, "100%"],
            [0, "0%"],
          ].map(([v, t]) => svg("text", {x: left - 8, y: y(v) + 4, "text-anchor": "end"}, t)),
          xs.map((x, i) =>
            i % every === 0 && w - (left + i * step) > 100
              ? svg("text", {x: left + i * step, y: base + 21}, K.date(x.friday, "short"))
              : null,
          ),
          svg("text", {x: w, y: base + 21, "text-anchor": "end"}, K.date(xs[xs.length - 1].friday, "short")),
        );
      },
      "Deals moving forward each week as a share of normal",
      ["Week ending", {t: "Moved", n: 1}, {t: "Expected", n: 1}, {t: "Caution", n: 1}],
      d.weekly_speed.map(x => [K.date(x.friday), String(x.moved), x.expected.toFixed(1), x.caution ? "Open" : "Quiet"]),
    ).concat(
      d.weekly_speed.some(x => x.caution)
        ? el(
            "p",
            {className: "key"},
            el("span", {className: "k", style: "--c:#d5121e"}, "Caution open"),
            el("span", {className: "k", style: "--c:#8e8e95"}, "No caution"),
          )
        : [],
    );
  const recordChart = d =>
    chart(
      (w, box) => {
        const xs = d.track_record.weeks,
          h = 220,
          left = 52,
          right = w - 74,
          base = 188,
          top = Math.max(...xs.flatMap(x => [x.forecast, x.actual])) * 1.05 || 1,
          y = v => base - (172 * v) / top,
          x = i => left + ((right - left) * i) / Math.max(1, xs.length - 1);
        const line = (k, color, dash) =>
          svg("polyline", {
            points: xs.map((p, i) => x(i) + "," + y(p[k])).join(" "),
            fill: "none",
            stroke: color,
            "stroke-width": 2.5,
            "stroke-dasharray": dash,
          });
        const ends = [
          ["forecast", "Forecast", "#6b6b72"],
          ["actual", "Actual", "#111113"],
        ]
          .map(([k, t, c]) => ({t, c, y: y(xs[xs.length - 1][k]) + 4}))
          .sort((a, b) => a.y - b.y);
        ends[1].y = Math.max(ends[1].y, ends[0].y + 16);
        return svg(
          "svg",
          {viewBox: `0 0 ${w} ${h}`},
          [0, top / 2, top].map(v => [
            svg("line", {x1: left, x2: right, y1: y(v), y2: y(v), stroke: v ? "#e9e9eb" : "#111113"}),
            svg("text", {x: left - 8, y: y(v) + 4, "text-anchor": "end"}, K.short(hundred(v))),
          ]),
          line("forecast", "#8e8e95", "6 4"),
          line("actual", "#111113", "none"),
          ends.map(e => svg("text", {x: right + 8, y: e.y, style: "fill:" + e.c + ";font-weight:640"}, e.t)),
          xs.map((p, i) => {
            const hit = svg("rect", {
              x: x(i) - (right - left) / xs.length / 2,
              y: 8,
              width: (right - left) / xs.length,
              height: base - 8,
              fill: "transparent",
            });
            tips(
              box,
              hit,
              x(i),
              y(Math.max(p.forecast, p.actual)),
              K.date(p.friday, "short") + ": forecast " + K.short(hundred(p.forecast)) + ", actual " + K.short(hundred(p.actual)),
            );
            return hit;
          }),
          svg("text", {x: left, y: base + 21}, K.date(xs[0].friday, "short")),
          svg("text", {x: right, y: base + 21, "text-anchor": "end"}, K.date(xs[xs.length - 1].friday, "short")),
        );
      },
      "Past 60-day forecasts against actual revenue",
      ["Forecast made", {t: "Forecast", n: 1}, {t: "Actual", n: 1}],
      d.track_record.weeks.map(x => [K.date(x.friday), K.full(hundred(x.forecast)), K.full(hundred(x.actual))]),
    );

  /* ---- Reading files ---- */
  const files = [{}, {}],
    ask = {currency: "AED", order: "", scale: "", dots: "", status: {}};
  let problems = [];
  function accept(i, name, table, day) {
    const map = C.guess(table.headers),
      found = /(20\d\d)[-_.]?(\d\d)[-_.]?(\d\d)/.exec(name);
    files[i] = {
      name,
      table,
      map,
      extra: K.guessExtra(table.headers, map),
      date: day || (found && C.isoDate(found.slice(1).join("-")) ? found.slice(1).join("-") : files[i].date || ""),
    };
    problems = [];
    const seen = files.flatMap(f => (f.table ? C.currencies(f.table, f.map) : [])).find(c => C.CURRENCIES.includes(c));
    if (seen) ask.currency = seen;
  }
  const ready = () => files.every(f => f.table);
  function questions() {
    const out = {order: null, scale: false, dots: false, stages: [], unsure: []};
    if (!ready()) return out;
    try {
      out.order = C.dateOrder(files.flatMap(f => C.column(f.table, f.map, "close") || []));
    } catch (e) {
      problems = [e.message];
      out.order = "dmy";
    }
    out.scale = C.scales(
      files.map(f => f.table),
      files.map(f => f.map),
    ).includes(null);
    out.dots = C.dotted(
      files.map(f => f.table),
      files.map(f => f.map),
    );
    out.stages = [...new Set(files.flatMap(f => C.stages(f.table, f.map.stage)))].sort();
    out.unsure = C.unsureStages(out.stages);
    return out;
  }
  function build(forecast) {
    const q = questions(),
      order = q.order || ask.order;
    if (problems.length) return false;
    if (!order) {
      problems = ["Choose the date format. These close dates could be read either way."];
      return false;
    }
    let r;
    try {
      r = K.open({
        tables: files.map(f => f.table),
        maps: files.map(f => f.map),
        extras: files.map(f => f.extra),
        dates: files.map(f => f.date),
        currency: ask.currency,
        status: ask.status,
        order,
        scale: q.scale ? ask.scale : "",
        dots: q.dots ? ask.dots : "",
        forecast,
      });
    } catch (e) {
      problems = ["The totals did not reconcile, so nothing is shown. " + e.message];
      return false;
    }
    problems = r.errors;
    if (!r.model) return false;
    model = r.model;
    return true;
  }
  /* Say so before a long calculation, and let the browser paint it. Small files go straight through. */
  const painted = () => new Promise(r => requestAnimationFrame(() => setTimeout(r)));
  async function busy(rows, work) {
    if (rows > LARGE) {
      const text = "Working through " + rows.toLocaleString("en-US") + " rows\u2026";
      $("busy").textContent = text;
      $("busy").hidden = false;
      say(text);
      await painted();
    }
    try {
      work();
    } finally {
      $("busy").hidden = true;
    }
  }
  async function load(i, file) {
    if (file.size > 1e6) {
      $("busy").textContent = "Reading " + file.name + "\u2026";
      $("busy").hidden = false;
      await painted();
    }
    try {
      accept(i, file.name, C.parse(C.decode(await file.arrayBuffer())));
    } catch (e) {
      files[i] = {
        date: files[i].date,
        problem: file.name + ": " + (e instanceof C.InputError ? e.message : "This file could not be read."),
      };
      problems = [];
    }
    $("busy").hidden = true;
    draw();
  }
  draws.files = () => {
    const q = questions(),
      missing = ready() ? C.FIELDS.filter(f => f.required && files.some(x => !x.map[f.key])) : [];
    const stage = s =>
      el(
        "label",
        {className: "field"},
        s || "(blank)",
        pick(
          ask.status[s] || C.guessStatus(s),
          [...(C.guessStatus(s) ? [] : [["", "Choose\u2026"]]), ["open", "Open"], ["won", "Won"], ["lost", "Lost"]],
          v => (ask.status[s] = v),
        ),
      );
    const zone = (f, i) => {
      const input = el("input", {
          type: "file",
          accept: ".csv,.txt,.tsv,text/csv",
          onchange: () => {
            if (input.files[0]) load(i, input.files[0]);
          },
        }),
        when = i ? "Later export" : "Earlier export";
      const drop = el(
        "label",
        {className: "drop" + (f.table ? " done" : "")},
        input,
        el("strong", {}, f.table ? f.name : "Choose the " + when.toLowerCase()),
        el("small", {}, f.table ? K.plural(f.table.rows.length, "row") + ". Click to replace." : "CSV, or drop it here"),
      );
      drop.ondragover = e => {
        e.preventDefault();
        drop.classList.add("over");
      };
      drop.ondragleave = () => drop.classList.remove("over");
      drop.ondrop = e => {
        e.preventDefault();
        if (e.dataTransfer.files[0]) load(i, e.dataTransfer.files[0]);
      };
      return el(
        "div",
        {},
        drop,
        el(
          "label",
          {className: "field"},
          when + " was taken on",
          el("input", {
            type: "date",
            value: f.date || "",
            onchange: e => {
              f.date = e.target.value;
            },
          }),
        ),
      );
    };
    const pick = (value, options, set, name) => {
      const s = el(
        "select",
        {
          ariaLabel: name || "",
          onchange: () => {
            set(s.value);
            problems = [];
            draw();
          },
        },
        options.map(([v, t]) => new Option(t, v)),
      );
      s.value = value || "";
      return s;
    };
    const wrong = [...files.map(f => f.problem).filter(Boolean), ...problems];
    return [
      el("h1", {}, "Compare two exports of the same report"),
      el(
        "p",
        {className: "lead"},
        "Export your pipeline report twice, a week or more apart, with won and lost deals included. You will see what moved, which deals to check and what is missing.",
      ),
      el(
        "p",
        {className: "note", style: "margin-top:14px"},
        el("strong", {}, "Your files stay in this browser tab."),
        " The page cannot send anything out. It also works offline once saved.",
      ),
      el("div", {className: "two"}, files.map(zone)),
      ready() &&
        section(
          "Check how the files are read",
          "Matched by name. Change any that are wrong.",
          el(
            "div",
            {className: "grid"},
            el(
              "label",
              {className: "field"},
              "Currency",
              pick(
                ask.currency,
                C.CURRENCIES.map(c => [c, c]),
                v => (ask.currency = v),
              ),
            ),
            q.order === null &&
              el(
                "label",
                {className: "field"},
                "Date format",
                pick(
                  ask.order,
                  [
                    ["", "Choose\u2026"],
                    ["dmy", "Day first (28/12/2026)"],
                    ["mdy", "Month first (12/28/2026)"],
                  ],
                  v => (ask.order = v),
                ),
              ),
            q.scale &&
              el(
                "label",
                {className: "field"},
                "A probability of 1 means",
                pick(
                  ask.scale,
                  [
                    ["", "Choose\u2026"],
                    ["fraction", "100%"],
                    ["percent", "1%"],
                  ],
                  v => (ask.scale = v),
                ),
              ),
            q.dots &&
              el(
                "label",
                {className: "field"},
                "An amount of 50.000 means",
                pick(
                  ask.dots,
                  [
                    ["", "Choose\u2026"],
                    ["thousands", "50,000"],
                    ["decimal", "50"],
                  ],
                  v => (ask.dots = v),
                ),
              ),
          ),
          q.unsure.length > 0 &&
            el(
              "div",
              {id: "unsure"},
              el("h3", {style: "margin-top:22px"}, "Are these deals still open?"),
              el(
                "p",
                {className: "note"},
                "The stage names below do not say. A lost deal counted as won or open would change every total.",
              ),
              el("div", {className: "grid"}, q.unsure.map(stage)),
            ),
          missing.length > 0 &&
            el(
              "p",
              {className: "caution", style: "margin-top:18px"},
              "Not found: " + K.list(missing.map(f => f.label.toLowerCase())) + ". Choose the columns below.",
            ),
          el(
            "details",
            {
              open: notesOpen ?? missing.length > 0,
              ontoggle: e => {
                if (e.target.open !== missing.length > 0 || notesOpen !== null) notesOpen = e.target.open;
              },
            },
            el("summary", {}, "Columns and stages"),
            table(
              ["Field", "Earlier file", "Later file"],
              [...C.FIELDS.map(f => [f, "map"]), ...K.EXTRA.map(f => [f, "extra"])].map(([f, kind]) =>
                el(
                  "tr",
                  {},
                  el("th", {scope: "row"}, f.label + (f.required ? "" : " (optional)")),
                  files.map((x, i) =>
                    el(
                      "td",
                      {},
                      pick(
                        x[kind][f.key],
                        [["", "Not in this file"], ...x.table.headers.filter(Boolean).map(h => [h, h])],
                        v => {
                          if (v) x[kind][f.key] = v;
                          else delete x[kind][f.key];
                        },
                        f.label + (i ? ", later file" : ", earlier file"),
                      ),
                    ),
                  ),
                ),
              ),
            ),
            q.stages.length > 40
              ? el("p", {className: "note more"}, "More than 40 different stages. Check that the stage column is right.")
              : el("div", {className: "grid"}, q.stages.filter(s => C.guessStatus(s)).map(stage)),
          ),
        ),
      wrong.length > 0 &&
        el(
          "div",
          {className: "errors", role: "alert"},
          el("strong", {}, "Fix these first"),
          el(
            "ul",
            {},
            wrong.map(p => el("li", {}, p)),
          ),
        ),
      ready() &&
        el(
          "p",
          {className: "more"},
          el(
            "button",
            {
              type: "button",
              className: "solid",
              onclick: () =>
                busy(Math.max(...files.map(f => f.table.rows.length)), () => {
                  const built = files.every(f => f.built);
                  if (build(built ? data.forecast : null)) {
                    simulated = built && data.simulated;
                    at.filter = {};
                    at.back = null;
                    go("overview");
                  } else {
                    draw();
                    document.querySelector(".errors")?.scrollIntoView({block: "center"});
                  }
                }),
            },
            "Show what moved",
          ),
        ),
    ];
  };

  /* ---- Page ---- */
  function draw(moved) {
    if (at.screen !== "files" && !model) at.screen = "files";
    const main = $("view"),
      keep = !moved && document.activeElement?.id;
    let body;
    try {
      body = draws[at.screen]();
    } catch (e) {
      body = [
        el("h1", {}, "These numbers do not add up"),
        el(
          "p",
          {className: "lead"},
          "Nothing is shown, because a total did not match its deals. " +
            e.message +
            ". Please report this with the column names of your export.",
        ),
      ];
    }
    main.replaceChildren();
    add(main, [body]);
    const hero = el("div", {className: "hero"}); // the opening statement sits on black, with the header
    while (main.firstElementChild?.matches("h1,.lead,.figures,.big,.note")) hero.append(main.firstElementChild);
    if (hero.childElementCount) main.prepend(hero);
    if (hero.querySelector(".figures")) hero.classList.add("cards");
    const shell = model && at.screen !== "files";
    $("rail").hidden = !shell;
    $("source").textContent = shell ? (simulated ? "Simulated software company. " : "Your exports. ") + span() : "";
    $("toFiles").hidden = at.screen === "files";
    $("toBrief").hidden = !shell || at.screen === "briefing";
    $("toDemo").hidden = !data.files || (simulated && at.screen !== "files");
    $("toDemo").textContent = data.simulated ? "Back to the demo" : "Back to your report";
    document.title = (shell ? (SCREENS[at.screen] || "Briefing") + " \u00b7 " : "") + "Revenue Intelligence";
    if (shell) {
      const n = K.toCheck(model, at.filter).filter(urgent).length;
      $("tabs").replaceChildren(
        ...Object.entries(SCREENS).map(([k, t]) => {
          const q = new URLSearchParams(at.filter);
          const a = el(
            "a",
            {
              href: "#" + k + (String(q) ? "?" + q : ""),
              onclick: e => {
                if (e.metaKey || e.ctrlKey || e.shiftKey) return;
                e.preventDefault();
                go(k);
              },
            },
            el("span", {className: "long"}, t),
            el("span", {className: "brief"}, SHORT[k]),
            k === "deals" && n > 0 && el("i", {}, n.toLocaleString("en-US")),
          );
          if (k === at.screen) a.setAttribute("aria-current", "page");
          return a;
        }),
      );
      const tab = $("tabs").querySelector("[aria-current]");
      if (tab) $("tabs").scrollLeft = tab.offsetLeft - $("tabs").offsetLeft - 16;
      for (const k of ["market", "owner"]) {
        const s = $(k);
        s.replaceChildren(
          new Option(k === "market" ? "All markets" : "All owners", ""),
          ...model[k + "s"].map(v => new Option(v, v)),
        );
        s.value = at.filter[k] || "";
      }
      $("market").parentElement.hidden = model.markets.length < 2;
      $("owner").parentElement.hidden = !model.owners.length;
      $("clear").hidden = !at.filter.market && !at.filter.owner;
    }
    if (moved) {
      scrollTo(0, 0);
      main.focus({preventScroll: true});
      say((SCREENS[at.screen] || "") + ". " + (main.querySelector("h1")?.textContent || ""));
    } else if (keep) $(keep)?.focus();
  }
  /* Your files live in this tab only, so a refresh loses them. Let the browser ask first. */
  addEventListener("beforeunload", e => {
    if (files.some(f => f && f.table && !f.built)) e.preventDefault();
  });
  function demo() {
    if (!data.files) return false;
    data.files.forEach((f, i) => {
      accept(i, f.name, C.parse(f.text), f.date);
      files[i].built = true;
    });
    Object.assign(ask, {order: "", scale: "", dots: "", status: {}});
    if (!build(data.forecast)) return false;
    simulated = data.simulated;
    return true;
  }
  for (const k of ["market", "owner"])
    $(k).onchange = () => {
      const f = {...at.filter};
      if ($(k).value) f[k] = $(k).value;
      else delete f[k];
      const y = scrollY;
      at.filter = f;
      at.back = null;
      at.shown = {};
      push();
      draw();
      scrollTo(0, Math.min(y, 0));
      $(k).focus();
      say("Showing " + K.label(f) + ". " + $("view").querySelector("h1").textContent);
    };
  $("filters").onsubmit = e => e.preventDefault();
  $("clear").onclick = () => {
    at.filter = {};
    at.back = null;
    push();
    draw();
    $("market").focus();
  };
  $("toFiles").onclick = () => {
    if (simulated) {
      files[0] = {};
      files[1] = {};
      problems = [];
    }
    go("files");
  };
  $("toDemo").onclick = () => {
    problems = [];
    if (demo()) {
      at.filter = {};
      at.back = null;
      go("overview");
    }
  };
  $("toBrief").onclick = () => go("briefing");
  $("panel").addEventListener("click", e => {
    if (e.target === $("panel")) $("panel").close();
  });
  for (const [event, on] of [
    ["beforeprint", true],
    ["afterprint", false],
  ])
    addEventListener(event, () => {
      if (model && ["moved", "deals"].includes(at.screen)) {
        printing = on;
        draw();
      }
    });
  addEventListener("popstate", () => {
    if ($("panel").open) $("panel").close();
    pull();
    draw(true);
  });
  const started = (() => {
    try {
      return demo();
    } catch (e) {
      problems = ["The files in this page could not be read. " + e.message];
      return false;
    }
  })();
  pull();
  if (!started) at.screen = "files";
  draw();
})();
