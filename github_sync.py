import base64
import json
import os
from pathlib import Path
from typing import Any

import requests

DEFAULT_CONFIG_PATH = Path("config.json")
DEFAULT_STATE_PATH = Path("state.json")
GITHUB_API_BASE = "https://api.github.com"
REQUEST_TIMEOUT = 15


def _read_setting(key: str, default: str = "") -> str:
    """Read a setting from Streamlit secrets (if available) or environment variables."""
    try:
        import streamlit as st

        if key in st.secrets:
            val = str(st.secrets[key]).strip()
            if val:
                return val
    except Exception:
        pass

    return os.getenv(key, default).strip()


def _get_github_settings() -> tuple[str, str, str] | None:
    token = _read_setting("GITHUB_TOKEN")
    repo = _read_setting("GITHUB_REPO")
    branch = _read_setting("GITHUB_BRANCH", "main") or "main"
    if token and repo:
        return token, repo, branch
    return None


def is_github_mode() -> bool:
    """Return True when GITHUB_TOKEN and GITHUB_REPO are configured."""
    return _get_github_settings() is not None


def _github_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _github_get_json(path: str) -> tuple[dict[str, Any] | None, str | None]:
    settings = _get_github_settings()
    assert settings is not None
    token, repo, branch = settings

    url = f"{GITHUB_API_BASE}/repos/{repo}/contents/{path}"
    resp = requests.get(
        url,
        headers=_github_headers(token),
        params={"ref": branch},
        timeout=REQUEST_TIMEOUT,
    )
    if resp.status_code == 404:
        return None, None
    if resp.status_code != 200:
        raise RuntimeError(f"GitHub GET {path} failed ({resp.status_code}): {resp.text[:200]}")

    payload = resp.json()
    raw_b64 = payload.get("content", "")
    decoded = base64.b64decode(raw_b64).decode("utf-8")
    return json.loads(decoded), payload.get("sha")


def load_config_and_sha() -> tuple[dict[str, Any], str | None]:
    """Load config.json and its GitHub SHA (None in local mode)."""
    if is_github_mode():
        data, sha = _github_get_json("config.json")
        if data is None:
            return {"city": "chennai", "city_code": "CHEN", "watches": []}, None
        return data, sha

    if not DEFAULT_CONFIG_PATH.exists():
        return {"city": "chennai", "city_code": "CHEN", "watches": []}, None
    return json.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")), None


def save_config(
    config: dict[str, Any],
    sha: str | None = None,
    commit_message: str = "chore: update watches via BookMyReminder UI",
) -> str | None:
    """Save config.json to GitHub (with SHA conflict handling) or local disk."""
    serialized = json.dumps(config, indent=2) + "\n"

    if is_github_mode():
        settings = _get_github_settings()
        assert settings is not None
        token, repo, branch = settings

        url = f"{GITHUB_API_BASE}/repos/{repo}/contents/config.json"
        body: dict[str, Any] = {
            "message": commit_message,
            "content": base64.b64encode(serialized.encode("utf-8")).decode("ascii"),
            "branch": branch,
        }
        if sha:
            body["sha"] = sha

        resp = requests.put(
            url,
            headers=_github_headers(token),
            json=body,
            timeout=REQUEST_TIMEOUT,
        )
        if resp.status_code == 409:
            raise RuntimeError(
                "Conflict (409): config.json changed remotely while you were editing. "
                "Please reload the page and try again."
            )
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"GitHub PUT config.json failed ({resp.status_code}): {resp.text[:200]}")

        return resp.json().get("content", {}).get("sha")

    DEFAULT_CONFIG_PATH.write_text(serialized, encoding="utf-8")
    return None


def load_state() -> dict[str, list[str]]:
    """Load state.json from GitHub or local disk."""
    if is_github_mode():
        data, _ = _github_get_json("state.json")
        if isinstance(data, dict) and isinstance(data.get("notified"), list):
            return {"notified": list(data["notified"])}
        return {"notified": []}

    if not DEFAULT_STATE_PATH.exists():
        return {"notified": []}
    data = json.loads(DEFAULT_STATE_PATH.read_text(encoding="utf-8"))
    notified = data.get("notified", [])
    return {"notified": list(notified) if isinstance(notified, list) else []}
