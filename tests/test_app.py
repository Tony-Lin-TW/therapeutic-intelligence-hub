"""Open every page and every disease the way a visitor would."""

import pytest
from streamlit.testing.v1 import AppTest

from hub import sources, store

APP = str(store.ROOT / "app" / "app.py")


@pytest.fixture
def app():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    return at


@pytest.mark.parametrize("page", ["disease", "therapy", "updates", "saved", "about"])
def test_pages_open(app, page):
    assert not app.switch_page(f"views/{page}.py").run().exception


def test_every_disease_opens(app):
    app.switch_page("views/disease.py").run()
    for did, d in store.diseases().items():
        app.query_params["id"] = did
        app.run()
        assert not app.exception, did
        assert app.title[0].value == d["name"]
        assert app.selectbox(key="area_pick").value == d["area"]


def test_pickers_narrow_step_by_step(app):
    app.switch_page("views/disease.py").run()
    app.selectbox(key="group_pick").set_value("Skin cancer").run()
    assert app.title[0].value == "Melanoma"
    app.selectbox(key="disease_pick").set_value("merkel").run()
    assert app.title[0].value == "Merkel cell carcinoma"
    app.selectbox(key="area_pick").set_value("nephrology").run()
    assert not app.exception
    assert app.title[0].value == "Chronic kidney disease"
    assert "group_pick" not in [s.key for s in app.selectbox]
    assert max(len(s.options) for s in app.selectbox if s.key == "disease_pick") < 20


def test_page_remembers_the_disease(app):
    app.switch_page("views/disease.py").run()
    app.selectbox(key="area_pick").set_value("dermatology").run()
    shown = app.title[0].value
    app.switch_page("views/about.py").run()
    app.switch_page("views/disease.py").run()
    assert app.title[0].value == shown


def test_search_and_empty_search(app):
    assert not app.text_input(key="q").set_value("CAR-T lupus").run().exception
    assert "Nothing matched" in app.text_input(key="q").set_value("qqqqzz").run().info[0].value


def test_filter_without_match_says_so(app):
    app.switch_page("views/disease.py").run()
    app.text_input(key="word_breast-her2").set_value("zzzz").run()
    assert any("matches those filters" in i.value for i in app.info)


def test_save_and_note(app):
    app.switch_page("views/disease.py").run()
    app.selectbox(key="save_breast-her2").set_value("breast-her2-04").run()
    app.button(key="savebtn_breast-her2").click().run()
    assert len(app.session_state["saved"]) == 1
    assert not app.switch_page("views/saved.py").run().exception


def test_every_therapy_class_opens(app):
    app.switch_page("views/therapy.py").run()
    for top in ["cell_therapy", *store.modalities()]:
        app.button_group(key="therapy_top").set_value(top).run()
        subs = store.cell_therapy() if top == "cell_therapy" else store.modalities()[top]["subclasses"]
        for sub in subs:
            app.selectbox(key=f"sub_{top}").set_value(sub).run()
            assert not app.exception, (top, sub)


def test_registry_outage_shows_a_message(app, monkeypatch):
    def down(*a, **k):
        raise sources.SourceError("ClinicalTrials.gov: HTTP 503")

    monkeypatch.setattr(sources, "ctgov_search", down)
    app.switch_page("views/disease.py").run()
    next(b for b in app.button if b.label == "Search trials").click().run()
    assert not app.exception
    assert "did not answer" in app.error[0].value


def test_outside_text_is_escaped():
    import sys

    sys.path.insert(0, str(store.ROOT / "app"))
    import ui

    assert "<script>" not in ui.with_drugs("<script>alert(1)</script> imatinib")
    assert "href" not in ui.a("javascript:alert(1)", "x")
