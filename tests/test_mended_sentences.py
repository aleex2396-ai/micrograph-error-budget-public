"""Three sentences that were wrong on the pages, now mended word for word.

`accept-baseline` was run once, on the initial and the cycled section, on 20 December 2026; the
pages said it had not been run. The imaging request had a full stop before a semicolon, in the code
that writes it and so on the page that holds its output byte for byte.
"""

from pathlib import Path

import built_limits as built
from test_limits import request_found

from errorbudget import limits

DOCS = Path(__file__).resolve().parents[1] / "docs"


def page(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8")


def test_the_image_quality_page_says_what_was_run_on_a_real_section():
    text = page("image-quality.md")
    assert (
        "`accept-baseline` was run once on the initial and the cycled section on 20 December 2026; "
        "`accept --record` has not been run on a real section."
    ) in text
    assert "Neither `accept-baseline` nor `accept --record` has been run" not in text


def test_the_checks_page_says_what_was_run_on_a_real_section():
    text = page("checks.md")
    assert (
        "that `accept-baseline` or `accept --record` was run on a real section "
        "(`accept-baseline` was, once; `accept --record` was not);"
    ) in text
    assert "(neither was)" not in text


def test_the_request_has_no_full_stop_before_a_semicolon_in_the_sentence_with_an_example():
    text = limits.request_text(request_found())
    assert "initial 3 of 54, cycled 1 of 54; in the initial section, blur" in text
    assert ".;" not in text


def test_the_request_keeps_its_full_stop_where_there_is_no_example():
    text = limits.request_text(built.readings())
    sentence = next(x for x in text.splitlines() if x.startswith("**The sections can disagree"))
    assert sentence.endswith("initial 0 of 54, cycled 0 of 54.")
    assert ";" not in sentence


def test_the_page_of_the_request_has_no_full_stop_before_a_semicolon():
    assert ".;" not in page("imaging-request.md")
    assert "cycled 17 of 54; in the initial section" in page("imaging-request.md")
