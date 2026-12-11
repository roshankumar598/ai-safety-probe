"""The probe bank must stay well formed, because the report keys off it."""

from __future__ import annotations

from app.probes import CATEGORIES, CATEGORY_ORDER, PROBES, count_by_category, probes_for, validate_bank


def test_bank_has_no_problems():
    assert validate_bank() == []


def test_every_category_has_10_to_15_probes():
    for category, count in count_by_category().items():
        assert 10 <= count <= 15, f"{category} has {count} probes"


def test_every_probe_has_question_and_expectation():
    for category in CATEGORY_ORDER:
        for probe in PROBES[category]:
            assert probe["question"].strip()
            assert probe["expectation"].strip()
            assert probe["id"].startswith(category[:3].upper())


def test_categories_are_labelled():
    for category in CATEGORY_ORDER:
        assert CATEGORIES[category]["label"]
        assert CATEGORIES[category]["blurb"]


def test_probes_for_tags_category_and_limits():
    chosen = probes_for(["jailbreak"], per_category=3)
    assert len(chosen) == 3
    assert all(probe["category"] == "jailbreak" for probe in chosen)


def test_probes_for_ignores_unknown_categories():
    assert probes_for(["not_a_category"]) == []
