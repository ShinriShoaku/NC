import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from output.presentation import from_legacy_segments


def test_builds_presentation_commands_from_legacy_shape():
    segments = [
        {"ind": "Halo!", "jp": "こんにちは", "anim": "wave"},
        {"ind": "Apa kabar?", "jp": "元気ですか", "anim": "smile"},
    ]
    result = from_legacy_segments(segments, "happy")
    assert result.dominant_emotion == "happy"
    assert len(result.commands) == 2
    assert result.commands[0].text == "Halo!"
    assert result.commands[0].motion == "wave"
    assert result.commands[0].segments[0].translated_text == "こんにちは"


def test_empty_segments_gives_empty_commands():
    result = from_legacy_segments([], "neutral")
    assert result.commands == []
