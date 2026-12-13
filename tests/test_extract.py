from conftest import FIXTURES
from policydrift.extract import detect_problem, extract, parse_last_updated


def _x(name):
    return extract((FIXTURES / name).read_bytes(), url="https://example.com/privacy")


def test_extracts_policy_and_drops_chrome():
    ex = _x("policy_v1.html")
    assert ex.problem is None
    assert "We collect information you provide directly to us" in ex.text
    assert "Information We Collect" in ex.text
    for chrome in ("Careers", "Accept all cookies", "Reject all", "Español", "2022 ExampleCo Inc"):
        assert chrome not in ex.text, chrome


def test_last_updated_parsed_and_stripped_from_compare_text():
    ex = _x("policy_v1.html")
    assert ex.last_updated == "2022-03-03"
    assert "Last updated" in ex.text
    assert "Last updated" not in ex.compare_text


def test_only_date_change_gives_same_compare_text():
    a = (FIXTURES / "policy_v1.html").read_text(encoding="utf-8")
    b = a.replace("March 3, 2022", "April 9, 2022")
    assert extract(a).compare_text == extract(b).compare_text


def test_quality_gates():
    assert _x("not_found.html").problem == "not_found"
    assert _x("login_wall.html").problem == "login_wall"
    assert _x("spanish.html").problem == "not_english"


def test_parse_last_updated_formats():
    assert parse_last_updated("Effective Date: 5 January 2021\nText") == "2021-01-05"
    assert parse_last_updated("Last Revised: 2019-11-30") == "2019-11-30"
    assert parse_last_updated("Last modified 12/31/2020") == "2020-12-31"
    assert parse_last_updated("Updated: Sept. 4th, 2018") == "2018-09-04"
    assert parse_last_updated("Nothing here") is None


def test_detect_problem_short():
    assert detect_problem("tiny page", 2) == "too_short"


def test_last_updated_from_page_header_when_main_text_drops_it():
    body = " ".join(["We collect information to provide better services to all our users."] * 40)
    html = f"""<html><body><header><div>Effective</div><div>Sep 10, 2026</div></header>
    <main><article><h1>Privacy Policy</h1><p>{body}</p></article></main></body></html>"""
    assert extract(html).last_updated == "2026-09-10"


def test_cut_at_keeps_first_regional_version():
    from policydrift.extract import cut_at
    head = "\n".join(f"intro line {i}" for i in range(16))
    txt = head + "\n## Terms for everyone\nUS text here.\n## Terms of Service for European Users\nEU text."
    out = cut_at(txt, [r"^#{1,3} Terms of Service for European Users"])
    assert "US text here." in out and "EU text" not in out
    assert cut_at(txt, []) == txt
