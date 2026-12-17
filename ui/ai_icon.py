"""Animated 'AI learning assistant' icon (pure inline SVG + CSS, no JavaScript).

Animations live in ui/theme.css (.pl-ai-icon). They respect prefers-reduced-motion
and take their colours from the active light/dark tokens.
"""


def ai_icon(size: int = 72, thinking: bool = False, uid: str = "a") -> str:
    """Return the icon as an HTML string. `uid` keeps gradient ids unique per instance."""
    state = " is-thinking" if thinking else ""
    return f"""<svg class="pl-ai-icon{state}" width="{size}" height="{size}" viewBox="0 0 120 120"
 xmlns="http://www.w3.org/2000/svg" role="img" aria-label="AI learning assistant">
<defs>
<radialGradient id="plg-{uid}" cx="50%" cy="50%" r="50%">
<stop offset="0" style="stop-color:var(--pl-ai);stop-opacity:.5"/><stop offset="1" style="stop-color:var(--pl-ai);stop-opacity:0"/>
</radialGradient>
<linearGradient id="plc-{uid}" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" style="stop-color:var(--pl-ai)"/><stop offset="1" style="stop-color:var(--pl-accent)"/>
</linearGradient>
</defs>
<circle class="glow" cx="60" cy="60" r="57" fill="url(#plg-{uid})"/>
<g class="orbit-a">
<circle cx="60" cy="60" r="48" fill="none" stroke-width="1.5" stroke-dasharray="1.5 7" stroke-linecap="round" style="stroke:var(--pl-ai);stroke-opacity:.55"/>
<circle cx="108" cy="60" r="4.6" style="fill:var(--pl-ai)"/>
</g>
<g class="orbit-b">
<circle cx="60" cy="60" r="35" fill="none" stroke-width="1.2" style="stroke:var(--pl-accent);stroke-opacity:.35"/>
<circle cx="60" cy="25" r="3.6" style="fill:var(--pl-accent)"/>
</g>
<g class="core">
<circle cx="60" cy="60" r="22" fill="url(#plc-{uid})"/>
<ellipse cx="52.5" cy="50.5" rx="9" ry="5" fill="#fff" opacity=".22" transform="rotate(-32 52.5 50.5)"/>
<path class="spark" fill="#fff" d="M60 45.5l3.3 11.2L74.5 60l-11.2 3.3L60 74.5l-3.3-11.2L45.5 60l11.2-3.3z"/>
</g>
<path class="tw" d="M98 20l1.9 5.6 5.6 1.9-5.6 1.9L98 35l-1.9-5.6-5.6-1.9 5.6-1.9z" style="fill:var(--pl-ai)"/>
<path class="tw d2" d="M19 93l1.5 4.5 4.5 1.5-4.5 1.5L19 105l-1.5-4.5L13 99l4.5-1.5z" style="fill:var(--pl-accent)"/>
<path class="tw d3" d="M22 24l1.1 3.3 3.3 1.1-3.3 1.1L22 33l-1.1-3.3-3.3-1.1 3.3-1.1z" style="fill:var(--pl-ai)"/>
</svg>"""


def thinking_indicator(label: str, size: int = 38) -> str:
    """Icon in 'thinking' mode + label + bouncing dots, shown while a request is running."""
    return (f'<div class="pl-thinking">{ai_icon(size, thinking=True, uid="think")}'
            f'<span>{label}</span><span class="pl-dots"><span></span><span></span><span></span></span></div>')
