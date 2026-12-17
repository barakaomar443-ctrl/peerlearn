"""Light / dark theme for PeerLearn.

All colours live in the token tables below. ``theme.css`` only ever reads
``var(--pl-*)`` so both modes are styled by the same rules and cannot drift
apart. Streamlit itself is configured as a light theme in
``.streamlit/config.toml``; the dark palette is applied on top of it here,
including the widgets Streamlit paints itself (selects, alerts, tables, charts).
"""

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import streamlit as st

LIGHT = {
    "bg": "#f6f5f2", "surface": "#ffffff", "surface2": "#efede8", "text": "#1b1a18",
    "muted": "#5d594f", "border": "#e0dcd2", "border-strong": "#c4bfb2",
    "accent": "#d42a2a", "accent-hover": "#b21f1f", "on-accent": "#ffffff", "accent-soft": "#fbe8e6",
    "ai": "#6a4cf0", "ai-soft": "#eeeaff",
    "ok": "#17803f", "ok-soft": "#e3f4e9", "warn": "#9a5b00", "warn-soft": "#fff1d6",
    "danger": "#c62828", "danger-soft": "#fde8e7", "info": "#1a64c4", "info-soft": "#e5effb",
    "sidebar": "#eeebe4", "input": "#ffffff", "hover": "#f0ede6",
    "code-bg": "#f3f1ec", "code-text": "#2b2a27",
    "hero-from": "#ffffff", "hero-to": "#f7ece9", "hero-glow": "rgba(106,76,240,.13)",
    "shadow": "0 8px 24px rgba(40,30,15,.10)",
}
DARK = {
    "bg": "#0f1115", "surface": "#171a20", "surface2": "#1f232b", "text": "#ecebe8",
    "muted": "#a4a9b3", "border": "#2a2f39", "border-strong": "#3b4150",
    "accent": "#ff6a5f", "accent-hover": "#ff8a81", "on-accent": "#1c0806", "accent-soft": "rgba(255,106,95,.15)",
    "ai": "#a995ff", "ai-soft": "rgba(169,149,255,.16)",
    "ok": "#5bd08a", "ok-soft": "rgba(91,208,138,.13)", "warn": "#f2b84b", "warn-soft": "rgba(242,184,75,.13)",
    "danger": "#ff8079", "danger-soft": "rgba(255,128,121,.14)", "info": "#77b8ff", "info-soft": "rgba(119,184,255,.13)",
    "sidebar": "#0b0d11", "input": "#12151a", "hover": "#1c2028",
    "code-bg": "#0c0e12", "code-text": "#e6e4df",
    "hero-from": "#181b22", "hero-to": "#1d1a22", "hero-glow": "rgba(169,149,255,.20)",
    "shadow": "0 10px 30px rgba(0,0,0,.55)",
}

_FONTS = ("@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700"
          "&family=Inter:wght@400;500;600&family=Sora:wght@600;700&display=swap');")

# Navigation icons (24x24, stroke style). Order matches the sidebar menu in app.py.
_NAV_ICONS = [
    "M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z",                                   # dashboard
    "M2 4h6a4 4 0 0 1 4 4v13a3 3 0 0 0-3-3H2zM22 4h-6a4 4 0 0 0-4 4v13a3 3 0 0 1 3-3h7z",           # explanations
    "M12 2 2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5",                                      # subjects
    "M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1z",                                           # library
    "M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75",  # groups
    "M5 2h14a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1zM8 6h8M8 11h.01M12 11h.01M16 11h.01M8 15h.01M12 15h.01M16 15h.01M8 18h.01M12 18h.01M16 18h.01",  # gpa
    "M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7c.6.5 1 1.3 1 2.3h6c0-1 .4-1.8 1-2.3A7 7 0 0 0 12 2z",     # recommendations
    "M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3zM19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15z",  # ai
    "M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0zM17 5h3v2a3 3 0 0 1-3 3M7 5H4v2a3 3 0 0 0 3 3",         # progress
    "M3 3v18h18M7 16V9M12 16V5M17 16v-4",                                                           # analytics
    "M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0",                          # notifications
    "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",                  # profile
    "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z",                                                   # admin
]


def _icon_uri(path: str) -> str:
    svg = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' "
           f"stroke-width='2' stroke-linecap='round' stroke-linejoin='round'><path d='{path}'/></svg>")
    return f'url("data:image/svg+xml,{quote(svg)}")'


_CSS_PATH = Path(__file__).with_name("theme.css")


@lru_cache(maxsize=2)
def _read_css(mtime: float) -> str:
    return _CSS_PATH.read_text(encoding="utf-8")


def _static_css() -> str:
    """theme.css, re-read automatically whenever the file changes."""
    return _read_css(_CSS_PATH.stat().st_mtime)


@lru_cache(maxsize=1)
def _nav_icon_css() -> str:
    rules = [
        f'.st-key-nav_page [data-testid="stRadioGroup"] > div:nth-child({i}) > label {{ --ico: {_icon_uri(p)}; }}'
        for i, p in enumerate(_NAV_ICONS, start=1)
    ]
    return "\n".join(rules)


# Streamlit draws dataframes (canvas) and Vega charts with its own light palette.
# In dark mode they are inverted, with hue-rotate so reds stay red.
_DARK_ONLY = """
[data-testid="stDataFrame"], [data-testid="stArrowVegaLiteChart"], [data-testid="stVegaLiteChart"] {
    filter: invert(.95) hue-rotate(180deg); border-radius: 10px;
}
"""


def theme_tokens(dark_mode: bool) -> dict:
    return DARK if dark_mode else LIGHT


def apply_theme(dark_mode: bool = False) -> None:
    tokens = theme_tokens(dark_mode)
    root = "\n".join(f"--pl-{name}: {value};" for name, value in tokens.items())
    scheme = "dark" if dark_mode else "light"
    css = (f"{_FONTS}\n:root {{ color-scheme: {scheme}; {root} }}\n"
           f"{_static_css()}\n{_nav_icon_css()}\n{_DARK_ONLY if dark_mode else ''}")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
