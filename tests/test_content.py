from hub import links, store
from pipelines import validate


def test_curated_yaml_is_valid():
    assert validate.problems() == []


def test_every_group_from_the_first_version_is_covered():
    groups = {d["group"] for d in store.diseases().values()}
    for word in ("Skin", "Central nervous", "Sarcoma", "Hematologic", "Thoracic", "Head, neck", "pediatric"):
        assert any(word.lower() in g.lower() for g in groups), word
    assert len(store.areas()) == 14


def test_drug_matching_prefers_the_longest_name():
    names = [d["name"] for d in store.find_drugs("Trastuzumab deruxtecan, then trastuzumab + pertuzumab; T-DM1")]
    assert names == ["trastuzumab deruxtecan", "trastuzumab", "pertuzumab", "trastuzumab emtansine"]


def test_drug_matching_ignores_word_parts():
    assert store.find_drugs("Learning about nivolumabish things") == []


def test_only_trial_names_become_links():
    assert links.is_trial_name("DESTINY-Breast05")
    assert links.is_trial_name("monarchE")
    assert not links.is_trial_name("Cohort data")
    assert not links.is_trial_name("ACR/EULAR consensus")


def test_linked_societies_use_https():
    assert all(s["url"].startswith("https://") for s in store.societies().values())
    assert store.society_for("ACC/AHA")["id"] == "AHA/ACC"
    assert store.society_for("NCCN")["reuse"] == "link_only"
