"""The Streamlit client only talks to the local API."""
import logging

import httpx
import streamlit as st

BASE = "http://127.0.0.1:8000"


def call(method: str, path: str, **kwargs) -> httpx.Response:
    """Keep the exception boundary outside cached functions."""
    response = httpx.request(method, BASE + path, timeout=kwargs.pop("timeout", 20), trust_env=False, **kwargs)
    return response.raise_for_status()


def report(exc: httpx.HTTPError) -> None:
    """Display validation errors in the current page or dialog."""
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500:
        detail = exc.response.json().get("detail", "Check the supplied values.")
        if isinstance(detail, list):
            detail = " · ".join(f"{e['loc'][-1]} — {e['msg']}" for e in detail)
        if isinstance(detail, dict):
            detail = detail.get("message", "Check the supplied values.")
        st.error(str(detail))
        st.stop()
    logging.warning("Library API failed: %s", type(exc).__name__)
    st.error("The library service is unavailable. Check FastAPI on port 8000 and retry.")
    if st.button("Retry"):
        read.clear()
        st.rerun()
    st.stop()


def request(method: str, path: str, **kwargs) -> httpx.Response:
    try:
        return call(method, path, **kwargs)
    except httpx.HTTPError as exc:
        report(exc)


@st.cache_data(ttl=12, max_entries=128, show_spinner=False)
def read(path: str, params: dict) -> tuple:
    response = call("GET", path, params=params)
    binary = path.endswith(("/export", ".csv"))
    return (response.content if binary else response.json(),
            int(response.headers.get("X-Total-Count", 0)))


def page(path: str, **params) -> tuple:
    try:
        return read(path, params)
    except httpx.HTTPError as exc:
        report(exc)


def get(path: str, **params):
    return page(path, **params)[0]


def write(method: str, path: str, payload: dict | None, message: str, **kwargs) -> None:
    """Refresh every dependent view after a confirmed write."""
    if payload is not None:
        kwargs["json"] = payload
    response = request(method, path, **kwargs)
    body = response.json() if response.content else {}
    warning = body.get("warning") if isinstance(body, dict) else None
    read.clear()
    state = st.session_state
    state.notice = message
    state.warning = warning
    state.revision += 1
    for key in ("sql_result", "snapshot", "pending_loan", "jump", "csv_preview"):
        state.pop(key, None)
    st.rerun()
