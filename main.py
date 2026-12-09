import argparse
import json
import logging
import random
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fetcher import build_booking_url, create_session, fetch_showtimes_html
from notifier import send_ticket_alert
from parser import match_theaters, parse_open_venues

logger = logging.getLogger(__name__)

try:
    IST = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:
    IST = timezone(timedelta(hours=5, minutes=30), name="IST")
DEFAULT_CONFIG_PATH = Path("config.json")
DEFAULT_STATE_PATH = Path("state.json")


def get_ist_today_str() -> str:
    """Return today's date in IST (Asia/Kolkata) formatted as YYYYMMDD."""
    return datetime.now(IST).strftime("%Y%m%d")


def load_config(config_path: Path) -> dict[str, Any]:
    """Load watch configuration from JSON."""
    return json.loads(config_path.read_text(encoding="utf-8"))


def load_state(state_path: Path, create_if_missing: bool = True) -> dict[str, list[str]]:
    """Load persisted notification state, creating an empty state file if missing."""
    if not state_path.exists():
        empty_state: dict[str, list[str]] = {"notified": []}
        if create_if_missing:
            save_state(state_path, empty_state)
        return empty_state

    data = json.loads(state_path.read_text(encoding="utf-8"))
    notified = data.get("notified", [])
    return {"notified": list(notified) if isinstance(notified, list) else []}


def save_state(state_path: Path, state: dict[str, list[str]]) -> None:
    """Persist notification state to JSON."""
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def run_once(
    config_path: Path = DEFAULT_CONFIG_PATH,
    state_path: Path = DEFAULT_STATE_PATH,
    dry_run: bool = False,
) -> int:
    """Check all active watches once and send grouped alerts for newly opened venues."""
    config = load_config(config_path)
    state = load_state(state_path, create_if_missing=not dry_run)
    notified_set = set(state["notified"])

    city = config.get("city", "chennai")
    city_code = config.get("city_code", "CHEN")
    watches = config.get("watches", [])

    today_ist = get_ist_today_str()
    active_watches = []
    for watch in watches:
        watch_date = str(watch.get("date", ""))
        if watch_date < today_ist:
            logger.info(
                "Skipping expired watch: %s (%s) on %s (today IST: %s)",
                watch.get("movie_name"),
                watch.get("event_code"),
                watch_date,
                today_ist,
            )
            continue
        active_watches.append(watch)

    if not active_watches:
        logger.info("No active watches to check.")
        return 0

    alerts_triggered = 0
    session = create_session()

    for idx, watch in enumerate(active_watches):
        if idx > 0:
            time.sleep(random.uniform(1.0, 2.5))

        movie_name = watch["movie_name"]
        slug = watch["slug"]
        event_code = watch["event_code"]
        date_str = str(watch["date"])
        target_theaters = watch.get("theaters", [])

        booking_url = build_booking_url(city, slug, event_code, date_str)
        html = fetch_showtimes_html(session, booking_url)
        if html is None:
            continue

        open_venues = parse_open_venues(
            html,
            event_code=event_code,
            target_date=date_str,
            city_code=city_code,
        )
        matched_venues = match_theaters(open_venues, target_theaters)

        new_items: list[tuple[str, dict[str, str]]] = []
        for venue in matched_venues:
            dedup_key = f"{event_code}|{date_str}|{venue['venue_code']}"
            if dedup_key not in notified_set:
                new_items.append((dedup_key, venue))

        if not new_items:
            logger.info("No new open venues for %s (%s) on %s.", movie_name, event_code, date_str)
            continue

        venue_names = [venue["venue_name"] for _, venue in new_items]
        new_keys = [key for key, _ in new_items]

        if dry_run:
            print(
                f"[DRY RUN] Would notify for {movie_name} ({date_str}): "
                f"{', '.join(venue_names)} | {booking_url}"
            )
            alerts_triggered += 1
            continue

        if send_ticket_alert(movie_name, date_str, venue_names, booking_url):
            state["notified"].extend(new_keys)
            notified_set.update(new_keys)
            save_state(state_path, state)
            alerts_triggered += 1
            logger.info(
                "Alert sent and state updated for %s (%s): %d venue(s).",
                movie_name,
                date_str,
                len(new_keys),
            )

    return alerts_triggered


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    arg_parser = argparse.ArgumentParser(description="BookMyShow Chennai Ticket Reminder Bot")
    arg_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Check watches and print what would trigger without sending alerts or modifying state.json.",
    )
    args = arg_parser.parse_args()
    run_once(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
