"""Use the app the way a person would, in a real browser. Skipped where Chrome or Playwright is missing."""
import csv
import io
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
            if not figure.get_attribute("aria-label", timeout=1000) or "Show the deals" not in figure.get_attribute("aria-label"):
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
    tab.locator("#back2").scroll_into_view_if_needed()
    before = tab.evaluate("scrollY")
    for i in range(5):
        tab.locator(f"#back{i}").check()
        row = tab.locator("label", has=tab.locator(f"#back{i}")).locator(".n").inner_text()
        assert tab.inner_text("#answer").endswith(row)
    assert tab.evaluate("scrollY") == before and tab.evaluate("document.activeElement.id") == "back4"
    tab.keyboard.press("ArrowUp")
    assert tab.locator("#back3").is_checked()
    visit(tab, "overview?back=3")
    assert "If normal speed returns on" in tab.inner_text(".figures")


def test_filters_stay_on_every_screen_and_in_the_address(tab):
    tab.select_option("#market", "Saudi Arabia")
    for name in ("What moved", "Forecast", "Deals to check", "Data quality"):
        tab.locator("nav a", has_text=name).click()
        assert "market=Saudi+Arabia" in tab.url and tab.locator("#market").input_value() == "Saudi Arabia"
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
    lead, chart = tab.inner_text("main .lead"), tab.inner_text("main")
    said = re.search(r"The largest cause was deals lost: −AED\s(\S+) across (\d+) deals\. Winning (\d+) deals took out another AED\s([\d,.]+[kM]?)\.", lead)
    assert said, lead
    lost, n_lost, n_won, won = said.groups()
    for name, count, amount in (("Closed lost", n_lost, lost), ("Closed won", n_won, won)):
        assert re.search(rf"{name}\s*{count} deals\s*−AED\s{re.escape(amount)}\b", chart), (name, chart)
    assert money(lost)[0] > money(won)[0]
    visit(tab, "briefing" + where)
    assert tab.inner_text(".sheet .lead") == lead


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
    assert built < 15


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


@pytest.mark.parametrize("answer, weighted", [("percent", "AED 1"), ("fraction", "AED 130")])
def test_the_answer_about_probability_decides_the_weighted_value(tab, answer, weighted):
    text = HEAD + ROW.format(amount="100", chance="0.5", close="30/12/2026") + ROW.format(amount="100", chance="0.8", close="30/12/2026").replace("1,A", "2,B")
    give(tab, text, text)
    tab.get_by_label("A probability of 1 means").select_option(answer)
    tab.click("text=Show what moved")
    assert tab.locator(".figures dd").nth(2).inner_text().replace("\xa0", " ") == weighted
