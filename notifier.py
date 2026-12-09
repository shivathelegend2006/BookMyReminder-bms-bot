import argparse
import logging
import os
from datetime import datetime

import requests
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

NTFY_BASE_URL = "https://ntfy.sh"
DEFAULT_TIMEOUT_SECONDS = 10
MAX_VENUES_IN_BODY = 5


def _format_date(date_str: str) -> str:
    """Format a YYYYMMDD date string into a readable ASCII date, falling back to input."""
    try:
        return datetime.strptime(date_str, "%Y%m%d").strftime("%d %b %Y")
    except ValueError:
        return date_str


def send_ticket_alert(
    movie_name: str,
    date_str: str,
    venues: list[str],
    booking_url: str,
    topic: str | None = None,
) -> bool:
    """Send an ntfy.sh push notification when tickets open for matched venues."""
    load_dotenv()

    resolved_topic = topic if topic is not None else os.getenv("BMS_NTFY_TOPIC")
    if not resolved_topic or not resolved_topic.strip():
        raise ValueError(
            "BMS_NTFY_TOPIC is missing or empty. Set it in .env or pass topic explicitly."
        )
    resolved_topic = resolved_topic.strip()

    formatted_date = _format_date(date_str)
    title = f"Tickets Open: {movie_name} ({formatted_date})"

    displayed_venues = venues[:MAX_VENUES_IN_BODY]
    body_lines = [f"Showtimes open on {formatted_date}:"]
    body_lines.extend(f"- {venue}" for venue in displayed_venues)
    if len(venues) > MAX_VENUES_IN_BODY:
        body_lines.append(f"...and {len(venues) - MAX_VENUES_IN_BODY} more")
    body = "\n".join(body_lines)

    headers = {
        "Title": title,
        "Priority": "5",
        "Tags": "ticket",
        "Click": booking_url,
    }
    url = f"{NTFY_BASE_URL}/{resolved_topic}"

    try:
        resp = requests.post(
            url,
            data=body.encode("utf-8"),
            headers=headers,
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        logger.error("Failed to send ntfy alert to %s: %s", url, exc)
        return False

    if 200 <= resp.status_code < 300:
        return True

    logger.error(
        "ntfy alert to %s returned HTTP %s: %s",
        url,
        resp.status_code,
        resp.text[:200],
    )
    return False


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    arg_parser = argparse.ArgumentParser(description="Send a BookMyShow ntfy.sh alert.")
    arg_parser.add_argument(
        "--test",
        action="store_true",
        help="Send a sample Chennai ticket alert using BMS_NTFY_TOPIC from .env.",
    )
    args = arg_parser.parse_args()

    if args.test:
        ok = send_ticket_alert(
            movie_name="Train",
            date_str="20261209",
            venues=[
                "PVR: Palazzo, The Nexus Vijaya Mall",
                "PVR: Sathyam, Royapettah",
            ],
            booking_url="https://in.bookmyshow.com/movies/chennai/train/buytickets/ET00522201/20261209",
        )
        if ok:
            print("Test alert sent successfully.")
        else:
            raise SystemExit(1)
