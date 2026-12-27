"""Use the app the way a person would, in a real browser. Skipped where Chrome or Playwright is missing."""
import csv
import io
import json
from pathlib import Path
import re
import shutil
import time

import pytest

from revenue_engine import app

sync = pytest.importorskip("playwright.sync_api")
CHROME = next((p for n in ("google-chrome", "google-chrome-stable", "chrome") if (p := shutil.which(n))), None)
pytestmark = pytest.mark.skipif(CHROME is None, reason="Chrome is not installed")

APP = (Path(__file__).resolve().parents[1] / "docs/index.html").as_uri()
SCREENS = ("overview", "moved", "moved?by=open", "forecast", "deals", "quality", "briefing")
HEAD = "Opportunity ID,Opportunity Name,Opportunity Owner,Billing Country,Stage,Amount,Probability (%),Close Date,Next Step\n"


@pytest.fixture(scope="module")
def browser():
    with sync.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME)
        yield b
        b.close()


@pytest.fixture
def tab(browser):
    """A page that fails the test on any error or any request beyond the file itself."""
    context = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    page, wrong = context.new_page(), []
    page.on("pageerror", lambda e: wrong.append(str(e)))
    page.on("console", lambda m: wrong.append(m.text) if m.type in ("error", "warning") else None)
    page.on("request", lambda r: wrong.append(r.url) if not r.url.startswith(("file:", "data:", "blob:")) else None)
    page.on("dialog", lambda d: wrong.append("dialog"))
    page.goto(APP)
    yield page
    context.close()
    assert wrong == []


def visit(tab, where):
    """Names in `where` are for the reader of the test. The address itself holds only each one's place in the menu."""
    for key, name in re.findall(r"(market|owner)=([^&]+)", where):
        names = tab.eval_on_selector_all(f"#{key} option", "xs => xs.map(x => x.value)")
        if name.replace("+", " ") in names:
            where = where.replace(f"{key}={name}", f"{key}={names.index(name.replace('+', ' '))}")
    tab.evaluate("h => { location.hash = h; }", where)
    tab.wait_for_function("h => location.hash === '#' + h", arg=where)


def money(text):
    """The number in "−AED 1.25M", with how far rounding may have moved it."""
    m = re.search(r"([−+]?)(?:[A-Z]{3}\s)?([−+]?)([\d,.]+)([kM]?)", text)
    scale = {"": 1, "k": 1e3, "M": 1e6}[m[4]]
    digits = len(m[3].split(".")[1]) if "." in m[3] else 0
    return (-1 if "−" in m[1] + m[2] else 1) * float(m[3].replace(",", "")) * scale, scale * 10 ** -digits / 2 + 1


def panel_total(tab):
    more = tab.locator("dialog button", has_text=re.compile(r"^Show \d+ more"))
    while more.count():
        more.first.click()
    cells = tab.eval_on_selector_all("dialog tbody tr td:last-child", "xs => xs.map(x => x.textContent)")
    foot = tab.eval_on_selector_all("dialog tfoot tr", "xs => xs.map(x => [...x.children].map(c => c.textContent))")
    value = lambda t: float(t.replace("−", "-").replace("+", "").replace(",", ""))
    gap = value(foot[0][1]) if foot[0][0] == "Rounding" else 0
    return len(cells), sum(map(value, cells)) + gap, value(foot[-1][1]), int(re.match(r"[\d,]+", foot[-1][0])[0].replace(",", ""))


@pytest.mark.parametrize("where", ["", "market=Saudi+Arabia", "market=Qatar", "owner=Dana+T.", "market=Kuwait&owner=Yusuf+D."])
def test_every_number_opens_deals_that_add_up_to_it(tab, where):
    opened = 0
    for screen in ("overview", "moved", "moved?by=open", "quality"):
        visit(tab, screen + (("&" if "?" in screen else "?") + where if where else ""))
        for i in range(tab.locator("main .fig").count()):
            figure = tab.locator("main .fig").nth(i)
            if not figure.get_attribute("aria-label", timeout=10000) or "Show the deals" not in figure.get_attribute("aria-label"):
                continue  # a filter, a deal name or a link to another screen
            text = figure.inner_text()
            figure.click()
            rows, added, total, counted = panel_total(tab)
            assert rows == counted and abs(added - total) <= 0.02 + rows * 0.5, (screen, text)  # rows are shown in whole units
            shown, margin = money(text)
            assert abs((rows if screen == "quality" else total) - shown) <= margin, (screen, text, total)
            tab.keyboard.press("Escape")
            assert not tab.locator("dialog[open]").count()
            opened += 1
    assert opened >= 10


@pytest.mark.parametrize("size", [(1440, 900), (820, 1100), (390, 844), (320, 640)])
def test_no_screen_is_wider_than_the_window(tab, size):
    tab.set_viewport_size({"width": size[0], "height": size[1]})
    for screen in (*SCREENS, "files", "forecast?market=Qatar", "forecast?owner=Dana+T.", "forecast?market=United+Arab+Emirates"):
        visit(tab, screen)
        tab.wait_for_timeout(60)
        assert tab.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, screen
        assert tab.locator("h1").count() == 1 and "undefined" not in tab.inner_text("body") and "NaN" not in tab.inner_text("body")


def test_recovery_date_changes_the_forecast_without_moving_the_page(tab):
    visit(tab, "forecast")
    assert " to " in tab.inner_text("#answer")
    tab.locator("#back4").scroll_into_view_if_needed()
    before = tab.evaluate("scrollY")
    for i in range(5):
        tab.locator(f"#back{i}").check()
        row = tab.locator("label", has=tab.locator(f"#back{i}")).locator(".n").inner_text()
        low, high = (money(x)[0] for x in tab.inner_text("#answer").split(" to "))
        miss = int(re.search(r"usual miss of (\d+)%", tab.inner_text("main"))[1]) / 100
        middle, margin = money(row)
        assert low < middle < high  # a scenario is never shown as one bare number
        assert abs(low - middle * (1 - miss)) <= middle * .006 + 2 * margin and abs(high - middle * (1 + miss)) <= middle * .006 + 2 * margin
    assert tab.evaluate("scrollY") == before and tab.evaluate("document.activeElement.id") == "back4"
    tab.keyboard.press("ArrowUp")
    assert tab.locator("#back3").is_checked()
    visit(tab, "overview?back=3")
    for screen in ("overview", "briefing"):
        visit(tab, screen + "?back=3")
        shown = tab.inner_text(".figures")
        assert "If normal speed returns on" in shown and re.search(r"AED\s[\d.]+M to [\d.]+M", shown)


def test_a_recovery_date_never_carries_over_to_another_market(tab):
    """It is a belief about one group of deals. The menu used to clear it and the market table did not."""
    for choose in (lambda: tab.select_option("#market", "Saudi Arabia"), lambda: tab.get_by_role("button", name="Show only Saudi Arabia").click()):
        visit(tab, "forecast?back=1")
        assert tab.locator("#back1").is_checked()
        choose()
        assert "market=5" in tab.url and "Saudi" not in tab.url and "back" not in tab.url and tab.locator("#back").is_checked()


def test_the_first_screen_says_how_far_to_trust_it(tab):
    text = tab.inner_text("main").replace("\xa0", " ")
    assert "Rebuilt past forecasts missed by 9% on average" in text and "104 open deals have something missing or doubtful" in text
    assert "Saudi Arabia is moving at 37% of normal speed, so its forecast depends on when that recovers." in tab.inner_text("main .notice.slow")
    assert re.search(r"Deals to check\s*30\s*None new since 11 December", text)
    assert tab.locator(".act > li").count() == 3 and "The 3 largest." in text
    tab.get_by_role("button", name="See all 30 urgent deals").click()
    said = tab.inner_text("main")
    assert "All 30 urgent deals were already urgent on 11 December. 3 others have stopped meeting the rule since then, which does not prove the problem was solved." in said
    visit(tab, "overview")
    assert re.search(r"AED 317k\s*at 25%", text)
    rows = tab.locator("table[aria-label=Markets] tbody tr")
    urgent = [rows.nth(i).locator("td").last.inner_text() for i in range(rows.count())]
    assert sum(map(int, urgent)) == 30
    tab.get_by_role("button", name="7 urgent deals in Saudi Arabia").click()
    assert tab.inner_text("h1").startswith("7 deals") and "market=5" in tab.url and "Saudi" not in tab.url
    visit(tab, "forecast")
    text = tab.inner_text("main").replace("\xa0", " ")
    assert "Your CRM's probabilities put AED 10.16M on the 419 deals due by then" in text
    assert "15 of them by 16% or less" in text and "37% to 46%" not in text


@pytest.mark.parametrize("caution", [True, False])
def test_large_deals_have_their_own_warning(browser, tmp_path, caution):
    """It must reach the first screen and the briefing when the main caution is quiet, and still print on one page."""
    text = Path(app.__file__).resolve().parents[2].joinpath("docs/index.html").read_text(encoding="utf-8")
    start = text.index(">", text.index('id="data"')) + 1
    data = json.loads(text[start:text.index("</script>", start)])
    whole = data["forecast"]["all"]
    assert whole["large_deals"]["caution"]
    whole["caution"] = caution
    whole["signing"] = {"stopped": True, "moved": 1, "expected": 19.2, "others": 0.71}
    copy = tmp_path / "page.html"
    copy.write_text(text[:start] + json.dumps(data).replace("<", "\\u003c") + text[text.index("</script>", start):], encoding="utf-8")
    for screen, shown in (("overview", not caution), ("briefing", not caution), ("forecast", True)):
        page = browser.new_page()
        page.goto(copy.as_uri() + "#" + screen)
        page.locator("main h1").first.wait_for()
        said = page.locator("main").inner_text().replace("\xa0", " ")
        assert ("Large deals have slowed. Deals of AED 127k or more made 38 of the 56 moves" in said) == shown, screen
        assert ("so the forecast may be too high" in said) == (shown and not caution), screen
        assert ("Signing has almost stopped. Contract moved 1 deal in four weeks, against 19 expected" in said) == (caution and screen == "forecast"), screen
        if screen == "briefing":
            assert len(re.findall(rb"/Type\s*/Page\b", page.pdf(prefer_css_page_size=True))) == 1
        page.close()


@pytest.mark.parametrize("scale, said", [(1.0, ""), (1.4, "too high in total"), (0.6, "too low in total")])
def test_forecasts_that_lean_one_way_say_so_on_the_first_screen(browser, tmp_path, scale, said):
    """Past forecasts are rescaled in a copy of the page, and the lean is worked out here from the same numbers."""
    text = Path(app.__file__).resolve().parents[2].joinpath("docs/index.html").read_text(encoding="utf-8")
    start = text.index(">", text.index('id="data"')) + 1
    data = json.loads(text[start:text.index("</script>", start)])
    record = find(data, "track_record")
    for week in record["weeks"]:
        week["forecast"] = round(week["forecast"] * scale)
    lean = sum(w["forecast"] for w in record["weeks"]) / sum(w["actual"] for w in record["weeks"]) - 1
    copy = tmp_path / "page.html"
    copy.write_text(text[:start] + json.dumps(data).replace("<", "\\u003c") + text[text.index("</script>", start):], encoding="utf-8")
    page = browser.new_page()
    page.goto(copy.as_uri())
    shown = page.locator("main .figures").first.inner_text()
    if said:
        assert f"ran {abs(100 * lean):.0f}% {said}" in shown
    else:
        assert abs(lean) < 0.1 and "in total" not in shown
    page.evaluate("location.hash = 'forecast'")
    page.get_by_text("How good were past forecasts?").wait_for()
    assert ("The forecast counts deals" in page.locator("main").inner_text()) == (scale > 1)
    page.close()


def test_a_scaled_forecast_says_so_and_does_not_count_the_discount_twice(browser, tmp_path):
    text = Path(app.__file__).resolve().parents[2].joinpath("docs/index.html").read_text(encoding="utf-8")
    start = text.index(">", text.index('id="data"')) + 1
    page = browser.new_page()
    for level, closes_at, said, unsaid in ((0.8, 0.78, ("ran 25% too high, so every forecast here is multiplied by 0.80", "already allows for this"), "does not take that off"),
                                           (1.0, 0.93, ("does not take that off, which on its own makes it about 8% too high",), "multiplied by")):
        data = json.loads(text[start:text.index("</script>", start)])
        whole = find(data, "all")
        whole["level"], whole["closes_at"] = level, closes_at
        copy = tmp_path / f"page{level}.html"
        copy.write_text(text[:start] + json.dumps(data).replace("<", "\\u003c") + text[text.index("</script>", start):], encoding="utf-8")
        page.goto(copy.as_uri() + "#forecast")
        page.get_by_text("How good were past forecasts?").wait_for()
        shown = page.locator("main").inner_text()
        assert all(s in shown for s in said) and unsaid not in shown
    page.close()


def find(data, key):
    """The first value stored under a key, at any depth."""
    if isinstance(data, dict):
        if key in data:
            return data[key]
        data = data.values()
    elif not isinstance(data, list):
        return None
    return next((v for v in (find(x, key) for x in data) if v is not None), None)


def test_won_deals_are_never_called_booked_revenue(tab):
    visit(tab, "overview")
    tab.get_by_role("button", name=re.compile("AED\\s465k")).click()
    assert re.search(r"recorded at AED\s700k\. That is the CRM amount, not booked revenue", tab.inner_text("dialog"))


def test_filters_stay_on_every_screen_and_in_the_address(tab):
    tab.select_option("#market", "Saudi Arabia")
    for name in ("What moved", "Forecast", "Deals to check", "Data quality"):
        tab.locator("nav a", has_text=name).click()
        assert "market=5" in tab.url and "Saudi" not in tab.url and tab.locator("#market").input_value() == "Saudi Arabia"
    address = tab.url
    tab.goto("about:blank")
    tab.goto(address)
    assert tab.locator("#market").input_value() == "Saudi Arabia"
    tab.click("#clear")
    assert "market" not in tab.url
    tab.go_back()
    assert tab.locator("#market").input_value() == "Saudi Arabia"
    visit(tab, "nonsense?market=Atlantis&back=99&why=x")
    assert tab.locator("#market").input_value() == ""


def test_keyboard_alone_can_reach_a_deal_and_come_back(tab):
    first = tab.locator("main .fig").first
    first.focus()
    tab.keyboard.press("Enter")
    assert tab.locator("dialog[open]").count()
    tab.locator("dialog tbody .fig").first.focus()
    tab.keyboard.press("Enter")
    assert "Before and after" in tab.inner_text("dialog")
    tab.locator("dialog button", has_text="Back to the list").press("Enter")
    assert tab.locator("dialog tfoot").count()
    tab.keyboard.press("Escape")
    assert tab.evaluate("document.activeElement.className") == "fig"


@pytest.mark.parametrize("where", ["", "?market=Saudi+Arabia", "?market=Qatar", "?market=United+Arab+Emirates", "?owner=Dana+T."])
def test_briefing_is_one_printed_page_and_saves_on_its_own(tab, browser, where, tmp_path):
    visit(tab, "briefing" + where)
    if "Forecast by recovery date" in tab.inner_text("main"):
        assert "Forecast by recovery date, give or take" in tab.inner_text("main")
    pdf = tab.pdf(prefer_css_page_size=True)
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 1
    with tab.expect_download() as saved:
        tab.click("text=Save the page")
    path = tmp_path / saved.value.suggested_filename
    saved.value.save_as(path)
    assert "<script" not in path.read_text(encoding="utf-8")
    copy = browser.new_page()
    copy.goto(path.as_uri())
    assert copy.inner_text("h1") == tab.inner_text("h1")
    copy.close()


@pytest.mark.parametrize("where", ["", "?market=United+Arab+Emirates"])
def test_opening_sentence_agrees_with_the_chart_below_it(tab, where):
    """Both views once credited the wins for a fall that was mostly lost deals."""
    visit(tab, "overview" + where)
    first = tab.inner_text("main .lead")
    visit(tab, "briefing" + where)
    full = tab.inner_text(".sheet .lead")
    visit(tab, "moved" + where)
    lead, chart = tab.inner_text("main section >> nth=0"), tab.inner_text("main")
    said = re.search(r"The largest cause was deals lost: −AED\s(\S+) across (\d+) deals\. One deal, “Palmpoint Industries, Risk”, was AED\s503k of that\. Winning (\d+) deals took out another AED\s([\d,.]+[kM]?)\.", lead)
    assert said, lead
    lost, n_lost, n_won, won = said.groups()
    for name, count, amount in (("Closed lost", n_lost, lost), ("Closed won", n_won, won)):
        assert re.search(rf"{name}\s*{count} deals\s*−AED\s{re.escape(amount)}\b", chart), (name, chart)
    assert money(lost)[0] > money(won)[0]
    assert first == f"The largest cause was deals lost: −AED\xa0{lost} across {n_lost} deals." and full.startswith(said.group(0))


def test_printing_the_deals_prints_all_of_them_without_buttons(tab):
    visit(tab, "deals")
    assert tab.locator("main tbody tr").count() == 25
    tab.evaluate("dispatchEvent(new Event('beforeprint'))")
    tab.emulate_media(media="print")
    assert tab.locator("main tbody tr").count() == 30 and not tab.locator("main button.plain:visible").count() and not tab.locator(".chips:visible").count()
    tab.emulate_media(media="screen")
    tab.evaluate("dispatchEvent(new Event('afterprint'))")
    assert tab.locator("main tbody tr").count() == 25


def test_every_tab_fits_on_a_phone(tab):
    tab.set_viewport_size({"width": 390, "height": 844})
    for screen in ("overview", "quality"):
        visit(tab, screen)
        edges = tab.eval_on_selector_all("#tabs a", "xs => xs.map(x => [x.getBoundingClientRect().left, x.getBoundingClientRect().right])")
        assert len(edges) == 5 and all(left >= 0 and right <= 390 for left, right in edges), edges
    visit(tab, "overview")
    assert tab.evaluate("Math.min(...[...document.querySelectorAll('.figures .fig')].map(x => x.getBoundingClientRect().height))") >= 24


def test_deal_list_downloads_what_is_on_screen(tab):
    visit(tab, "deals?why=late")
    with tab.expect_download() as saved:
        tab.click("text=Save this list as CSV")
    rows = list(csv.DictReader(io.StringIO(Path(saved.value.path()).read_text(encoding="utf-8-sig"))))
    assert len(rows) == int(tab.inner_text("#why-late").split()[-1])


def give(tab, before, after, dates=("2026-12-11", "2026-12-18")):
    visit(tab, "files")
    for i, text in enumerate((before, after)):
        tab.locator("input[type=file]").nth(i).set_input_files({"name": f"export-{dates[i]}.csv", "mimeType": "text/csv", "buffer": text if isinstance(text, bytes) else text.encode()})
        tab.wait_for_timeout(80)


def test_own_exports_work_and_hostile_names_stay_text(tab):
    nasty = '<img src=x onerror=alert(1)>'
    a = HEAD + f'1,"{nasty}",Ana,Oman,Proposal,1000,50%,30/12/2026,Call\n2,=1+1,Ben,Oman,Proposal,2000,20%,30/12/2026,\n'
    give(tab, a, a.replace("1000", "3000"))
    tab.click("text=Show what moved")
    assert "Open pipeline and its weighted value rose" in tab.inner_text("h1") or "rose" in tab.inner_text("h1")
    assert "Simulated" not in tab.inner_text("#source") and "Needs stage history" in tab.inner_text(".figures")
    visit(tab, "moved")
    assert nasty in tab.inner_text("main") and tab.locator("main img").count() == 0
    tab.locator("main tbody .fig", has_text="onerror").click()
    assert nasty in tab.inner_text("dialog h2")
    tab.keyboard.press("Escape")
    visit(tab, "forecast")
    assert "needs stage history" in tab.inner_text("h1")
    visit(tab, "deals?why=all")
    with tab.expect_download() as saved:
        tab.click("text=Save this list as CSV")
    assert "'=1+1" in Path(saved.value.path()).read_text(encoding="utf-8-sig")  # a spreadsheet will not run it
    tab.click("text=Back to the demo")
    assert "Simulated" in tab.inner_text("#source")


ROW = "1,A,Ana,Oman,Proposal,{amount},{chance},{close},Call\n"
FINE = HEAD + ROW.format(amount="1000", chance="50%", close="30/12/2026")


def test_a_stage_name_that_does_not_say_is_asked_about_in_plain_sight(tab):
    after = FINE.replace("Proposal", "No longer won").replace("50%", "0%")
    give(tab, FINE, after)
    assert "Are these deals still open?" in tab.inner_text("main") and not tab.locator("details[open]").count()
    tab.click("text=Show what moved")
    assert "Say whether this stage is open, won or lost: No longer won" in tab.inner_text(".errors")
    tab.get_by_label("No longer won").select_option("lost")
    tab.click("text=Show what moved")
    assert "deals lost" in tab.inner_text("main .lead") and "Winning" not in tab.inner_text("main")


@pytest.mark.parametrize("answer, shown", [("thousands", "AED 50k"), ("decimal", "AED 50")])
def test_the_answer_about_dots_decides_the_amount(tab, answer, shown):
    text = FINE.replace("1000", "50.000")
    give(tab, text, text)
    tab.click("text=Show what moved")
    assert "could mean 50 or 50,000" in tab.inner_text(".errors")
    tab.get_by_label("An amount of 50.000 means").select_option(answer)
    tab.click("text=Show what moved")
    assert tab.locator(".figures dd").first.inner_text().replace("\xa0", " ") == shown


def test_mismatched_files_are_flagged_on_every_screen(tab):
    give(tab, FINE, FINE.replace("1,A", "2,B"))
    tab.click("text=Show what moved")
    for screen in ("overview", "moved", "deals", "quality", "briefing"):
        visit(tab, screen)
        assert "More than half of the earlier open deals are missing" in tab.inner_text("main .flag >> nth=0"), screen


def test_missing_columns_open_the_choices(tab):
    text = FINE.replace("Close Date", "Decision by")
    give(tab, text, text)
    assert "Not found: close date" in tab.inner_text("main") and tab.locator("details[open]").count() == 1
    for side in ("earlier", "later"):
        tab.get_by_label(f"Close date, {side} file").select_option("Decision by")
    tab.click("text=Show what moved")
    assert tab.locator(".figures").count()


@pytest.mark.parametrize("width", [390, 768, 1280])
def test_the_list_to_act_on_reads_left_to_right(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.goto(Path(app.__file__).resolve().parents[2].joinpath("docs/index.html").as_uri() + "#overview")
    rows = page.locator(".act > li")
    rows.first.wait_for()
    for i in range(rows.count()):
        name, amount, why = (rows.nth(i).locator(s).bounding_box() for s in ("> div:first-child", "> .n", "> .why"))
        assert name["x"] < amount["x"] and name["x"] + name["width"] <= amount["x"] + 1
        assert abs(why["x"] - name["x"]) < 2 and why["y"] >= name["y"] + name["height"] - 1 and why["width"] >= 0.5 * width * 0.5
    page.close()


def test_refreshing_asks_before_your_files_are_lost(tab):
    armed = "() => { const e = new Event('beforeunload', {cancelable: true}); dispatchEvent(e); return e.defaultPrevented; }"
    assert not tab.evaluate(armed)
    give(tab, FINE, FINE)
    assert tab.evaluate(armed)


def test_a_file_without_owners_or_with_blank_dates_reaches_every_screen(tab):
    text = "Deal ID,Deal Stage,Amount,Close Date\n1,Demo,1000,\n2,Demo,2000,2026-12-30\n3,Closed Won,50,\n"
    give(tab, text, text.replace("2000", "3000"))
    tab.click("text=Show what moved")
    assert "4k" in tab.inner_text(".figures") and "No probability column in the files" in tab.inner_text(".figures")
    assert tab.locator("#owner").is_hidden()
    for screen in ("overview", "moved", "deals", "quality", "briefing"):
        visit(tab, screen)
        text = tab.inner_text("main")
        assert not re.search(r"undefined|NaN|null|Not provided", text), screen
    visit(tab, "deals")
    assert "No close date" in tab.inner_text("main")


def test_a_bad_file_stays_named_until_it_is_replaced(tab):
    give(tab, b"PK\x03\x04junk", FINE)
    assert "Excel workbook" in tab.inner_text(".errors")
    give(tab, FINE, FINE)
    assert not tab.locator(".errors").count()


@pytest.mark.parametrize("bad, said", [
    (HEAD + ROW.format(amount="USD 10", chance="50%", close="30/12/2026") + ROW.format(amount="AED 10", chance="50%", close="30/12/2026").replace("1,A", "2,B"), "currenc"),
    (HEAD + ROW.format(amount="10", chance="50%", close="03/04/2026"), "date format"),
    (HEAD + ROW.format(amount="10", chance="1", close="30/12/2026"), "1 means"),
    (HEAD + ROW.format(amount="10", chance="0.5", close="30/12/2026"), "1 means"),
    (HEAD + ROW.format(amount="ten", chance="50%", close="30/12/2026"), "amount for 1 (ten)"),
    (HEAD + ROW.format(amount="10", chance="50%", close="31/02/2026"), "close date for 1 (31/02/2026)"),
    (HEAD + ROW.format(amount="10", chance="50%", close="30/12/2026") + ROW.format(amount="11", chance="50%", close="30/12/2026"), "more than once"),
])
def test_doubtful_files_are_stopped_with_a_reason(tab, bad, said):
    give(tab, bad, bad)
    tab.click("text=Show what moved")
    assert said in tab.inner_text(".errors") and tab.url.endswith("#files")


@pytest.mark.parametrize("bad", [b"PK\x03\x04junk", b"", b"\x00\x01\x02", b"just one line"])
def test_unreadable_files_are_named_and_nothing_breaks(tab, bad):
    give(tab, bad, bad)
    assert "export-2026-12-18.csv" in tab.inner_text(".errors")


def test_ten_thousand_deals_stay_quick(tab):
    def export(step):
        out = [HEAD]
        for i in range(10_000):
            stage = ("Prospect", "Proposal", "Closed Won", "Closed Lost")[(i * 7 + (i % 11 == 0) * step) % 4]
            out.append(f"D{i},Deal {i},Owner {i % 60},Market {i % 12},{stage},{1000 + i * 13 + step * (i % 5) * 100},{(i % 9 + 1) * 10}%,{i % 28 + 1:02d}/12/2026,{'Call' if i % 3 else ''}\n")
        return "".join(out)
    give(tab, export(0), export(1))
    tab.wait_for_selector("text=Show what moved")
    start = time.perf_counter()
    tab.click("text=Show what moved")
    tab.wait_for_selector(".figures")
    built = time.perf_counter() - start
    start = time.perf_counter()
    for screen in ("moved", "deals", "quality", "overview"):
        visit(tab, screen + "?market=Market+3")
        tab.wait_for_selector("h1")
    print(f"10,000 deals: opened in {built:.2f} s, four filtered screens in {time.perf_counter() - start:.2f} s")
    assert built < 15 and tab.locator("#busy").is_hidden()


def test_a_page_built_with_history_keeps_its_forecast_after_a_question(browser, tmp_path):
    """The command cannot tell which way 03/04/2026 reads, so the page asks. The forecast must survive that."""
    text = HEAD + ROW.format(amount="10", chance="50%", close="03/04/2027")
    forecast = {"all": {"withheld": "small", "moves": 1.0, "needed": 10}, "markets": {}, "stages": ["Proposal"], "currency": "AED"}
    path = tmp_path / "app.html"
    path.write_text(app.page([{"name": n, "date": d, "text": text} for n, d in zip("ab", app.DATES)], forecast), encoding="utf-8")
    page = browser.new_page()
    page.goto(path.as_uri())
    assert "date format" in page.inner_text(".errors")
    page.get_by_label("Date format").select_option("dmy")
    page.click("text=Show what moved")
    assert "Too few deals" in page.inner_text(".figures") and "Your exports" in page.inner_text("#source")
    page.close()


def test_what_was_assumed_about_the_history_is_on_the_data_screen(browser, tmp_path):
    text = HEAD + ROW.format(amount="10", chance="50%", close="2027-04-03") + ROW.format(amount="10", chance="0%", close="2026-12-01").replace("1,A", "2,B").replace("Proposal", "Closed Lost")
    forecast = {"all": {"withheld": "batches", "reason": "97% of stage changes fall in a quarter of the weeks"}, "markets": {}, "stages": ["Proposal"],
                "currency": "AED", "read": {"short_rows": 1, "blank_amounts": 2, "reopened": 1, "changes_after_closing": 3}}
    path = tmp_path / "app.html"
    path.write_text(app.page([{"name": n, "date": d, "text": text} for n, d in zip("ab", app.DATES)], forecast), encoding="utf-8")
    page = browser.new_page()
    page.goto(path.as_uri())
    assert "Stages are updated in batches" in page.inner_text(".figures")
    page.evaluate("location.hash = 'quality'")
    page.get_by_text("How the files were read").wait_for()
    shown = page.inner_text("main")
    for said in ("Read as open: Proposal.", "Read as lost: Closed Lost.", "Stage history: 1 row with no deal ID", "Stage history: 2 changes without an amount",
                 "Stage history: 1 lost deal was reopened", "Stage history: 3 changes after a deal had closed"):
        assert said in shown, said
    page.evaluate("location.hash = 'forecast'")
    page.locator("h1", has_text="Stage dates are too bunched to forecast").wait_for()
    assert "97% of stage changes" in page.inner_text("main")
    page.close()


@pytest.mark.parametrize("answer, weighted", [("percent", "AED 1"), ("fraction", "AED 130")])
def test_the_answer_about_probability_decides_the_weighted_value(tab, answer, weighted):
    text = HEAD + ROW.format(amount="100", chance="0.5", close="30/12/2026") + ROW.format(amount="100", chance="0.8", close="30/12/2026").replace("1,A", "2,B")
    give(tab, text, text)
    tab.get_by_label("A probability of 1 means").select_option(answer)
    tab.click("text=Show what moved")
    assert tab.locator(".figures dd").nth(2).inner_text().replace("\xa0", " ") == weighted


def test_a_forecast_from_other_deals_is_not_shown_anywhere(browser, tmp_path):
    files, forecast = app.demo()
    page = browser.new_page()
    for swap, shown in ((lambda t: t.replace("OPP", "OTHER"), False), (lambda t: t.replace("OPP000961", "OPP999999"), True)):
        out = tmp_path / "page.html"
        out.write_text(app.page([{**f, "text": swap(f["text"])} for f in files], forecast, True), encoding="utf-8")
        for screen in ("overview", "forecast", "quality", "briefing"):
            page.goto(out.as_uri() + "#" + screen)
            page.reload()
            page.locator("main h1").first.wait_for()
            said = page.inner_text("main").replace("\xa0", " ")
            assert "does not fully match the later export" in said and "Every ID, stage and amount matches" not in said, screen
            assert ("1 only in the export and 1 only in the history" in said) == shown, screen
            assert ("The forecast is not shown" in said) != shown, screen
            if not shown:
                assert "normal speed" not in said and "Different deals" in said or screen in ("forecast", "quality"), screen
        page.goto(out.as_uri() + "#forecast")
        assert ("hold different deals" in page.inner_text("h1")) != shown
    page.close()


def test_a_blank_amount_reads_as_unknown_on_every_screen(tab):
    a = HEAD + "".join(f"{i},Deal {i},Ana,Oman,Proposal,{v},50%,30/12/2026,Call\n" for i, v in ((1, 100000), (2, 5000)))
    give(tab, a, a.replace("100000", ""))
    tab.click("text=Show what moved")
    assert tab.inner_text("h1") == "Where amounts are known, the pipeline did not change"
    assert "No change, not counting blank amounts" in tab.inner_text(".figures")
    for screen in ("overview", "moved", "deals?why=all", "quality", "briefing"):
        visit(tab, screen)
        said = tab.inner_text("main").replace("\xa0", " ")
        assert "worth AED 100,000 on 11 December has no amount in the later export" in said and "Amount cut" not in said, screen
        assert " fell " not in said, screen
    visit(tab, "deals?why=blank")
    assert "Amount is blank. It was 100k" in tab.inner_text("main") and "No amount" in tab.inner_text("main")
