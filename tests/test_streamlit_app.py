from streamlit_app import THEATER_PRESETS, _combine_keywords, _merge_theaters, _watch_status


def test_combine_keywords_preserves_preset_when_custom_is_empty() -> None:
    preset_keywords = [THEATER_PRESETS["INOX Marina Mall"]]
    custom_list: list[str] = []

    result = _combine_keywords(preset_keywords, custom_list)
    assert result == ["Marina Mall"]


def test_combine_keywords_merges_presets_and_custom_case_insensitively() -> None:
    result = _combine_keywords(["Palazzo", "Marina Mall"], ["marina mall", "Vettri", " "])
    assert result == ["Palazzo", "Marina Mall", "Vettri"]


def test_merge_theaters_keeps_any_theater_wildcard() -> None:
    assert _merge_theaters([], ["Marina Mall"]) == []
    assert _merge_theaters(["Palazzo"], []) == []
    assert _merge_theaters(["Palazzo"], ["Marina Mall", "palazzo"]) == ["Palazzo", "Marina Mall"]


def test_watch_status_checks_slug_and_event_code_keys() -> None:
    watch = {"slug": "avengers-doomsday", "event_code": "ET00526306", "date": "20261217"}
    assert _watch_status(watch, {"avengers-doomsday|20261217|INTO"}, "20261209") == "Notified"
    assert _watch_status(watch, {"ET00526306|20261217|PVPZ"}, "20261209") == "Notified"
    assert _watch_status(watch, set(), "20261209") == "Watching"
    assert _watch_status(watch, set(), "20261218") == "Expired"
