import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import main as bot_main

SAMPLE_VENUES = [
    {"venue_code": "PVPZ", "venue_name": "PVR: Palazzo, The Nexus Vijaya Mall"},
    {"venue_code": "PVSR", "venue_name": "PVR: Sathyam, Royapettah"},
]


def _write_config(path: Path, watches: list[dict]) -> None:
    path.write_text(
        json.dumps({"city": "chennai", "city_code": "CHEN", "watches": watches}),
        encoding="utf-8",
    )


def _write_state(path: Path, notified: list[str]) -> None:
    path.write_text(json.dumps({"notified": notified}), encoding="utf-8")


def test_expired_watches_are_skipped_without_fetching(tmp_path: Path) -> None:
    cfg = tmp_path / "config.json"
    st = tmp_path / "state.json"
    _write_config(
        cfg,
        [
            {
                "movie_name": "Old Movie",
                "slug": "old-movie",
                "event_code": "ET00000001",
                "date": "20261208",
                "theaters": ["Palazzo"],
            }
        ],
    )
    _write_state(st, [])

    with patch("main.get_ist_today_str", return_value="20261209"), patch(
        "main.create_session"
    ) as mock_session, patch("main.fetch_showtimes_html") as mock_fetch, patch(
        "main.send_ticket_alert"
    ) as mock_alert:
        count = bot_main.run_once(config_path=cfg, state_path=st)

    assert count == 0
    mock_session.assert_not_called()
    mock_fetch.assert_not_called()
    mock_alert.assert_not_called()


def test_already_notified_keys_do_not_fire_duplicate_alerts(tmp_path: Path) -> None:
    cfg = tmp_path / "config.json"
    st = tmp_path / "state.json"
    _write_config(
        cfg,
        [
            {
                "movie_name": "Train",
                "slug": "train",
                "event_code": "ET00522201",
                "date": "20261209",
                "theaters": ["Palazzo", "Sathyam"],
            }
        ],
    )
    _write_state(st, ["ET00522201|20261209|PVPZ", "ET00522201|20261209|PVSR"])

    with patch("main.get_ist_today_str", return_value="20261209"), patch(
        "main.create_session", return_value=MagicMock()
    ), patch("main.fetch_showtimes_html", return_value="<html></html>"), patch(
        "main.parse_open_venues", return_value=SAMPLE_VENUES
    ), patch(
        "main.send_ticket_alert"
    ) as mock_alert:
        count = bot_main.run_once(config_path=cfg, state_path=st)

    assert count == 0
    mock_alert.assert_not_called()


def test_failed_alert_does_not_update_state(tmp_path: Path) -> None:
    cfg = tmp_path / "config.json"
    st = tmp_path / "state.json"
    _write_config(
        cfg,
        [
            {
                "movie_name": "Train",
                "slug": "train",
                "event_code": "ET00522201",
                "date": "20261209",
                "theaters": ["Palazzo", "Sathyam"],
            }
        ],
    )
    _write_state(st, [])

    with patch("main.get_ist_today_str", return_value="20261209"), patch(
        "main.create_session", return_value=MagicMock()
    ), patch("main.fetch_showtimes_html", return_value="<html></html>"), patch(
        "main.parse_open_venues", return_value=SAMPLE_VENUES
    ), patch(
        "main.send_ticket_alert", return_value=False
    ) as mock_alert:
        count = bot_main.run_once(config_path=cfg, state_path=st)

    assert count == 0
    mock_alert.assert_called_once()
    saved = json.loads(st.read_text(encoding="utf-8"))
    assert saved == {"notified": []}


def test_dry_run_does_not_send_alerts_or_modify_state(
    tmp_path: Path, capsys, monkeypatch
) -> None:
    cfg = tmp_path / "config.json"
    st = tmp_path / "state.json"
    _write_config(
        cfg,
        [
            {
                "movie_name": "Train",
                "slug": "train",
                "event_code": "ET00522201",
                "date": "20261209",
                "theaters": ["Palazzo", "Sathyam"],
            }
        ],
    )
    _write_state(st, [])
    original_state_text = st.read_text(encoding="utf-8")

    monkeypatch.setattr(bot_main, "DEFAULT_CONFIG_PATH", cfg)
    monkeypatch.setattr(bot_main, "DEFAULT_STATE_PATH", st)
    monkeypatch.setattr(sys, "argv", ["main.py", "--dry-run"])

    with patch("main.get_ist_today_str", return_value="20261209"), patch(
        "main.create_session", return_value=MagicMock()
    ), patch("main.fetch_showtimes_html", return_value="<html></html>"), patch(
        "main.parse_open_venues", return_value=SAMPLE_VENUES
    ), patch(
        "main.send_ticket_alert"
    ) as mock_alert:
        bot_main.main()

    mock_alert.assert_not_called()
    assert st.read_text(encoding="utf-8") == original_state_text
    out = capsys.readouterr().out
    assert "[DRY RUN]" in out
    assert "PVR: Palazzo, The Nexus Vijaya Mall" in out
