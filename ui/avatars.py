"""Cartoon avatars: one themed character per calendar month (pure inline SVG).

The overall #1 student of each finished month wins that month's avatar; the current
leader wears it with a crown. Same face every month, different hat/accessory/colour.
"""

# month -> (background, accent)
_THEME = {
    1: ("#dbeafe", "#3b82f6"), 2: ("#ffe4ec", "#ec4899"), 3: ("#dcfce7", "#22c55e"),
    4: ("#cffafe", "#06b6d4"), 5: ("#fef3c7", "#f59e0b"), 6: ("#ffedd5", "#f97316"),
    7: ("#ccfbf1", "#14b8a6"), 8: ("#fee2e2", "#ef4444"), 9: ("#ede9fe", "#8b5cf6"),
    10: ("#ffedd5", "#ea580c"), 11: ("#f5e6d3", "#a16207"), 12: ("#fee2e2", "#dc2626"),
}
_NAMES = {
    1: ("Winter Beanie", "قبعة الشتاء"), 2: ("Heart Buddy", "صاحب القلوب"), 3: ("Flower Crown", "تاج الزهور"),
    4: ("Rainy Day", "يوم ممطر"), 5: ("Sun Hat", "قبعة الشمس"), 6: ("Cool Shades", "نظارة شمس"),
    7: ("Music Lover", "عاشق الموسيقى"), 8: ("Cap Star", "نجم الكاب"), 9: ("Graduate", "الخريج"),
    10: ("Spooky Wizard", "الساحر"), 11: ("Autumn Leaf", "ورقة الخريف"), 12: ("Snow Santa", "بابا نويل"),
}
_STROKE = "#3b2a20"


def avatar_name(month: int, lang: str = "en") -> str:
    return _NAMES[month][1 if lang == "ar" else 0]


def _hat(month: int, c: str) -> str:
    s = f'stroke="{_STROKE}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"'
    if month == 1:
        return (f'<path d="M26 42 Q50 4 74 42 Z" fill="{c}" {s}/><rect x="23" y="38" width="54" height="10" rx="5" fill="#fff" {s}/>'
                f'<circle cx="50" cy="9" r="6" fill="#fff" {s}/>')
    if month == 2:
        h = 'M0 -3 C-7 -11 -13 0 0 9 C13 0 7 -11 0 -3 Z'
        return (f'<path d="{h}" transform="translate(28 22) scale(1.1)" fill="{c}" {s}/>'
                f'<path d="{h}" transform="translate(72 16) scale(.8)" fill="#fb7185" {s}/>'
                f'<path d="{h}" transform="translate(50 10) scale(.6)" fill="#fda4af" {s}/>')
    if month == 3:
        dots = "".join(f'<circle cx="{x}" cy="{y}" r="6" fill="{col}" {s}/>' for x, y, col in
                       ((29, 38, "#f472b6"), (40, 30, "#fde047"), (50, 27, c), (60, 30, "#f472b6"), (71, 38, "#fde047")))
        return f'<path d="M24 42 Q50 22 76 42" fill="none" stroke="#16a34a" stroke-width="4" stroke-linecap="round"/>{dots}'
    if month == 4:
        return (f'<path d="M24 42 Q50 4 76 42 Z" fill="#facc15" {s}/><ellipse cx="50" cy="42" rx="31" ry="6" fill="#fde047" {s}/>'
                f'<path d="M20 14 l-3 7 M82 18 l-3 7 M12 30 l-3 7" stroke="{c}" stroke-width="3" stroke-linecap="round"/>')
    if month == 5:
        return (f'<ellipse cx="50" cy="38" rx="42" ry="9" fill="#fde68a" {s}/><path d="M30 38 Q50 6 70 38 Z" fill="#fcd34d" {s}/>'
                f'<path d="M31 34 H69" stroke="{c}" stroke-width="5"/>')
    if month == 6:
        return (f'<rect x="29" y="50" width="19" height="13" rx="5" fill="#1f2937" {s}/><rect x="52" y="50" width="19" height="13" rx="5" fill="#1f2937" {s}/>'
                f'<path d="M48 55 H52" stroke="{_STROKE}" stroke-width="3"/><circle cx="84" cy="16" r="8" fill="{c}" {s}/>')
    if month == 7:
        return (f'<path d="M24 58 Q24 20 50 20 Q76 20 76 58" fill="none" stroke="{c}" stroke-width="6" stroke-linecap="round"/>'
                f'<rect x="17" y="52" width="12" height="20" rx="6" fill="#1f2937" {s}/><rect x="71" y="52" width="12" height="20" rx="6" fill="#1f2937" {s}/>'
                f'<path d="M86 14 q6 -4 6 6 q0 6 -6 4" fill="none" stroke="{_STROKE}" stroke-width="3" stroke-linecap="round"/>')
    if month == 8:
        return (f'<path d="M26 42 Q50 8 74 42 Z" fill="{c}" {s}/><path d="M60 42 Q92 38 88 48 L60 46 Z" fill="{c}" {s}/>'
                f'<circle cx="50" cy="10" r="3.5" fill="#fff" {s}/>')
    if month == 9:
        return (f'<path d="M50 14 L84 28 L50 42 L16 28 Z" fill="#1f2937" {s}/><path d="M32 36 V48 Q50 56 68 48 V36" fill="#374151" {s}/>'
                f'<path d="M84 28 V46" stroke="{c}" stroke-width="3" stroke-linecap="round"/><circle cx="84" cy="49" r="4" fill="{c}" {s}/>')
    if month == 10:
        return (f'<path d="M30 40 L50 2 L70 40 Z" fill="#6d28d9" {s}/><ellipse cx="50" cy="41" rx="34" ry="7" fill="#7c3aed" {s}/>'
                f'<path d="M36 33 H64" stroke="{c}" stroke-width="5"/><path d="M52 14 l2 5 5 2 -5 2 -2 5 -2 -5 -5 -2 5 -2z" fill="#fde047"/>')
    if month == 11:
        return (f'<path d="M50 14 Q74 20 64 44 Q38 38 50 14 Z" fill="{c}" {s}/><path d="M50 16 Q54 30 60 40" stroke="{_STROKE}" stroke-width="2.5" fill="none"/>'
                f'<path d="M84 18 q8 6 2 14 q-8 -4 -2 -14z" fill="#f97316" {s}/>')
    return (f'<path d="M26 42 Q34 8 66 12 Q60 28 74 42 Z" fill="{c}" {s}/><rect x="23" y="38" width="54" height="11" rx="5.5" fill="#fff" {s}/>'
            f'<circle cx="68" cy="13" r="7" fill="#fff" {s}/>')


def cartoon_avatar(month: int, size: int = 56, crown: bool = False, bob: bool = True) -> str:
    """Return the month's avatar as inline SVG. `crown` marks the current leader."""
    month = month if month in _THEME else 1
    bg, accent = _THEME[month]
    s = f'stroke="{_STROKE}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"'
    crown_svg = (f'<path d="M34 6 L38 -8 L45 1 L50 -10 L55 1 L62 -8 L66 6 Z" fill="#facc15" {s}/>' if crown else "")
    face = (f'<circle cx="50" cy="56" r="29" fill="#ffd9b8" {s}/>'
            f'<ellipse cx="40" cy="56" rx="3.8" ry="4.6" fill="{_STROKE}"/><ellipse cx="60" cy="56" rx="3.8" ry="4.6" fill="{_STROKE}"/>'
            '<circle cx="41.4" cy="54.4" r="1.3" fill="#fff"/><circle cx="61.4" cy="54.4" r="1.3" fill="#fff"/>'
            '<circle cx="32" cy="66" r="4.5" fill="#fb7185" opacity=".45"/><circle cx="68" cy="66" r="4.5" fill="#fb7185" opacity=".45"/>'
            f'<path d="M42 67 Q50 75 58 67" fill="none" {s}/>')
    cls = "pl-cartoon bob" if bob else "pl-cartoon"
    return (f'<svg class="{cls}" width="{size}" height="{size}" viewBox="0 -14 100 114" xmlns="http://www.w3.org/2000/svg" role="img" '
            f'aria-label="{_NAMES[month][0]}"><circle cx="50" cy="52" r="47" fill="{bg}" stroke="{accent}" stroke-width="3"/>'
            f'{face}{_hat(month, accent)}{crown_svg}</svg>')


def initial_avatar(name: str, size: int = 40) -> str:
    """Neutral cartoon bubble with the student's initial (for people who have no champion avatar)."""
    letter = (name or "?").strip()[:1].upper() or "?"
    return (f'<span class="pl-avatar" style="width:{size}px;height:{size}px;font-size:{round(size * .42)}px">{letter}</span>')
