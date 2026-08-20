"""
tests/integration/test_character_loading.py
Exercises character/manager.py against the REAL character/ folder
(copied under legacy/), not a mock — catches path/schema drift that
unit tests with fixtures can't.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from character.manager import CharacterManager

CHAR_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "legacy", "character"))


def test_lists_known_characters():
    cm = CharacterManager(char_dir=CHAR_DIR)
    ids = cm.list_ids()
    assert "kasumi" in ids
    assert len(ids) >= 1


def test_loads_a_character():
    cm = CharacterManager(char_dir=CHAR_DIR)
    data = cm.load("kasumi")
    assert data.get("name")
    assert "animations" in data
