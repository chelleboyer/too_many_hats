"""Mode and wardrobe validation: a bad hats.json is rejected with the mode, the hat and the rule named."""

import copy
import json

import pytest
from wardrobe import TEST_HATS, TEST_MODES, TEST_PERSONAS

from too_many_hats.hats import RESERVED, all_hats, load_modes, validate_hats, validate_modes
from too_many_hats.adapters import POSTURES


GOOD = {"persona": "Executive", "capabilities": ["Delegation"]}
SANTA = {"persona": "Santa", "greeting": "Ho, ho, ho!", "gesture": "nod"}


def story(hats=None, **overrides):
    return {"title": "Story", "rules": "story", "hats": hats or {"crown": GOOD}, **overrides}


def test_valid_wardrobe_passes():
    assert validate_hats(copy.deepcopy(TEST_HATS)) == TEST_HATS
    assert validate_hats(copy.deepcopy(TEST_PERSONAS), "persona") == TEST_PERSONAS


def test_packaged_modes_load_with_the_story_first():
    modes = load_modes()
    assert next(iter(modes)) == "story"
    assert {mode.rules for mode in modes.values()} == {"story", "persona"}
    assert all(mode.title and mode.hats and mode.name == name for name, mode in modes.items())


def test_every_packaged_gesture_is_a_known_posture():
    gestures = {
        hat["gesture"] for mode in load_modes().values() if mode.rules == "persona" for hat in mode.hats.values()
    }
    assert gestures and gestures <= set(POSTURES)


def test_all_hats_is_every_hat_of_every_mode():
    assert list(all_hats(TEST_MODES)) == [*TEST_HATS, *TEST_PERSONAS]


@pytest.mark.parametrize(
    "hats, named",
    [
        ({"Top Hat": GOOD}, "Top Hat"),
        ({"UPPER": GOOD}, "UPPER"),
        ({" crown": GOOD}, " crown"),
        ({"remove": GOOD}, "remove"),
        ({"crown": {"capabilities": ["Delegation"]}}, "crown"),
        ({"crown": {"persona": "  ", "capabilities": ["Delegation"]}}, "crown"),
        ({"crown": {"persona": "Executive", "capabilities": []}}, "crown"),
        ({"crown": {"persona": "Executive", "capabilities": ["Delegation", 7]}}, "crown"),
        ({"crown": {"persona": "Executive", "capabilities": "Delegation"}}, "crown"),
        ({"crown": "Executive"}, "crown"),
        ({"crown": {**GOOD, "look": "  "}}, "crown.*look"),
        ({"crown": {**GOOD, "voice": 7}}, "crown.*voice"),
    ],
)
def test_invalid_hat_is_named(hats, named):
    with pytest.raises(ValueError, match=named):
        validate_hats(hats)


@pytest.mark.parametrize(
    "hat, rule",
    [
        ({"persona": "Santa", "gesture": "nod"}, "greeting"),
        ({"persona": "Santa", "greeting": " ", "gesture": "nod"}, "greeting"),
        ({"persona": "Santa", "greeting": "Ho!"}, "gesture"),
        ({"persona": "Santa", "greeting": "Ho!", "gesture": "moonwalk"}, "gesture"),
    ],
)
def test_a_persona_hat_needs_a_greeting_and_a_known_gesture(hat, rule):
    with pytest.raises(ValueError, match=f"santa.*{rule}"):
        validate_hats({"santa": hat}, "persona")


@pytest.mark.parametrize("hats", [{}, [], None])
def test_empty_or_wrong_shape_wardrobe_is_rejected(hats):
    with pytest.raises(ValueError, match="non-empty mapping"):
        validate_hats(hats)


@pytest.mark.parametrize("name", sorted(RESERVED))
def test_reserved_names_are_rejected(name):
    with pytest.raises(ValueError, match="simulator command"):
        validate_hats({name: GOOD})
    with pytest.raises(ValueError, match="simulator command"):
        validate_modes({name: story()})


@pytest.mark.parametrize(
    "data, named",
    [
        ({}, "non-empty mapping"),
        ([], "non-empty mapping"),
        ({"Two Words": story()}, "Two Words"),
        ({"story": "crown"}, "story.*object"),
        ({"story": story(title=" ")}, "story.*title"),
        ({"story": story(rules="chaos")}, "story.*rules"),
        ({"story": {"title": "Story", "rules": "story"}}, "story.*non-empty mapping"),
        ({"story": story({"crown": {"persona": "Executive"}})}, "mode 'story': hat 'crown': capabilities"),
        ({"party": {"title": "Party", "rules": "persona", "hats": {"santa": GOOD}}}, "party.*santa.*greeting"),
        (
            {"story": story(), "party": {"title": "Party", "rules": "persona", "hats": {"crown": SANTA}}},
            "mode 'party': hat 'crown': already used by mode 'story'",
        ),
    ],
)
def test_invalid_mode_is_named(data, named):
    with pytest.raises(ValueError, match=named):
        validate_modes(data)


def test_valid_modes_become_mode_objects():
    modes = validate_modes(
        {"story": story(), "party": {"title": "Party", "rules": "persona", "hats": {"santa": SANTA}}}
    )
    assert (modes["party"].name, modes["party"].title, modes["party"].rules) == ("party", "Party", "persona")
    assert modes["story"].hats == {"crown": GOOD}


def test_malformed_json_names_the_file(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="broken.json"):
        load_modes(path)


def test_invalid_file_names_the_file_the_mode_and_the_hat(tmp_path):
    path = tmp_path / "hats.json"
    path.write_text(json.dumps({"story": story({"Top Hat": GOOD})}), encoding="utf-8")
    with pytest.raises(ValueError, match="hats.json.*story.*Top Hat"):
        load_modes(path)
