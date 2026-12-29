# -*- coding: utf-8 -*-
"""Neuroflow AI — рендер карточек для постов из JSON (HTML → PNG, headless Chrome).

Использование:
    python card_render.py --demo            # отрисовать демо-карточки в out/
    python card_render.py --card c.json --out out.png
Импорт:
    from card_render import render_card
    render_card(card_dict, "out.png")
"""
import os, sys, io, json, shutil, subprocess, tempfile, time, html, uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = (HERE.parents[2] if len(HERE.parents) > 2 else HERE)                        # ...\claude-memory-2026-12-11
PERSONA_DIR = (HERE / "persona") if (HERE / "persona").exists() else ROOT / "projects" / "Neuroflow AI" / "assets" / "persona"
POSES_DIR = PERSONA_DIR / "poses"
FONT_DIR = HERE / "fonts"
FONT_MONT = FONT_DIR / "Montserrat.ttf"
FONT_MANROPE = FONT_DIR / "Manrope.ttf"
import shutil
def shutil_which(n):
    return shutil.which(n)
CHROME = os.environ.get("CHROME_PATH") or (r"C:\Program Files\Google\Chrome\Application\chrome.exe" if os.path.exists(r"C:\Program Files\Google\Chrome\Application\chrome.exe") else shutil_which("chromium") or shutil_which("chromium-browser") or shutil_which("google-chrome"))
TMP_DIR = HERE / ".tmp"; TMP_DIR.mkdir(exist_ok=True)
W, H = 1280, 720

POSES = json.loads((PERSONA_DIR / "poses.json").read_text(encoding="utf-8"))["poses"]
POSE_BY_ID = {p["id"]: p for p in POSES}
DEFAULT_POSE = {
    "stat": None, "question": "thinking", "list": "point_up",
    "announce": "present_right", "case": "laptop_show", "gift": "thumbs_up",
}
DEFAULT_THEME = {
    "stat": "graphite", "question": "navy", "list": "navy",
    "announce": "blue", "case": "graphite", "gift": "rose",
}
TEMPLATES = ["stat", "question", "list", "announce", "case", "gift", "beforeafter"]
THEMES = ["navy", "graphite", "rose", "blue", "light"]

def esc(s):
    return html.escape(str(s or ""), quote=True)

def up(s):
    return esc(str(s or "").upper())

def file_uri(p):
    return Path(p).resolve().as_uri()

def figs_side(pose_id, side):
    if side in ("left", "right"):
        return side
    pts = POSE_BY_ID.get(pose_id, {}).get("points", "none")
    if pts == "right":
        return "left"
    return "right"

CSS = r"""
@font-face{font-family:'Mont';src:url("__MONT__");font-weight:100 900;font-display:block}
@font-face{font-family:'Manrope';src:url("__MANROPE__");font-weight:200 800;font-display:block}
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1280px;height:720px;overflow:hidden;background:#060A16}
body{font-family:'Manrope',sans-serif;-webkit-font-smoothing:antialiased;text-rendering:geometricPrecision}
.stage{position:relative;width:1280px;height:720px;overflow:hidden;color:var(--fg);background:var(--bg)}
.stage .grid{position:absolute;inset:0;background-image:linear-gradient(var(--grid) 1px,transparent 1px),linear-gradient(90deg,var(--grid) 1px,transparent 1px);background-size:64px 64px;-webkit-mask-image:radial-gradient(ellipse 72% 74% at 58% 42%,#000 10%,transparent 82%);mask-image:radial-gradient(ellipse 72% 74% at 58% 42%,#000 10%,transparent 82%)}
.glow{position:absolute;border-radius:50%;filter:blur(26px);pointer-events:none}
.g1{width:720px;height:720px;right:-230px;top:-300px;background:radial-gradient(circle,var(--glow1),transparent 66%)}
.g2{width:620px;height:620px;left:-250px;bottom:-300px;background:radial-gradient(circle,var(--glow2),transparent 68%)}
.snow{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.brandline{font-family:'Mont';font-weight:700;font-size:17px;letter-spacing:.22em;text-transform:uppercase;color:var(--kicker);display:flex;align-items:center;gap:10px;white-space:nowrap}
.brandline i{width:8px;height:8px;border-radius:50%;background:#FF5C93;box-shadow:0 0 12px rgba(255,92,147,.9);display:block;flex:none}
.badge{font-family:'Mont';font-weight:700;font-size:15px;letter-spacing:.14em;text-transform:uppercase;color:var(--badge-fg);background:var(--badge-bg);border:1px solid var(--border);border-radius:999px;padding:8px 16px;white-space:nowrap}
.content{position:absolute;inset:0;padding:40px 54px 36px;display:flex;flex-direction:column;z-index:6}
.fig-right .content{padding-right:452px}
.fig-left .content{padding-left:452px}
.toprow{display:flex;align-items:center;justify-content:space-between;gap:14px;min-height:36px}
.main{flex:1;display:flex;flex-direction:column;justify-content:center;min-height:0;padding:10px 0 6px}
.bottomrow{display:flex;align-items:center;justify-content:space-between;gap:16px;min-height:58px}
.pill{display:inline-flex;align-items:center;gap:10px;border-radius:999px;background:var(--pill);color:var(--pill-fg);font-family:'Mont';font-weight:700;font-size:23px;letter-spacing:-.01em;padding:15px 26px;box-shadow:0 16px 40px -16px rgba(0,0,0,.55);white-space:nowrap}
.pill .arr{font-family:'Manrope';font-weight:800}
.footnote{font-family:'Manrope';font-weight:600;font-size:15px;color:var(--foot);text-align:right;line-height:1.3}
h1{font-family:'Mont';font-weight:800;letter-spacing:-.03em;line-height:1.0;text-transform:uppercase}
h1 .accent{color:var(--accent)}
.sub{font-family:'Manrope';font-weight:600;line-height:1.36;color:var(--sub);margin-top:20px}
.kicker{font-family:'Mont';font-weight:700;font-size:19px;letter-spacing:.18em;text-transform:uppercase;color:var(--accent)}
/* figure */
.figure{position:absolute;bottom:0;height:696px;width:540px;z-index:3;pointer-events:none}
.figure.right{right:-34px}
.figure.left{left:-34px}
.figure .halo{position:absolute;left:50%;top:44%;width:640px;height:640px;transform:translate(-50%,-50%);background:radial-gradient(circle,var(--halo),transparent 68%);filter:blur(14px)}
.figure img{position:absolute;bottom:0;left:50%;transform:translateX(-50%);height:100%;width:auto;filter:drop-shadow(0 28px 44px rgba(0,0,0,.5))}
.fig-left .figure img{transform:translateX(-50%)}
.fig-right .footnote{display:none}
.fig-left .footnote{max-width:150px}
.shade{position:absolute;inset:0;z-index:4;pointer-events:none;display:none}
.fig-right .shade{display:block;background:linear-gradient(270deg,rgba(0,0,0,0) 52%,var(--shade) 82%,var(--shade) 100%)}
/* themes */
.theme-navy{--bg:radial-gradient(900px 620px at 88% -12%,rgba(47,107,255,.5),transparent 62%),radial-gradient(740px 560px at -8% 112%,rgba(194,37,92,.4),transparent 64%),linear-gradient(155deg,#0C1B40 0%,#08112A 50%,#060B18 100%);--fg:#F6F4EF;--sub:#C4D3EF;--kicker:#8FB0EA;--accent:#FF6B9D;--pill:linear-gradient(90deg,#2F6BFF,#FF5C93);--pill-fg:#fff;--border:rgba(160,190,255,.28);--badge-bg:rgba(255,255,255,.06);--badge-fg:#DCE6FB;--glow1:rgba(47,107,255,.36);--glow2:rgba(194,37,92,.36);--grid:rgba(255,255,255,.05);--halo:rgba(47,107,255,.5);--foot:#8FA9DA;--shade:rgba(8,17,42,.72);--numfill:rgba(255,255,255,.06);--card:rgba(255,255,255,.055);--cardline:rgba(160,190,255,.22)}
.theme-graphite{--bg:radial-gradient(900px 640px at 86% -10%,rgba(47,107,255,.34),transparent 62%),radial-gradient(680px 520px at -6% 110%,rgba(127,176,255,.16),transparent 64%),linear-gradient(155deg,#0B1122 0%,#070B14 55%,#04060B 100%);--fg:#F4F6FB;--sub:#AEBAD2;--kicker:#8FB7FF;--accent:#8FB7FF;--pill:linear-gradient(90deg,#2F6BFF,#FF5C93);--pill-fg:#fff;--border:rgba(160,190,255,.22);--badge-bg:rgba(255,255,255,.05);--badge-fg:#D3DEF5;--glow1:rgba(47,107,255,.32);--glow2:rgba(47,107,255,.18);--grid:rgba(255,255,255,.045);--halo:rgba(47,107,255,.42);--foot:#7F93BC;--shade:rgba(7,11,20,.76);--numfill:rgba(255,255,255,.05);--card:rgba(255,255,255,.05);--cardline:rgba(160,190,255,.18)}
.theme-rose{--bg:radial-gradient(860px 620px at 86% -12%,rgba(255,92,147,.42),transparent 62%),radial-gradient(660px 520px at -6% 112%,rgba(255,227,176,.16),transparent 64%),linear-gradient(155deg,#3B0F25 0%,#1B0814 55%,#0B0509 100%);--fg:#FFF6F0;--sub:#F2C9D8;--kicker:#FFD9A8;--accent:#FFD27A;--pill:linear-gradient(90deg,#FF5C93,#FFB86B);--pill-fg:#1B0814;--border:rgba(255,210,160,.3);--badge-bg:rgba(255,255,255,.07);--badge-fg:#FFE7D6;--glow1:rgba(255,92,147,.4);--glow2:rgba(255,184,107,.25);--grid:rgba(255,255,255,.05);--halo:rgba(255,120,160,.45);--foot:#E3A9BE;--shade:rgba(27,8,20,.74);--numfill:rgba(255,255,255,.06);--card:rgba(255,255,255,.07);--cardline:rgba(255,210,160,.24)}
.theme-blue{--bg:radial-gradient(900px 640px at 88% -12%,rgba(84,150,255,.5),transparent 62%),radial-gradient(680px 520px at -6% 112%,rgba(47,107,255,.28),transparent 64%),linear-gradient(155deg,#0E2C6B 0%,#091B43 52%,#050D22 100%);--fg:#F4F7FF;--sub:#C2D3F5;--kicker:#9CC2FF;--accent:#FFE08A;--pill:linear-gradient(90deg,#2F6BFF,#7FB0FF);--pill-fg:#fff;--border:rgba(180,205,255,.28);--badge-bg:rgba(255,255,255,.07);--badge-fg:#DCE7FF;--glow1:rgba(84,150,255,.36);--glow2:rgba(47,107,255,.3);--grid:rgba(255,255,255,.05);--halo:rgba(84,150,255,.5);--foot:#9DB4E6;--shade:rgba(9,27,67,.72);--numfill:rgba(255,255,255,.06);--card:rgba(255,255,255,.07);--cardline:rgba(180,205,255,.24)}
.theme-light{--bg:radial-gradient(900px 600px at 88% -10%,rgba(47,107,255,.14),transparent 62%),linear-gradient(155deg,#F7F4ED 0%,#ECE7DB 100%);--fg:#0B1630;--sub:#3D4C68;--kicker:#1D4ED8;--accent:#C2255C;--pill:linear-gradient(90deg,#1D4ED8,#2F6BFF);--pill-fg:#fff;--border:rgba(11,22,48,.16);--badge-bg:rgba(11,22,48,.05);--badge-fg:#263657;--glow1:rgba(47,107,255,.14);--glow2:rgba(194,37,92,.08);--grid:rgba(11,22,48,.05);--halo:rgba(47,107,255,.16);--foot:#6A7890;--shade:rgba(236,231,219,.0);--numfill:rgba(11,22,48,.06);--card:rgba(255,255,255,.62);--cardline:rgba(11,22,48,.12)}
.theme-light .figure img{filter:drop-shadow(0 22px 34px rgba(11,22,48,.22))}
.theme-light .pill{box-shadow:0 16px 34px -16px rgba(29,78,216,.55)}

/* ---- stat ---- */
.stat-big{font-family:'Mont';font-weight:900;font-size:212px;line-height:.88;letter-spacing:-.055em;color:var(--accent);white-space:nowrap}
.has-fig .stat-big{font-size:158px}
.stat-label{font-family:'Mont';font-weight:800;font-size:52px;line-height:1.06;letter-spacing:-.025em;margin-top:16px;max-width:1000px}
.has-fig .stat-label{font-size:38px;max-width:660px}
.stat-top{font-family:'Mont';font-weight:700;font-size:19px;letter-spacing:.16em;text-transform:uppercase;color:var(--kicker);margin-bottom:8px}
.stat-cards{display:flex;gap:14px;margin-top:24px}
.has-fig .stat-cards{flex-direction:column;gap:10px;margin-top:16px}
.scard{flex:1;background:var(--card);border:1px solid var(--cardline);border-radius:16px;padding:14px 18px;min-width:0}
.scard b{display:block;font-family:'Mont';font-weight:800;font-size:36px;letter-spacing:-.02em;color:var(--accent);line-height:1.05;white-space:nowrap}
.has-fig .scard b{font-size:26px}
.scard span{display:block;font-weight:600;font-size:18px;color:var(--sub);margin-top:4px;line-height:1.28}
.has-fig .scard span{font-size:15px;margin-top:2px}
.has-fig .scard{padding:10px 16px}
/* ---- headings ---- */
.h-xl{font-size:74px}
.h-lg{font-size:70px}
.h-xl .accent,.h-lg .accent{display:inline}
.qmark{position:absolute;right:40px;top:10px;font-family:Georgia,'Times New Roman',serif;font-size:420px;line-height:1;color:var(--numfill);z-index:1;pointer-events:none}
.mt8{margin-top:8px}.mt14{margin-top:14px}.mt18{margin-top:18px}.mt22{margin-top:22px}
.sub.big{font-size:31px;font-weight:700;color:var(--fg);margin-top:18px;line-height:1.3;max-width:660px}
.sub.mid{font-size:27px;max-width:640px}
/* bullets */
.bullets{list-style:none;display:grid;gap:11px;margin-top:18px}
.bullets li{display:flex;align-items:flex-start;gap:12px;font-family:'Manrope';font-weight:600;font-size:25px;line-height:1.28;color:var(--fg)}
.bullets li i{width:12px;height:12px;border-radius:50%;background:var(--accent);margin-top:8px;flex:none;box-shadow:0 0 12px var(--accent)}
/* numbered list */
.numlist{list-style:none;display:grid;gap:9px;margin-top:16px}
.numlist li{display:flex;align-items:center;gap:14px;font-family:'Manrope';font-weight:700;font-size:26px;line-height:1.22;color:var(--fg)}
.numlist li i{width:38px;height:38px;border-radius:50%;background:var(--accent);color:#0B1122;display:grid;place-items:center;font-style:normal;font-family:'Mont';font-weight:900;font-size:19px;flex:none}
.theme-rose .numlist li i{color:#2A0C1A}
/* checks */
.checks{list-style:none;display:grid;gap:11px;margin-top:16px}
.checks li{display:flex;align-items:flex-start;gap:13px;font-family:'Manrope';font-weight:600;font-size:26px;line-height:1.28;color:var(--fg)}
.checks li i{width:32px;height:32px;border-radius:50%;background:var(--accent);color:#0B1122;display:grid;place-items:center;font-style:normal;font-family:'Mont';font-weight:900;font-size:17px;flex:none;margin-top:1px}
.theme-rose .checks li i{color:#2A0C1A}
/* chips */
.chips{display:flex;flex-wrap:wrap;gap:10px;margin-top:18px}
.chip{display:inline-flex;align-items:center;gap:8px;border:1.5px solid var(--border);background:var(--badge-bg);border-radius:999px;padding:10px 18px;font-family:'Manrope';font-weight:700;font-size:22px;color:var(--fg)}
.chip b{width:8px;height:8px;border-radius:50%;background:var(--accent);display:block}
/* beforeafter */
.ba{display:flex;gap:22px;height:100%;align-items:stretch}
.ba-left{flex:1;display:flex;flex-direction:column;justify-content:center;padding-right:4px}
.ba-right{width:470px;display:flex;flex-direction:column;gap:9px;justify-content:center}
.ba-frame{position:relative;border-radius:14px;overflow:hidden;border:1px solid var(--cardline);background:#0B1224;box-shadow:0 18px 36px -22px #000}
.ba-frame img{width:100%;height:100%;object-fit:cover;object-position:50% 0%;display:block}
.ba-frame.b1{height:212px}.ba-frame.b2{height:272px}
.ba-tag{position:absolute;left:10px;top:10px;border-radius:999px;padding:5px 12px;font-family:'Mont';font-weight:800;font-size:14px;letter-spacing:.12em;text-transform:uppercase;color:#0B1122;background:#A9BBDD;z-index:2}
.ba-tag.after{background:var(--accent);color:#0B1122}
.ba-arrow{text-align:center;font-family:'Mont';font-weight:800;font-size:18px;color:var(--accent);line-height:1}
.ba-h{font-family:'Mont';font-weight:800;font-size:58px;line-height:1.02;letter-spacing:-.03em;text-transform:uppercase}
.ba-h .accent{color:var(--accent)}
.ba-list{list-style:none;display:grid;gap:10px;margin-top:20px}
.ba-list li{display:flex;gap:11px;align-items:flex-start;font-family:'Manrope';font-weight:600;font-size:23px;line-height:1.28;color:var(--fg)}
.ba-list li i{width:28px;height:28px;border-radius:50%;background:var(--accent);color:#0B1122;display:grid;place-items:center;font-style:normal;font-family:'Mont';font-weight:900;font-size:15px;flex:none;margin-top:1px}
/* gift svg */
.gift{position:absolute;z-index:2;right:60px;bottom:58px;width:120px;height:120px;opacity:.95}
@media (prefers-reduced-motion: reduce){*{transition:none!important}}
"""

def snow_svg(w, h, seed=7, n=40, stars=8):
    import random
    rnd = random.Random(seed)
    out = [f'<svg class="snow" viewBox="0 0 {w} {h}">']
    for _ in range(n):
        x = round(rnd.uniform(0, w), 1); y = round(rnd.uniform(0, h), 1)
        r = round(rnd.choice([1, 1.2, 1.6, 2, 2.6, 3.2]), 1); op = round(rnd.uniform(.08, .4), 2)
        out.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#DCE8FF" opacity="{op}"/>')
    for _ in range(stars):
        x = rnd.uniform(20, w - 20); y = rnd.uniform(20, h - 20); s = rnd.uniform(7, 13)
        col = rnd.choice(['#FFD9E6', '#FFE3B0', '#BFD6FF'])
        pts = [(x, y - s), (x + s * .22, y - s * .22), (x + s, y), (x + s * .22, y + s * .22), (x, y + s), (x - s * .22, y + s * .22), (x - s, y), (x - s * .22, y - s * .22)]
        out.append('<polygon points="' + " ".join(f"{px:.1f},{py:.1f}" for px, py in pts) + f'" fill="{col}" opacity="{round(rnd.uniform(.45, .85), 2)}"/>')
    out.append('</svg>')
    return "".join(out)

GIFT_SVG = '''<svg class="gift" viewBox="0 0 120 120" fill="none"><rect x="18" y="50" width="84" height="62" rx="9" fill="#FFD27A"/><rect x="10" y="36" width="100" height="22" rx="7" fill="#FFE3B0"/><rect x="53" y="36" width="14" height="76" fill="#FF5C93"/><path d="M60 36c-10-20-36-22-36-6 0 12 22 12 36 6Zm0 0c10-20 36-22 36-6 0 12-22 12-36 6Z" fill="#FF5C93"/></svg>'''

def build_html(card):
    c = dict(card or {})
    tpl = c.get("template") or "list"
    if tpl not in TEMPLATES: tpl = "list"
    theme = c.get("theme") or DEFAULT_THEME.get(tpl, "navy")
    if theme not in THEMES: theme = "navy"
    pose_id = c.get("pose", "__default__")
    if pose_id == "__default__": pose_id = DEFAULT_POSE.get(tpl)
    if pose_id in ("", "none", None): pose_id = None
    if pose_id and pose_id not in POSE_BY_ID:
        pose_id = None
    side = figs_side(pose_id, c.get("side")) if pose_id else None
    fig_cls = f"fig-{side}" if pose_id else "no-fig"
    brandline = esc(c.get("brandline") or "Neuroflow AI · Россия")
    badge = esc(c.get("badge") or "")
    title = c.get("title") or ""
    accent = c.get("accent") or ""
    subtitle = c.get("subtitle") or ""
    bullets = [str(b) for b in (c.get("bullets") or []) if str(b).strip()]
    cta = c.get("cta") or ""
    footnote = esc(c.get("footnote") or "Neuroflow AI · Россия")
    snow = snow_svg(W, H, seed=sum(ord(ch) for ch in (tpl + theme)), n=34, stars=7) if theme in ("navy", "rose", "blue", "graphite") else ""
    figure = ""; fig_attr = ""
    if pose_id:
        pfile = POSES_DIR / f"{pose_id}.png"
        if pfile.exists():
            if c.get("fig_right") is not None:
                fig_attr = f' style="right:{int(c.get("fig_right"))}px"'
            figure = f'<div class="figure {side}"{fig_attr}><div class="halo"></div><img src="{file_uri(pfile)}" alt=""></div><div class="shade"></div>'
    gift = GIFT_SVG if tpl == "gift" else ""
    qmark = '<div class="qmark">“</div>' if tpl == "question" else ""

    # ---------- template-specific main ----------
    if tpl == "stat":
        stat = esc(c.get("stat") or "")
        stat_label = esc(c.get("statLabel") or "")
        stat_top = esc(c.get("statTop") or "")
        stats = c.get("stats") or []
        cards_html = ""
        if stats:
            cards_html = '<div class="stat-cards">' + "".join(
                f'<div class="scard"><b>{esc(s.get("value",""))}</b><span>{esc(s.get("label",""))}</span></div>' for s in stats[:3]) + '</div>'
        main = f'''{f'<div class="stat-top">{stat_top}</div>' if stat_top else ''}
        <div class="stat-big">{stat}</div>
        <div class="stat-label">{stat_label}</div>
        {cards_html}'''
    elif tpl == "question":
        bl = "".join(f"<li><i></i><span>{esc(b)}</span></li>" for b in bullets[:4])
        main = f'''{f'<h1 class="h-xl">{up(title)}<br><span class="accent">{up(accent)}</span></h1>' if accent else f'<h1 class="h-xl">{up(title)}</h1>'}
        {f'<div class="sub big">{esc(subtitle)}</div>' if subtitle else ''}
        {f'<ul class="bullets mt14">{bl}</ul>' if bl else ''}'''
    elif tpl == "list":
        nl = "".join(f'<li><i>{i+1}</i><span>{esc(b)}</span></li>' for i, b in enumerate(bullets[:5]))
        main = f'''{f'<h1 class="h-lg">{up(title)}<br><span class="accent">{up(accent)}</span></h1>' if accent else f'<h1 class="h-lg">{up(title)}</h1>'}
        {f'<ol class="numlist">{nl}</ol>' if nl else ''}'''
    elif tpl == "announce":
        ch = "".join(f'<span class="chip"><b></b>{esc(b)}</span>' for b in bullets[:4])
        main = f'''{f'<h1 class="h-xl">{up(title)}<br><span class="accent">{up(accent)}</span></h1>' if accent else f'<h1 class="h-xl">{up(title)}</h1>'}
        {f'<div class="sub mid">{esc(subtitle)}</div>' if subtitle else ''}
        {f'<div class="chips">{ch}</div>' if ch else ''}'''
    elif tpl == "case":
        ck = "".join(f'<li><i>✓</i><span>{esc(b)}</span></li>' for b in bullets[:4])
        main = f'''{f'<h1 class="h-lg">{up(title)}<br><span class="accent">{up(accent)}</span></h1>' if accent else f'<h1 class="h-lg">{up(title)}</h1>'}
        {f'<div class="sub mid">{esc(subtitle)}</div>' if subtitle else ''}
        {f'<ul class="checks">{ck}</ul>' if ck else ''}'''
    elif tpl == "beforeafter":
        b_uri = file_uri(c.get("before")) if c.get("before") else ""
        a_uri = file_uri(c.get("after")) if c.get("after") else ""
        bl = "".join(f"<li><i>✓</i><span>{esc(b)}</span></li>" for b in bullets[:4])
        main = f'''<div class="ba">
          <div class="ba-left"><h1 class="ba-h">{up(title)}<br><span class="accent">{up(accent)}</span></h1>{f'<ul class="ba-list">{bl}</ul>' if bl else ''}</div>
          <div class="ba-right">
            <div class="ba-frame b1"><span class="ba-tag">Было</span><img src="{b_uri}" alt=""></div>
            <div class="ba-arrow">↓</div>
            <div class="ba-frame b2"><span class="ba-tag after">Стало</span><img src="{a_uri}" alt=""></div>
          </div>
        </div>'''
    else:  # gift
        ch = "".join(f'<span class="chip"><b></b>{esc(b)}</span>' for b in bullets[:4])
        main = f'''{f'<h1 class="h-xl">{up(title)}<br><span class="accent">{up(accent)}</span></h1>' if accent else f'<h1 class="h-xl">{up(title)}</h1>'}
        {f'<div class="sub mid">{esc(subtitle)}</div>' if subtitle else ''}
        {f'<div class="chips">{ch}</div>' if ch else ''}'''

    foot = f'<div class="footnote">{footnote}</div>' if footnote else ""
    pill = f'<span class="pill">{esc(cta)} <span class="arr">→</span></span>' if cta else ""
    badge_html = f'<span class="badge">{badge}</span>' if badge else '<span></span>'
    html_doc = f'''<!doctype html><html lang="ru"><head><meta charset="utf-8"><style>{CSS.replace("__MONT__", file_uri(FONT_MONT)).replace("__MANROPE__", file_uri(FONT_MANROPE))}</style></head>
<body><div class="stage theme-{theme} {fig_cls}" data-template="{tpl}">
  <div class="grid"></div><div class="glow g1"></div><div class="glow g2"></div>{snow}{qmark}{gift}{figure}
  <div class="content">
    <div class="toprow"><div class="brandline"><i></i>{brandline}</div>{badge_html}</div>
    <div class="main">{main}</div>
    <div class="bottomrow">{pill}{foot}</div>
  </div>
</div></body></html>'''
    return html_doc, {"template": tpl, "theme": theme, "pose": pose_id, "side": side}

_RENDER_LOCK = None
def _lock():
    global _RENDER_LOCK
    if _RENDER_LOCK is None:
        import threading
        _RENDER_LOCK = threading.Lock()
    return _RENDER_LOCK

def render_card(card, out_png=None, html_out=None):
    """Render the card and return PNG path. PNG 1280×720."""
    html_doc, meta = build_html(card)
    uid = uuid.uuid4().hex[:10]
    hp = TMP_DIR / f"card-{uid}.html"; hp.write_text(html_doc, encoding="utf-8")
    op = Path(out_png) if out_png else TMP_DIR / f"card-{uid}.png"
    op = op.resolve(); op.parent.mkdir(parents=True, exist_ok=True)
    if op.exists(): op.unlink()
    cmd = [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
           "--force-device-scale-factor=1", f"--window-size={W},{H}", "--allow-file-access-from-files",
           "--default-background-color=000000ff", "--disable-extensions", "--mute-audio",
           f"--user-data-dir={TMP_DIR / 'chrome-profile'}",
           f"--screenshot={op}", hp.as_uri()]
    with _lock():
        for _ in range(2):
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
            if op.exists(): break
        else:
            raise RuntimeError("Chrome render failed: " + (r.stderr or r.stdout)[-500:])
    if html_out:
        Path(html_out).write_text(html_doc, encoding="utf-8")
    try: hp.unlink()
    except Exception: pass
    return str(op), meta

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--card"); ap.add_argument("--out"); ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    if a.demo:
        demo = json.loads((HERE / "demo_cards.json").read_text(encoding="utf-8"))
        outdir = HERE / "out"; outdir.mkdir(exist_ok=True)
        t0 = time.time()
        for i, c in enumerate(demo, 1):
            op, meta = render_card(c, outdir / f"demo-{i:02d}-{c.get('template')}.png")
            print("rendered", op, meta)
        print("time", round(time.time() - t0, 1), "s")
    elif a.card:
        c = json.loads(Path(a.card).read_text(encoding="utf-8"))
        op, meta = render_card(c, a.out or (HERE / "out" / "card.png"))
        print("rendered", op, meta)
