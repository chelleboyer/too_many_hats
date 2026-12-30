"""Fixed modes and hats for behavior tests, independent of hats.json."""

from too_many_hats.hats import Mode


TEST_HATS = {
    "crown": {"persona": "Executive", "capabilities": ["Strategic planning", "Decision making", "Delegation"]},
    "pirate": {"persona": "Finance Manager", "capabilities": ["Budget management", "Cost control"]},
    "chef": {"persona": "Project Manager", "capabilities": ["Resource allocation", "Deadline management"]},
}

TEST_PERSONAS = {
    "santa": {"persona": "Santa", "greeting": "Ho, ho, ho!", "gesture": "nod", "style": "a jolly Santa Claus"},
    "grad": {"persona": "Graduate", "greeting": "You did it!", "gesture": "celebrate"},
    "cap": {"persona": "Default", "greeting": "I'm back to being myself.", "gesture": "upright"},
}

TEST_MODES = {
    "story": Mode("story", "Too Many Hats", "story", TEST_HATS),
    "personas": Mode("personas", "Virtual Hats", "persona", TEST_PERSONAS),
}
