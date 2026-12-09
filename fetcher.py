import logging

from curl_cffi.requests import Session

logger = logging.getLogger(__name__)

BMS_BASE_URL = "https://in.bookmyshow.com"

CLOUDFLARE_BLOCK_MARKERS = (
    "just a moment...",
    "attention required! | cloudflare",
    "cf-browser-verification",
    "cf-chl-bypass",
    "checking your browser before accessing",
    "you have been blocked",
)


def create_session() -> Session:
    """Create a shared curl_cffi Session impersonating Chrome."""
    return Session(impersonate="chrome")


def build_booking_url(city: str, slug: str, event_code: str, date: str) -> str:
    """Build the BookMyShow showtimes URL for a movie, city, and YYYYMMDD date."""
    return f"{BMS_BASE_URL}/movies/{city}/{slug}/buytickets/{event_code}/{date}"


def _is_cloudflare_block(html: str) -> bool:
    lower = html.lower()
    return any(marker in lower for marker in CLOUDFLARE_BLOCK_MARKERS)


def fetch_showtimes_html(
    session: Session,
    url: str,
    timeout: int = 15,
) -> str | None:
    """Fetch a BookMyShow showtimes page safely, returning None on errors or blocks."""
    try:
        resp = session.get(url, timeout=timeout)
    except Exception as exc:
        logger.error("Request failed for %s: %s", url, exc)
        return None

    logger.info("GET %s -> HTTP %s", url, resp.status_code)

    if resp.status_code != 200:
        logger.warning("Non-200 status (%s) for %s", resp.status_code, url)
        return None

    html = resp.text or ""
    if _is_cloudflare_block(html):
        logger.warning("Cloudflare/bot block detected for %s", url)
        return None

    return html
