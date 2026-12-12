"""Migrate a real 0.13 wake selection against the bundled upstream models."""
import sys

import pytest

from reachy_mini_ha_voice.runtime import VENDOR, wake_word_root

pytest.importorskip("pymicro_wakeword")


@pytest.mark.parametrize(("old_words", "expected"), [
    (["xiao_pai"], "Okay Nabu"),
    (["xiao_pai", "hey_jarvis"], "Hey Jarvis"),
])
def test_removed_model_falls_back_or_keeps_other_slot(tmp_path, old_words, expected):
    if str(VENDOR) not in sys.path:
        sys.path.insert(0, str(VENDOR))
    from linux_voice_assistant.migrations import migrate_preferences
    from linux_voice_assistant.models import Preferences
    from linux_voice_assistant.wake_word.wake_word import (
        load_available_wake_words,
        load_wake_models,
        wake_word_ids_for_selections,
    )

    available = load_available_wake_words(wake_word_root(tmp_path), "stop").available
    preferences = migrate_preferences(Preferences(active_wake_words=old_words), available)
    ids = wake_word_ids_for_selections(preferences.active_wake_words, available)
    _, slots, _ = load_wake_models(available, ids, first_default_wake_word_id="okay_nabu")
    assert [available[word_id].wake_word.casefold() for word_id in slots] == [expected.casefold()]
