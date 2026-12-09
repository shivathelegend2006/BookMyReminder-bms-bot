import json
import re
from typing import Any


def extract_initial_state(html: str) -> dict[str, Any] | None:
    """Extract and parse the JSON object from `window.__INITIAL_STATE__` safely."""
    if not html or not isinstance(html, str):
        return None

    match = re.search(r"window\.__INITIAL_STATE__\s*=", html)
    if not match:
        return None

    brace_idx = html.find("{", match.end())
    if brace_idx == -1:
        return None

    decoder = json.JSONDecoder()
    try:
        obj, _ = decoder.raw_decode(html, brace_idx)
    except (json.JSONDecodeError, ValueError):
        return None

    return obj if isinstance(obj, dict) else None


def _find_primary_dynamic_query(
    queries: dict[str, Any],
    event_code: str,
    target_date: str,
    city_code: str,
) -> dict[str, Any] | None:
    """Locate the `fetchPrimaryDynamic-...` query matching event, date, and city."""
    for key, query in queries.items():
        if not isinstance(key, str) or not key.startswith("fetchPrimaryDynamic-"):
            continue
        if not isinstance(query, dict):
            continue

        orig_args = query.get("originalArgs")
        if isinstance(orig_args, dict):
            if (
                orig_args.get("etCodes") == event_code
                and orig_args.get("dateCode") == target_date
                and orig_args.get("regionCode") == city_code
            ):
                return query
        elif event_code in key and target_date in key and city_code in key:
            return query

    return None


def _has_selected_target_date(top_sticky_widgets: Any, target_date: str) -> bool:
    """Verify that the active date widget in `topStickyWidgets` matches `target_date`."""
    if not isinstance(top_sticky_widgets, list):
        return False

    for widget in top_sticky_widgets:
        if not isinstance(widget, dict):
            continue
        items = widget.get("data")
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("styleId") == "date-selected":
                return item.get("id") == target_date

    return False


def parse_open_venues(
    html: str,
    event_code: str,
    target_date: str,
    city_code: str = "CHEN",
) -> list[dict[str, str]]:
    """Parse open venues for `event_code` on `target_date`, blocking silent date fallbacks."""
    state = extract_initial_state(html)
    if not state:
        return []

    sfa = state.get("showtimesFunctionalApi")
    if not isinstance(sfa, dict):
        return []

    queries = sfa.get("queries")
    if not isinstance(queries, dict):
        return []

    query = _find_primary_dynamic_query(queries, event_code, target_date, city_code)
    if not query:
        return []

    outer_data = query.get("data")
    if not isinstance(outer_data, dict):
        return []

    inner_data = outer_data.get("data")
    if not isinstance(inner_data, dict):
        return []

    # Block silent date fallbacks: toast must be None/empty and selected date must match target_date
    if inner_data.get("toast"):
        return []

    if not _has_selected_target_date(inner_data.get("topStickyWidgets"), target_date):
        return []

    showtime_widgets = inner_data.get("showtimeWidgets")
    if not isinstance(showtime_widgets, list):
        return []

    venues: list[dict[str, str]] = []
    seen_codes: set[str] = set()

    for widget in showtime_widgets:
        if not isinstance(widget, dict) or widget.get("type") != "groupList":
            continue
        groups = widget.get("data")
        if not isinstance(groups, list):
            continue
        for group in groups:
            if not isinstance(group, dict) or group.get("type") != "venueGroup":
                continue
            cards = group.get("data")
            if not isinstance(cards, list):
                continue
            for card in cards:
                if not isinstance(card, dict) or card.get("type") != "venue-card":
                    continue
                additional = card.get("additionalData")
                if not isinstance(additional, dict):
                    continue
                venue_code = additional.get("venueCode")
                venue_name = additional.get("venueName")
                if venue_code and venue_name and venue_code not in seen_codes:
                    seen_codes.add(venue_code)
                    venues.append(
                        {
                            "venue_code": str(venue_code),
                            "venue_name": str(venue_name),
                        }
                    )

    return venues


def match_theaters(
    venues: list[dict[str, str]],
    target_theaters: list[str],
) -> list[dict[str, str]]:
    """Filter venues by case-insensitive substring match against `target_theaters`."""
    if not venues:
        return []
    if not target_theaters:
        return list(venues)

    keywords = [kw.strip().lower() for kw in target_theaters if isinstance(kw, str) and kw.strip()]
    if not keywords:
        return list(venues)

    return [
        venue
        for venue in venues
        if any(kw in venue.get("venue_name", "").lower() for kw in keywords)
    ]
