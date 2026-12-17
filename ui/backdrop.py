"""Animated cartoon doodles behind the page (pure CSS animation, no JavaScript).

The element is `position: fixed; pointer-events: none` and paints behind the content;
colours follow the active light/dark tokens. It is hidden for reduced-motion users.
"""

_G = 'fill="currentColor" fill-opacity=".16" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"'

_ICONS = {
    "book": '<path d="M8 14Q20 10 32 16Q44 10 56 14V50Q44 46 32 52Q20 46 8 50Z"/><path d="M32 16V52"/><path d="M14 24Q20 22 26 25M38 25Q44 22 50 24"/>',
    "pencil": '<path d="M12 52L16 40L44 12L52 20L24 48Z"/><path d="M40 16L48 24"/><path d="M16 40L24 48"/>',
    "bulb": '<path d="M32 8A16 16 0 0 1 42 38V44H22V38A16 16 0 0 1 32 8Z"/><path d="M24 50H40M27 56H37"/><path d="M28 32L32 24L36 32"/>',
    "rocket": '<path d="M32 6C44 14 46 32 40 46H24C18 32 20 14 32 6Z"/><circle cx="32" cy="24" r="5"/><path d="M24 40L14 50H22ZM40 40L50 50H42Z"/><path d="M28 50Q32 62 36 50"/>',
    "star": '<path d="M32 6L39 24L58 25L43 37L48 56L32 45L16 56L21 37L6 25L25 24Z"/>',
    "atom": '<ellipse cx="32" cy="32" rx="26" ry="10"/><ellipse cx="32" cy="32" rx="26" ry="10" transform="rotate(60 32 32)"/><ellipse cx="32" cy="32" rx="26" ry="10" transform="rotate(120 32 32)"/><circle cx="32" cy="32" r="4"/>',
    "cap": '<path d="M32 12L58 24L32 36L6 24Z"/><path d="M16 31V43Q32 52 48 43V31"/><path d="M58 24V40"/>',
    "flask": '<path d="M26 8H38"/><path d="M28 8V26L12 52Q10 58 16 58H48Q54 58 52 52L36 26V8"/><path d="M20 44H44"/><circle cx="30" cy="51" r="2"/><circle cx="38" cy="48" r="2"/>',
    "calc": '<rect x="14" y="6" width="36" height="52" rx="6"/><rect x="20" y="12" width="24" height="12" rx="2"/><path d="M22 34h.1M32 34h.1M42 34h.1M22 43h.1M32 43h.1M42 43h.1M22 52h.1M32 52h.1M42 52h.1"/>',
    "cloud": '<path d="M18 46Q6 46 8 34Q10 24 22 26Q26 12 40 16Q52 18 50 30Q60 32 56 42Q54 46 48 46Z"/><path d="M26 34h.1M38 34h.1"/><path d="M28 39Q32 43 36 39"/>',
    "planet": '<circle cx="32" cy="32" r="14"/><ellipse cx="32" cy="32" rx="28" ry="8" transform="rotate(-20 32 32)"/>',
    "sparkle": '<path d="M32 6L37 27L58 32L37 37L32 58L27 37L6 32L27 27Z"/>',
}

# (icon, colour token, left %, top %, size px, animation class, delay s)
_DOODLES = [
    ("book", "accent", 4, 12, 64, "float", 0), ("bulb", "warn", 92, 9, 58, "float2", 1.2),
    ("atom", "ai", 88, 44, 78, "spin", 0), ("pencil", "ok", 7, 58, 60, "float2", .6),
    ("star", "warn", 22, 6, 36, "twinkle", .3), ("cap", "info", 94, 76, 66, "float", 2),
    ("flask", "ai", 3, 86, 58, "float2", 1.6), ("cloud", "info", 40, 3, 72, "drift", 0),
    ("planet", "accent", 80, 88, 70, "float", .9), ("calc", "ok", 50, 90, 54, "float2", 2.4),
    ("sparkle", "ai", 62, 12, 34, "twinkle", 1.1), ("sparkle", "accent", 14, 38, 30, "twinkle", 1.9),
    ("star", "ai", 75, 62, 30, "twinkle", .7), ("rocket", "accent", -6, 100, 70, "fly", 0),
]


def backdrop_html() -> str:
    items = []
    for icon, tone, left, top, size, anim, delay in _DOODLES:
        items.append(
            f'<span class="pl-doodle {anim} t-{tone}" style="left:{left}%;top:{top}%;width:{size}px;height:{size}px;animation-delay:{delay}s">'
            f'<svg viewBox="0 0 64 64" width="100%" height="100%" {_G}>{_ICONS[icon]}</svg></span>')
    return f'<div class="pl-backdrop" aria-hidden="true">{"".join(items)}</div>'
