"""Top bar: calendar card + live date/time (browser clock) + streak and today's productivity."""
import html
import json

import streamlit.components.v1 as components

from ui.theme import theme_tokens


def render_topbar(streak: dict, lang: str, dark: bool, rtl: bool, labels: dict) -> None:
    tk = theme_tokens(dark)
    cfg = json.dumps({"locale": "ar-EG-u-nu-latn" if lang == "ar" else "en-US", "labels": labels,
                      "streak": streak["current"], "pct": streak["today_pct"], "studied": streak["studied_today"]},
                     ensure_ascii=False)
    components.html(f"""<!doctype html><html dir="{'rtl' if rtl else 'ltr'}"><head><meta charset="utf-8"><style>
:root{{--s:{tk['surface']};--s2:{tk['surface2']};--tx:{tk['text']};--mu:{tk['muted']};--bd:{tk['border']};--ac:{tk['accent']};--on:{tk['on-accent']};--ai:{tk['ai']};--ok:{tk['ok']};--warn:{tk['warn']}}}
*{{box-sizing:border-box}}body{{margin:0;font-family:Inter,Cairo,system-ui,sans-serif;color:var(--tx);background:transparent}}
.bar{{display:flex;align-items:center;gap:14px;height:62px;padding:0 14px;border:1px solid var(--bd);border-radius:16px;background:var(--s)}}
.cal{{width:42px;height:44px;border-radius:10px;border:2px solid var(--tx);overflow:hidden;text-align:center;flex:none;background:var(--s);transition:transform .3s}}
.cal:hover{{transform:rotate(-6deg) scale(1.08)}}
.cal .m{{background:var(--ac);color:var(--on);font:700 10px/14px Inter,Cairo,sans-serif;text-transform:uppercase;letter-spacing:.05em}}
.cal .d{{font:800 20px/26px Inter,sans-serif}}
.wd{{font:700 15px/1.2 Inter,Cairo,sans-serif}}.full{{font-size:12.5px;color:var(--mu);margin-top:2px}}
.sp{{flex:1}}
.chip{{display:flex;align-items:center;gap:7px;padding:6px 12px;border-radius:999px;background:var(--s2);font:600 13px Inter,Cairo,sans-serif;white-space:nowrap}}
.flame{{width:18px;height:22px;transform-origin:50% 90%;animation:fl 1.1s ease-in-out infinite}}.off .flame{{filter:grayscale(1);opacity:.45;animation:none}}
@keyframes fl{{0%,100%{{transform:scale(1) rotate(-3deg)}}50%{{transform:scale(1.14,1.2) rotate(3deg)}}}}
.meter{{width:56px;height:8px;border-radius:8px;background:var(--bd);overflow:hidden}}.meter i{{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--ok),var(--warn));border-radius:8px;transition:width 1.2s cubic-bezier(.2,.8,.2,1)}}
.clock{{font:700 20px/1 Inter,sans-serif;font-variant-numeric:tabular-nums;letter-spacing:.02em;min-width:104px;text-align:center}}
.clock small{{font:600 11px Inter,Cairo,sans-serif;color:var(--mu);margin-inline-start:4px}}.tick{{animation:tk 1s steps(2) infinite}}@keyframes tk{{50%{{opacity:.35}}}}
@media(max-width:720px){{.full,.prod{{display:none}}.bar{{gap:8px}}.clock{{min-width:0;font-size:16px}}}}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important;transition:none!important}}}}
</style></head><body><div class="bar">
<div class="cal"><div class="m" id="m"></div><div class="d" id="d"></div></div>
<div><div class="wd" id="wd"></div><div class="full" id="full"></div></div><div class="sp"></div>
<div class="chip" id="streak"><svg class="flame" viewBox="0 0 24 30"><path d="M12 1C13 8 21 11 21 20A9 9 0 0 1 3 20C3 15 6 13 7 9 9 11 10 12 11 12 11 8 10 5 12 1Z" fill="#ff7a1a" stroke="#3b2a20" stroke-width="1.6" stroke-linejoin="round"/><path d="M12 15C13 18 16 19 16 22A4 4 0 0 1 8 22C8 19 11 18 12 15Z" fill="#ffd23f"/></svg><span id="sv"></span></div>
<div class="chip prod"><span id="pl"></span><div class="meter"><i id="pm"></i></div><b id="pv"></b></div>
<div class="clock" id="clock"></div></div>
<script>
const C={cfg};const $=i=>document.getElementById(i);const L=C.labels;
$('sv').textContent=C.streak+' '+L.days;if(!C.studied&&C.streak===0)$('streak').classList.add('off');
$('pl').textContent=L.today;$('pv').textContent=C.pct+'%';setTimeout(()=>$('pm').style.width=C.pct+'%',150);
function tick(){{const n=new Date();const f=(o)=>new Intl.DateTimeFormat(C.locale,o).format(n);
$('m').textContent=f({{month:'short'}});$('d').textContent=n.getDate();$('wd').textContent=f({{weekday:'long'}});
$('full').textContent=f({{day:'numeric',month:'long',year:'numeric'}});
const t=new Intl.DateTimeFormat(C.locale,{{hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:true}}).formatToParts(n);
let h='',ap='';t.forEach(p=>{{if(p.type==='dayPeriod')ap=p.value;else if(p.type!=='literal'||h)h+=p.value}});
$('clock').innerHTML=h.trim()+'<small>'+ap+'</small>'}}
tick();setInterval(tick,1000);
</script></body></html>""", height=72)
