"""Drive the Streamlit pages the way the demo script does (no browser needed)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from pathways import db

APP = Path(__file__).resolve().parent.parent / "app"
PAGES = ["Home.py", "pages/1_Profile.py", "pages/2_Referrals.py", "pages/3_Match_Review.py",
         "pages/4_Dashboard.py", "pages/5_Data_Quality.py"]


def page(name, role="M&E / impact team"):
    at = AppTest.from_file(str(APP / name), default_timeout=180)
    at.session_state["_role"] = role
    return at.run()


@pytest.mark.parametrize("name", PAGES)
def test_pages_load(built, name):
    at = page(name)
    assert not at.exception, [e.value for e in at.exception]


@pytest.mark.parametrize("name", ["pages/1_Profile.py", "pages/2_Referrals.py", "pages/3_Match_Review.py"])
def test_leadership_sees_no_personal_pages(built, name):
    at = page(name, role="Leadership / funder")
    assert not at.exception
    assert any("not available" in i.value for i in at.info)
    assert not at.dataframe


def test_profile_search_starts_empty(built):
    at = page("pages/1_Profile.py")
    assert not at.exception
    assert at.text_input[0].value == ""
    assert any("Type a name" in i.value for i in at.info)
    assert not at.dataframe and not at.subheader


def test_profile_search_finds_priya(built):
    at = page("pages/1_Profile.py")
    at.text_input[0].set_value("Priyaa Kothapali").run()   # misspelt on purpose
    assert not at.exception
    assert any("Kothapalli" in s.value for s in at.subheader)
    assert any(h.value == "Journey" for h in at.subheader)


def test_match_review_decision_updates_registry(built):
    before = db.query("SELECT count(*) FROM match_review WHERE decision IS NULL").iloc[0, 0]
    if before == 0:
        pytest.skip("nothing to review in this dataset")
    at = page("pages/3_Match_Review.py")
    [b for b in at.button if b.label == "Different people"][0].click().run()
    assert not at.exception
    after = db.query("SELECT count(*) FROM match_review WHERE decision IS NULL").iloc[0, 0]
    assert after < before
