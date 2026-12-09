import logging
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from fetcher import create_session, fetch_showtimes_html

logger = logging.getLogger(__name__)

EXPLORE_CHENNAI_URL = "https://in.bookmyshow.com/explore/movies-chennai"
EVENT_CODE_RE = re.compile(r"^ET\d+$", re.IGNORECASE)


def _slug_to_movie_name(slug: str) -> str:
    return " ".join(part.capitalize() for part in slug.split("-") if part)


def parse_bms_movie_url(url: str) -> dict[str, str] | None:
    """Parse a BookMyShow movie info or buytickets URL into movie metadata."""
    if not url or not isinstance(url, str):
        return None

    cleaned = url.strip()
    if not cleaned:
        return None

    parsed = urlparse(cleaned)
    if parsed.scheme and parsed.scheme not in {"http", "https"}:
        return None
    if parsed.netloc and "bookmyshow.com" not in parsed.netloc.lower():
        return None

    segments = [seg for seg in parsed.path.split("/") if seg]
    if "movies" not in [seg.lower() for seg in segments]:
        return None

    et_idx = None
    event_code = ""
    for idx, seg in enumerate(segments):
        if EVENT_CODE_RE.match(seg):
            et_idx = idx
            event_code = seg.upper()
            break

    if et_idx is None or et_idx == 0:
        return None

    prev_seg = segments[et_idx - 1].lower()
    if prev_seg == "buytickets":
        if et_idx < 2:
            return None
        slug = segments[et_idx - 2]
    else:
        slug = segments[et_idx - 1]

    if not slug or slug.lower() in {"movies", "buytickets"}:
        return None

    return {
        "movie_name": _slug_to_movie_name(slug),
        "slug": slug,
        "event_code": event_code,
    }


def fetch_chennai_movies() -> list[dict[str, str]]:
    """Fetch currently listed Chennai movies from BookMyShow explore page."""
    try:
        session = create_session()
        html = fetch_showtimes_html(session, EXPLORE_CHENNAI_URL, timeout=15)
        if not html:
            return []

        soup = BeautifulSoup(html, "html.parser")
        movies: list[dict[str, str]] = []
        seen_codes: set[str] = set()

        for anchor in soup.find_all("a", href=True):
            parsed = parse_bms_movie_url(anchor["href"])
            if not parsed:
                continue

            code = parsed["event_code"]
            if code in seen_codes:
                continue
            seen_codes.add(code)

            # Prefer image alt text if present and clean, else fallback to slug-derived title
            img = anchor.find("img", alt=True)
            alt_title = img["alt"].strip() if img and isinstance(img.get("alt"), str) else ""
            if alt_title and len(alt_title) <= 80:
                parsed["movie_name"] = alt_title

            movies.append(parsed)

        return movies
    except Exception as exc:
        logger.error("Failed to fetch Chennai movie catalog: %s", exc)
        return []
