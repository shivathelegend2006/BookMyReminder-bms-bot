from pathlib import Path
from parser import extract_initial_state, match_theaters, parse_open_venues

ROOT = Path(__file__).resolve().parent.parent
OPEN_HTML_PATH = ROOT / "probe_open.html"
FUTURE_HTML_PATH = ROOT / "probe_future.html"


def test_parse_open_venues_returns_all_60_chennai_venues() -> None:
    html = OPEN_HTML_PATH.read_text(encoding="utf-8")
    venues = parse_open_venues(html, event_code="ET00522201", target_date="20261209")

    assert len(venues) == 60
    assert all("venue_code" in v and "venue_name" in v for v in venues)
    names = {v["venue_name"] for v in venues}
    assert "PVR: Palazzo, The Nexus Vijaya Mall" in names
    assert "PVR: Sathyam, Royapettah" in names


def test_match_theaters_filters_palazzo_and_sathyam() -> None:
    html = OPEN_HTML_PATH.read_text(encoding="utf-8")
    venues = parse_open_venues(html, event_code="ET00522201", target_date="20261209")

    matched = match_theaters(venues, ["Palazzo", "Sathyam"])
    matched_names = {v["venue_name"] for v in matched}

    assert len(matched) == 2
    assert matched_names == {
        "PVR: Palazzo, The Nexus Vijaya Mall",
        "PVR: Sathyam, Royapettah",
    }


def test_match_theaters_empty_filter_returns_all_60_venues() -> None:
    html = OPEN_HTML_PATH.read_text(encoding="utf-8")
    venues = parse_open_venues(html, event_code="ET00522201", target_date="20261209")

    matched = match_theaters(venues, [])
    assert len(matched) == 60
    assert matched == venues


def test_parse_future_html_blocks_silent_date_fallback() -> None:
    html = FUTURE_HTML_PATH.read_text(encoding="utf-8")
    venues = parse_open_venues(html, event_code="ET00522201", target_date="20261230")

    assert venues == []


def test_empty_or_broken_html_returns_empty_without_crashing() -> None:
    for bad_html in [
        "",
        "<html><body>No state here</body></html>",
        "<script>window.__INITIAL_STATE__ = {broken json;</script>",
        "<script>window.__INITIAL_STATE__ = null;</script>",
    ]:
        assert extract_initial_state(bad_html) is None
        assert parse_open_venues(bad_html, event_code="ET00522201", target_date="20261209") == []


def test_streamlit_preset_keywords_match_real_chennai_venues() -> None:
    from streamlit_app import THEATER_PRESETS

    html = OPEN_HTML_PATH.read_text(encoding="utf-8")
    venues = parse_open_venues(html, event_code="ET00522201", target_date="20261209")

    for label, keyword in THEATER_PRESETS.items():
        matched = match_theaters(venues, [keyword])
        assert len(matched) >= 1, f"Preset '{label}' (keyword='{keyword}') matched no venues"


def test_parse_sibling_events_extracts_formats_and_skips_wildcard() -> None:
    import json
    from parser import parse_sibling_events

    payload = {
        "synopsisMoviesApi": {
            "queries": {
                "fetchSynopsisInitDynamic-test": {
                    "data": {
                        "bannerWidget": {
                            "pageCta": [
                                {
                                    "meta": {
                                        "options": [
                                            {
                                                "language": "English",
                                                "formats": [
                                                    {
                                                        "dimension": "2D",
                                                        "eventCode": "ET00439706",
                                                        "language": "English",
                                                    },
                                                    {
                                                        "dimension": "Select all",
                                                        "eventCode": "*",
                                                        "language": "English",
                                                    },
                                                ],
                                            },
                                            {
                                                "language": "Tamil",
                                                "formats": [
                                                    {
                                                        "dimension": "3D",
                                                        "eventCode": "ET00526291",
                                                        "language": "Tamil",
                                                    }
                                                ],
                                            },
                                        ]
                                    }
                                }
                            ]
                        }
                    }
                }
            }
        }
    }
    html = f"<script>window.__INITIAL_STATE__ = {json.dumps(payload)};</script>"
    events = parse_sibling_events(html)

    assert events == [
        {"event_code": "ET00439706", "language": "English", "format": "2D"},
        {"event_code": "ET00526291", "language": "Tamil", "format": "3D"},
    ]
