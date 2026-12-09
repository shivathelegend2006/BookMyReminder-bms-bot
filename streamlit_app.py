from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import streamlit as st

from catalog import fetch_chennai_movies, parse_bms_movie_url
from fetcher import build_booking_url
from github_sync import is_github_mode, load_config_and_sha, load_state, save_config

try:
    IST = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:
    IST = timezone(timedelta(hours=5, minutes=30), name="IST")

# Friendly UI label -> reliable substring keyword matching BookMyShow Chennai venue names
THEATER_PRESETS: dict[str, str] = {
    "Palazzo": "Palazzo",
    "Sathyam": "Sathyam",
    "VR Chennai": "VR Chennai",
    "Luxe Phoenix": "Phoenix",
    "Rohini": "Rohini",
    "AGS T. Nagar": "T. Nagar",
    "AGS Maduravoyal": "Maduravoyal",
    "AGS OMR": "Navlur",
    "AGS Villivakkam": "Villivakkam",
    "INOX Marina Mall": "Marina Mall",
    "INOX Citi Centre": "Citi Centre",
    "INOX National": "Arcot Road",
    "Mayajaal": "Mayajaal",
    "Escape": "Escape",
}


def _apply_page_config_and_styles() -> None:
    st.set_page_config(page_title="BookMyReminder", page_icon="🎟️", layout="centered")
    st.markdown(
        """
        <style>
        .bms-header {
            background: linear-gradient(135deg, #FFFFFF 0%, #FFF0F3 100%);
            border: 1px solid #FFD6DF;
            border-left: 5px solid #F84464;
            border-radius: 12px;
            padding: 1rem 1.25rem;
            margin-bottom: 1rem;
        }
        .bms-header h1 {
            margin: 0;
            font-size: 1.65rem;
            color: #1F2533;
        }
        .bms-header p {
            margin: 0.25rem 0 0 0;
            color: #5C6475;
            font-size: 0.92rem;
        }
        .bms-card {
            background-color: #FFFFFF;
            border: 1px solid #ECEEF2;
            border-radius: 12px;
            padding: 0.9rem 1rem;
            margin-bottom: 0.65rem;
            box-shadow: 0 1px 3px rgba(31, 37, 51, 0.04);
        }
        .bms-badge {
            display: inline-block;
            padding: 0.15rem 0.55rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
        }
        .badge-watching {
            background-color: #FFF0F3;
            color: #D92344;
            border: 1px solid #FFC2CE;
        }
        .badge-notified {
            background-color: #E8F8F0;
            color: #16794F;
            border: 1px solid #B6E7CE;
        }
        .badge-expired {
            background-color: #F2F4F7;
            color: #667085;
            border: 1px solid #D0D5DD;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _get_app_password() -> str | None:
    try:
        if "APP_PASSWORD" in st.secrets:
            pw = str(st.secrets["APP_PASSWORD"]).strip()
            return pw or None
    except Exception:
        return None
    return None


def _check_password_gate() -> bool:
    expected = _get_app_password()
    if not expected:
        return True

    if st.session_state.get("authenticated"):
        return True

    st.markdown(
        '<div class="bms-header"><h1>🎟️ BookMyReminder</h1>'
        "<p>Chennai BookMyShow Ticket Alert Control Panel</p></div>",
        unsafe_allow_html=True,
    )
    with st.form("pin_gate"):
        entered = st.text_input("Enter PIN / Password", type="password")
        submitted = st.form_submit_button("Unlock", use_container_width=True)
        if submitted:
            if entered == expected:
                st.session_state["authenticated"] = True
                st.rerun()
            else:
                st.error("Incorrect PIN / Password.")
    return False


@st.cache_data(ttl=1800, show_spinner="Fetching Chennai movies...")
def get_cached_chennai_movies() -> list[dict[str, str]]:
    return fetch_chennai_movies()


def _format_display_date(date_str: str) -> str:
    try:
        return datetime.strptime(date_str, "%Y%m%d").strftime("%a, %d %b %Y")
    except ValueError:
        return date_str


def _watch_status(watch: dict, notified_keys: set[str], today_ist_str: str) -> str:
    event_code = watch.get("event_code", "")
    slug = watch.get("slug", "")
    date_str = str(watch.get("date", ""))
    event_prefix = f"{event_code}|{date_str}|"
    slug_prefix = f"{slug}|{date_str}|"
    if any(
        key.startswith(event_prefix) or (slug and key.startswith(slug_prefix))
        for key in notified_keys
    ):
        return "Notified"
    if date_str < today_ist_str:
        return "Expired"
    return "Watching"


def _combine_keywords(first: list[str], second: list[str]) -> list[str]:
    """Combine two theater keyword lists while preserving order and case-insensitive uniqueness."""
    combined: list[str] = []
    seen: set[str] = set()
    for item in [*first, *second]:
        cleaned = item.strip()
        if cleaned and cleaned.lower() not in seen:
            combined.append(cleaned)
            seen.add(cleaned.lower())
    return combined


def _merge_theaters(existing: list[str], incoming: list[str]) -> list[str]:
    """Merge theaters for two watches where an empty list means Any Theater (wildcard)."""
    if not existing or not incoming:
        return []
    return _combine_keywords(existing, incoming)


def main() -> None:
    _apply_page_config_and_styles()

    if not _check_password_gate():
        return

    mode_label = "GitHub Sync" if is_github_mode() else "Local Mode"
    st.markdown(
        f'<div class="bms-header"><h1>🎟️ BookMyReminder</h1>'
        f"<p>Chennai Showtime Alerts • <strong>{mode_label}</strong></p></div>",
        unsafe_allow_html=True,
    )

    try:
        config, config_sha = load_config_and_sha()
        state = load_state()
    except Exception as exc:
        st.error(f"Failed to load configuration/state: {exc}")
        return

    city = config.get("city", "chennai")
    watches: list[dict] = list(config.get("watches", []))
    notified_keys = set(state.get("notified", []))
    today_ist = datetime.now(IST).date()
    today_ist_str = today_ist.strftime("%Y%m%d")

    # --- Section 1: Add a Watch (reactive widgets without st.form) ---
    st.subheader("Add a Watch")

    col_mode, col_refresh = st.columns([3, 1])
    with col_mode:
        source_mode = st.radio(
            "Movie Source",
            options=["Pick from Chennai Now Showing", "Paste BookMyShow Movie URL"],
            horizontal=True,
            label_visibility="collapsed",
            key="watch_source_mode",
        )
    with col_refresh:
        if source_mode == "Pick from Chennai Now Showing":
            if st.button("🔄 Refresh", use_container_width=True):
                get_cached_chennai_movies.clear()
                st.rerun()

    selected_movie: dict[str, str] | None = None
    movie_url_input = ""

    if source_mode == "Pick from Chennai Now Showing":
        catalog_movies = get_cached_chennai_movies()
        if catalog_movies:
            labels = [f"{m['movie_name']} ({m['event_code']})" for m in catalog_movies]
            chosen_idx = st.selectbox(
                "Select Movie",
                options=range(len(catalog_movies)),
                format_func=lambda i: labels[i],
                key="watch_movie_select",
            )
            selected_movie = catalog_movies[chosen_idx]
        else:
            st.warning(
                "Could not load Chennai Now Showing list. Switch to 'Paste BookMyShow Movie URL' or try Refresh."
            )
    else:
        movie_url_input = st.text_input(
            "BookMyShow Movie URL",
            placeholder="https://in.bookmyshow.com/movies/chennai/train/ET00522201",
            key="watch_movie_url",
        )

    selected_date = st.date_input(
        "Target Show Date (IST)",
        value=today_ist,
        min_value=today_ist,
        key="watch_target_date",
    )

    any_format = st.checkbox(
        "Any Language / Format",
        value=True,
        key="watch_any_format",
    )
    any_theater = st.checkbox(
        "Any Theater (alert for all Chennai venues)",
        value=False,
        key="watch_any_theater",
    )
    selected_theater_labels = st.multiselect(
        "Preferred Chennai Theaters",
        options=list(THEATER_PRESETS.keys()),
        default=["Palazzo", "Sathyam"],
        disabled=any_theater,
        key="watch_selected_theaters",
    )
    custom_theaters_raw = st.text_input(
        "Custom Theater Keywords (optional, comma-separated)",
        placeholder="e.g. Vettri, Kamala, Kasi",
        disabled=any_theater,
        key="watch_custom_theaters",
    )

    if st.button("Add Watch", type="primary", use_container_width=True):
        if source_mode == "Paste BookMyShow Movie URL":
            selected_movie = parse_bms_movie_url(movie_url_input)
            if not selected_movie:
                st.error(
                    "Invalid BookMyShow movie URL. Expected a URL containing /movies/.../ET00..."
                )
                selected_movie = None

        if selected_movie:
            target_date_str = selected_date.strftime("%Y%m%d")
            if any_theater:
                theaters_list: list[str] = []
            else:
                preset_keywords = [
                    THEATER_PRESETS[label]
                    for label in selected_theater_labels
                    if label in THEATER_PRESETS
                ]
                custom_list = [
                    kw.strip() for kw in custom_theaters_raw.split(",") if kw.strip()
                ]
                theaters_list = _combine_keywords(preset_keywords, custom_list)

            if not any_theater and not theaters_list:
                st.warning("Select at least one theater or check 'Any Theater'.")
            else:
                existing_idx = next(
                    (
                        i
                        for i, w in enumerate(watches)
                        if w.get("event_code") == selected_movie["event_code"]
                        and str(w.get("date")) == target_date_str
                    ),
                    None,
                )

                if existing_idx is not None:
                    watches[existing_idx]["theaters"] = _merge_theaters(
                        watches[existing_idx].get("theaters", []), theaters_list
                    )
                    watches[existing_idx]["any_format"] = any_format
                    action_msg = (
                        f"Updated theaters for {selected_movie['movie_name']} ({target_date_str})."
                    )
                else:
                    watches.append(
                        {
                            "movie_name": selected_movie["movie_name"],
                            "slug": selected_movie["slug"],
                            "event_code": selected_movie["event_code"],
                            "date": target_date_str,
                            "theaters": theaters_list,
                            "any_format": any_format,
                        }
                    )
                    action_msg = (
                        f"Added watch for {selected_movie['movie_name']} ({target_date_str})."
                    )

                config["watches"] = watches
                try:
                    save_config(config, sha=config_sha)
                    st.success(action_msg)
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    st.divider()

    # --- Section 2: Active Watches ---
    st.subheader(f"Active Watches ({len(watches)})")

    has_expired = any(str(w.get("date", "")) < today_ist_str for w in watches)
    if has_expired:
        if st.button("🧹 Clean Up Expired Watches", use_container_width=True):
            config["watches"] = [
                w for w in watches if str(w.get("date", "")) >= today_ist_str
            ]
            try:
                save_config(config, sha=config_sha)
                st.success("Removed expired watches.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    if not watches:
        st.info("No watches configured yet. Add one above!")
        return

    for idx, watch in enumerate(watches):
        movie_name = watch.get("movie_name", "Unknown")
        slug = watch.get("slug", "")
        event_code = watch.get("event_code", "")
        date_str = str(watch.get("date", ""))
        theaters = watch.get("theaters", [])
        theater_label = ", ".join(theaters) if theaters else "Any Theater"
        format_label = "Any Language/Format" if watch.get("any_format", False) else "Exact Format Only"
        status = _watch_status(watch, notified_keys, today_ist_str)
        badge_cls = {
            "Watching": "badge-watching",
            "Notified": "badge-notified",
            "Expired": "badge-expired",
        }[status]
        booking_url = build_booking_url(city, slug, event_code, date_str)

        with st.container():
            st.markdown(
                f'<div class="bms-card">'
                f'<div style="display:flex;justify-content:space-between;align-items:center;">'
                f"<strong>{movie_name}</strong>"
                f'<span class="bms-badge {badge_cls}">{status}</span>'
                f"</div>"
                f'<div style="color:#5C6475;font-size:0.88rem;margin-top:0.25rem;">'
                f"📅 {_format_display_date(date_str)} &nbsp;•&nbsp; 🎬 {event_code} &nbsp;•&nbsp; 🌐 {format_label}<br/>"
                f"🏛️ {theater_label}"
                f"</div>"
                f"</div>",
                unsafe_allow_html=True,
            )
            c_link, c_del = st.columns([3, 1])
            with c_link:
                st.link_button("Open BookMyShow ↗", booking_url, use_container_width=True)
            with c_del:
                if st.button(
                    "🗑️ Delete",
                    key=f"del_{idx}_{event_code}_{date_str}",
                    use_container_width=True,
                ):
                    config["watches"] = [w for i, w in enumerate(watches) if i != idx]
                    try:
                        save_config(config, sha=config_sha)
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))


if __name__ == "__main__":
    main()
