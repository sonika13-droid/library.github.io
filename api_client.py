"""Loopback-only HTTP transport and short-lived read cache."""
import logging
import httpx
import streamlit as st

BASE = "http://127.0.0.1:8000"


def request(method: str, path: str, **kwargs) -> httpx.Response:
    """Translate API errors into actionable messages without exposing raw traces."""
    try:
        response = httpx.request(method, BASE + path, timeout=10, trust_env=False, **kwargs)
        response.raise_for_status()
        return response
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code < 500:
            detail = exc.response.json()["detail"]
            if isinstance(detail, list):
                detail = " · ".join(f"{e['loc'][-1]} — {e['msg']}" for e in detail)
            st.error(str(detail))
            st.stop()
        logging.warning("API returned %s", exc.response.status_code)
    except httpx.HTTPError as exc:
        logging.warning("API unavailable: %s", type(exc).__name__)
    st.sidebar.error("API offline")
    st.error("Cannot reach the library. Check FastAPI on port 8000, then try again.")
    if st.button("Retry"):
        read.clear()
        st.rerun()
    st.stop()


@st.cache_data(ttl=12, show_spinner=False, max_entries=128)
def read(path: str, params: dict) -> tuple:
    """Cache data, not connections or error responses."""
    r = request("GET", path, params=params)
    return (r.content if path.endswith("/export") else r.json(),
            int(r.headers.get("X-Total-Count", 0)))


def write(method: str, path: str, payload: dict, message: str) -> None:
    """Refresh all pages, charts and downloads after a successful mutation."""
    request(method, path, json=payload)
    read.clear()
    st.session_state.notice = message
    st.session_state.revision += 1
    st.rerun()
