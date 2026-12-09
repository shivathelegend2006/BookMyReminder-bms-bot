from unittest.mock import MagicMock, patch

import pytest
import requests

from notifier import send_ticket_alert


def test_send_ticket_alert_formats_headers_and_body(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BMS_NTFY_TOPIC", "bms-chennai-test-topic")
    mock_resp = MagicMock(status_code=200, text="ok")

    with patch("notifier.load_dotenv") as mock_dotenv, patch(
        "notifier.requests.post", return_value=mock_resp
    ) as mock_post:
        result = send_ticket_alert(
            movie_name="Train",
            date_str="20261209",
            venues=[
                "PVR: Palazzo, The Nexus Vijaya Mall",
                "PVR: Sathyam, Royapettah",
            ],
            booking_url="https://in.bookmyshow.com/movies/chennai/train/buytickets/ET00522201/20261209",
        )

    assert result is True
    mock_dotenv.assert_called_once()
    mock_post.assert_called_once()

    call_args = mock_post.call_args
    assert call_args.args[0] == "https://ntfy.sh/bms-chennai-test-topic"
    assert call_args.kwargs["timeout"] == 10

    headers = call_args.kwargs["headers"]
    assert headers == {
        "Title": "Tickets Open: Train (09 Dec 2026)",
        "Priority": "5",
        "Tags": "ticket",
        "Click": "https://in.bookmyshow.com/movies/chennai/train/buytickets/ET00522201/20261209",
    }
    for value in headers.values():
        assert value.isascii()

    body = call_args.kwargs["data"].decode("utf-8")
    assert "PVR: Palazzo, The Nexus Vijaya Mall" in body
    assert "PVR: Sathyam, Royapettah" in body
    assert "...and" not in body


def test_send_ticket_alert_truncates_more_than_5_venues() -> None:
    venues = [f"Theater {i}" for i in range(1, 9)]  # 8 venues -> 5 shown + "...and 3 more"
    mock_resp = MagicMock(status_code=200, text="ok")

    with patch("notifier.load_dotenv"), patch(
        "notifier.requests.post", return_value=mock_resp
    ) as mock_post:
        result = send_ticket_alert(
            movie_name="Train",
            date_str="20261209",
            venues=venues,
            booking_url="https://in.bookmyshow.com/movies/chennai/train/buytickets/ET00522201/20261209",
            topic="explicit-topic",
        )

    assert result is True
    body = mock_post.call_args.kwargs["data"].decode("utf-8")
    for i in range(1, 6):
        assert f"Theater {i}" in body
    for i in range(6, 9):
        assert f"Theater {i}" not in body
    assert "...and 3 more" in body


def test_send_ticket_alert_raises_when_topic_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BMS_NTFY_TOPIC", raising=False)

    with patch("notifier.load_dotenv"):
        with pytest.raises(ValueError, match="BMS_NTFY_TOPIC"):
            send_ticket_alert(
                movie_name="Train",
                date_str="20261209",
                venues=["PVR: Palazzo, The Nexus Vijaya Mall"],
                booking_url="https://in.bookmyshow.com/movies/chennai/train/buytickets/ET00522201/20261209",
            )


def test_send_ticket_alert_returns_false_on_http_error_and_exception() -> None:
    mock_err_resp = MagicMock(status_code=500, text="Internal Server Error")
    with patch("notifier.load_dotenv"), patch(
        "notifier.requests.post", return_value=mock_err_resp
    ):
        assert (
            send_ticket_alert(
                movie_name="Train",
                date_str="20261209",
                venues=["PVR: Sathyam, Royapettah"],
                booking_url="https://in.bookmyshow.com/movies/chennai/train/buytickets/ET00522201/20261209",
                topic="explicit-topic",
            )
            is False
        )

    with patch("notifier.load_dotenv"), patch(
        "notifier.requests.post", side_effect=requests.Timeout("timed out")
    ):
        assert (
            send_ticket_alert(
                movie_name="Train",
                date_str="20261209",
                venues=["PVR: Sathyam, Royapettah"],
                booking_url="https://in.bookmyshow.com/movies/chennai/train/buytickets/ET00522201/20261209",
                topic="explicit-topic",
            )
            is False
        )
