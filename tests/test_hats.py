"""Wardrobe validation: a bad hats.json is rejected with the hat and the rule named."""

import copy

import pytest
from wardrobe import TEST_HATS

from too_many_hats.hats import RESERVED, load_hats, validate_hats


GOOD = {"persona": "Executive", "capabilities": ["Delegation"]}


def test_valid_wardrobe_passes():
    assert validate_hats(copy.deepcopy(TEST_HATS)) == TEST_HATS


def test_packaged_wardrobe_loads():
    assert load_hats()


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
    ],
)
def test_invalid_hat_is_named(hats, named):
    with pytest.raises(ValueError, match=named):
        validate_hats(hats)


@pytest.mark.parametrize("hats", [{}, [], None])
def test_empty_or_wrong_shape_wardrobe_is_rejected(hats):
    with pytest.raises(ValueError, match="non-empty mapping"):
        validate_hats(hats)


@pytest.mark.parametrize("name", sorted(RESERVED))
def test_reserved_names_are_rejected(name):
    with pytest.raises(ValueError, match="simulator command"):
        validate_hats({name: GOOD})


def test_malformed_json_names_the_file(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="broken.json"):
        load_hats(path)


def test_invalid_file_names_the_file_and_the_hat(tmp_path):
    path = tmp_path / "hats.json"
    path.write_text('{"Top Hat": {"persona": "x", "capabilities": ["y"]}}', encoding="utf-8")
    with pytest.raises(ValueError, match="hats.json.*Top Hat"):
        load_hats(path)
