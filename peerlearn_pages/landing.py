"""Landing page: animated logo over a moving cartoon background, and one big button to enter the site."""
import html

import streamlit as st

from ui.i18n import LANG_KEY, get_lang, t

_HIDE_CHROME = """<style>
[data-testid="stSidebar"], [data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stToolbar"] { display: none !important; }
.stApp [data-testid="stHeader"], .stApp header[data-testid="stHeader"] { background: transparent !important; background-color: transparent !important; backdrop-filter: none !important; box-shadow: none !important; }
</style>"""


def _logo_svg() -> str:
    """Animated logo: floating tile with a shine sweep, two orbits, ripples and twinkling stars."""
    return """<svg class="pl-logo" viewBox="0 0 240 240" width="260" height="260" role="img" aria-label="PeerLearn">
<defs>
<linearGradient id="lg-tile" x1="0" y1="0" x2="1" y2="1"><stop offset="0" style="stop-color:var(--pl-accent)"/><stop offset="1" style="stop-color:color-mix(in srgb, var(--pl-accent) 62%, #7a0d0d)"/></linearGradient>
<clipPath id="lg-clip"><rect x="64" y="64" width="112" height="112" rx="32"/></clipPath>
</defs>
<circle class="ripple r1" cx="120" cy="120" r="62" fill="none" stroke-width="2" style="stroke:var(--pl-accent)"/>
<circle class="ripple r2" cx="120" cy="120" r="62" fill="none" stroke-width="2" style="stroke:var(--pl-ai)"/>
<g class="lg-orbit a"><circle cx="120" cy="120" r="100" fill="none" stroke-width="1.6" stroke-dasharray="2 8" stroke-linecap="round" style="stroke:var(--pl-ai);stroke-opacity:.6"/>
<g transform="translate(120 20)"><circle r="15" style="fill:var(--pl-surface);stroke:var(--pl-ai)" stroke-width="2.5"/><path d="M-7 -4Q-3.5 -6 0 -3Q3.5 -6 7 -4V6Q3.5 4 0 7Q-3.5 4 -7 6Z" fill="none" stroke-width="2" stroke-linejoin="round" style="stroke:var(--pl-ai)"/></g>
<g transform="translate(20 120)"><circle r="15" style="fill:var(--pl-surface);stroke:var(--pl-warn)" stroke-width="2.5"/><path d="M0 -8A6 6 0 0 1 4 3V6H-4V3A6 6 0 0 1 0 -8ZM-3 9H3" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="stroke:var(--pl-warn)"/></g>
<g transform="translate(220 120)"><circle r="15" style="fill:var(--pl-surface);stroke:var(--pl-ok)" stroke-width="2.5"/><path d="M0 -8L2.3 -2.6L8 -2.2L3.6 1.6L5 7.5L0 4.4L-5 7.5L-3.6 1.6L-8 -2.2L-2.3 -2.6Z" fill="none" stroke-width="1.8" stroke-linejoin="round" style="stroke:var(--pl-ok)"/></g></g>
<g class="lg-orbit b"><circle cx="120" cy="120" r="78" fill="none" stroke-width="1.3" style="stroke:var(--pl-accent);stroke-opacity:.35"/><circle cx="120" cy="42" r="6" style="fill:var(--pl-accent)"/><circle cx="198" cy="120" r="4" style="fill:var(--pl-info)"/></g>
<g class="lg-core">
<rect x="64" y="64" width="112" height="112" rx="32" fill="url(#lg-tile)" stroke="#3b2a20" stroke-width="3.5"/>
<g clip-path="url(#lg-clip)"><rect class="shine" x="-60" y="40" width="34" height="170" fill="#fff" opacity=".34" transform="rotate(20 120 120)"/></g>
<text x="120" y="152" text-anchor="middle" font-family="Sora, Cairo, sans-serif" font-weight="800" font-size="76" fill="#fff" stroke="#3b2a20" stroke-width="2.2" paint-order="stroke">P</text>
<path d="M92 76L120 64L148 76L120 88Z" fill="#fff" stroke="#3b2a20" stroke-width="2.6" stroke-linejoin="round"/>
<path d="M104 82V92Q120 99 136 92V82" fill="none" stroke="#3b2a20" stroke-width="2.4"/>
</g>
<path class="tw t1" d="M206 54l3 9 9 3-9 3-3 9-3-9-9-3 9-3z" style="fill:var(--pl-ai)"/>
<path class="tw t2" d="M32 190l2.4 7 7 2.4-7 2.4-2.4 7-2.4-7-7-2.4 7-2.4z" style="fill:var(--pl-accent)"/>
<path class="tw t3" d="M40 50l2 6 6 2-6 2-2 6-2-6-6-2 6-2z" style="fill:var(--pl-warn)"/>
</svg>"""


def _enter(choice: str):
    st.session_state["entered"] = True
    st.session_state["auth_choice"] = choice


def _toggle_lang():
    st.session_state[LANG_KEY] = "en" if get_lang() == "ar" else "ar"


def _toggle_dark():
    st.session_state["ui_dark"] = not bool(st.session_state.get("ui_dark", False))


def render():
    st.markdown(_HIDE_CHROME, unsafe_allow_html=True)
    dark = bool(st.session_state.get("ui_dark", False))
    spacer, c_lang, c_dark = st.columns([8, 1.3, 1.3])
    c_lang.button("English" if get_lang() == "ar" else "العربية", key="land_lang", on_click=_toggle_lang,
                  use_container_width=True)
    c_dark.button("☀️" if dark else "🌙", key="land_dark", on_click=_toggle_dark, use_container_width=True,
                  help=t("Light / dark mode"))

    word = "PeerLearn"
    letters = "".join(f'<span style="animation-delay:{0.35 + i * 0.07:.2f}s" class="{"hl" if i >= 4 else ""}">{ch}</span>'
                      for i, ch in enumerate(word))
    tagline = html.escape(t("Learn together. Explain it once, help everyone."))
    chips = [("📚", t("Peer explanations")), ("🤖", t("AI study tutor")), ("🔥", t("Daily streaks")), ("🏆", t("Monthly leaderboard"))]
    chip_html = "".join(f'<span class="pl-lchip" style="animation-delay:{1.1 + i * 0.15:.2f}s"><i>{e}</i>{html.escape(label)}</span>'
                        for i, (e, label) in enumerate(chips))
    st.markdown(
        f"""<div class="pl-landing">
<div class="pl-aurora" aria-hidden="true"><i></i><i></i><i></i></div>
<div class="pl-logo-stage">{_logo_svg()}</div>
<h1 class="pl-wordmark" aria-label="PeerLearn">{letters}</h1>
<p class="pl-tagline">{tagline}</p>
<div class="pl-lchips">{chip_html}</div>
</div>""",
        unsafe_allow_html=True,
    )

    _, middle, _ = st.columns([1.2, 1.6, 1.2])
    with middle:
        st.button("🚀 " + t("Start your journey"), key="landing_start", type="primary", use_container_width=True,
                  on_click=_enter, args=("Login",))
        a, b = st.columns(2)
        a.button(t("Sign in"), key="landing_signin", use_container_width=True, on_click=_enter, args=("Login",))
        b.button(t("Create account"), key="landing_signup", use_container_width=True, on_click=_enter, args=("Register",))
