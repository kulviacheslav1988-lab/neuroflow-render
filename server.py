# -*- coding: utf-8 -*-
"""Локальный сервис рендера карточек Neuroflow AI (127.0.0.1:8790).

Эндпоинты:
  GET  /health                         → {"ok":true,"poses":16,"templates":[...]}
  GET  /poses                          → манифест поз
  POST /render            {card}       → PNG (image/png)
  POST /render.json       {card}       → {"ok":true,"meta":{...},"png_base64":"..."}
  POST /v1/images/generations {prompt} → OpenAI-совместимый ответ {"data":[{"b64_json"}]}
                                         (prompt = JSON карточки или текст поста — для старой схемы)
"""
import io, sys, json, re, base64, time, traceback, argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from card_render import render_card, POSES, TEMPLATES, THEMES

POSES_TXT = ((HERE / "persona" / "poses.json") if (HERE / "persona" / "poses.json").exists() else (HERE.parent / "assets" / "persona" / "poses.json")).read_text(encoding="utf-8")

def strip_html(s):
    s = re.sub(r"<br\s*/?>", "\n", str(s or ""))
    s = re.sub(r"</(p|div|li|blockquote|pre)>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    import html as _h
    s = _h.unescape(s)
    s = s.replace("\u200b", "").replace("\xa0", " ")
    return s

EMOJI_RE = re.compile("[" "\U0001F000-\U0001FAFF" "\U00002600-\U000027BF" "\U0001F1E6-\U0001F1FF" "\uFE0F" "\u2600-\u26FF" "]+", flags=re.UNICODE)

def clean_line(s):
    s = EMOJI_RE.sub("", strip_html(s))
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^[\-—•▫️▪️·\*\>]+\s*", "", s)
    s = re.sub(r"^\d+[\.\)]\s*", "", s)
    return s.strip(" :;—-")

TEMPLATE_BY_TYPE = {
    "Навык": ("list", "navy", "point_up"),
    "Промпт": ("list", "graphite", "point_up"),
    "Грабли": ("question", "graphite", "palm_forward"),
    "Разбор": ("question", "navy", "thinking"),
    "Кейс": ("case", "graphite", "laptop_show"),
    "Вопрос": ("question", "navy", "thinking"),
    "Новость": ("announce", "blue", "surprised"),
    "Услуга": ("gift", "rose", "thumbs_up"),
    "Продающий": ("gift", "rose", "thumbs_up"),
    "Оффер": ("gift", "rose", "present_right"),
}

def auto_card(text, ptype="", badge=""):
    """Запасной вариант: собрать карточку из текста поста без ИИ (если модель не вернула card)."""
    raw = strip_html(text)
    lines = [l.strip() for l in raw.split("\n") if l.strip()]
    tpl, theme, pose = TEMPLATE_BY_TYPE.get(str(ptype).strip(), ("list", "navy", "point_up"))
    head = clean_line(lines[0]) if lines else "Neuroflow AI"
    # заголовок → title + accent
    parts = re.split(r"[:—–]\s+|,\s+", head, maxsplit=1)
    if len(parts) == 2 and len(parts[0]) >= 3 and len(parts[1]) >= 3 and len(head) <= 70:
        title, accent = parts[0], parts[1]
    else:
        words = head.split()
        if len(words) >= 6:
            cut = max(2, len(words) // 2)
            title, accent = " ".join(words[:cut]), " ".join(words[cut:])
        else:
            title, accent = head, ""
    if len(title) > 34: title = title[:33].rstrip() + "…"
    if len(accent) > 38: accent = accent[:37].rstrip() + "…"
    # списки / буллеты
    bl = []
    for l in lines[1:]:
        if re.match(r"^\s*(\d+[\.\)]|[-—•▫️▪️*])\s+", l):
            c = clean_line(l)
            if 2 <= len(c):
                bl.append(c[:44])
        if len(bl) >= 5: break
    if len(bl) < 2:
        bl = []
        for l in lines[1:]:
            c = clean_line(l)
            if 12 <= len(c) <= 80 and not c.startswith("@"):
                # делим длинное предложение на две строки-буллета
                if len(c) > 44:
                    mid = c.rfind(" ", 0, 44)
                    if mid > 18:
                        bl.append(c[:mid].rstrip(" ,;"))
                        bl.append(c[mid + 1:][:44].rstrip(" ,;"))
                else:
                    bl.append(c)
            if len(bl) >= 3: break
        bl = bl[:3]
    # цифра для шаблона stat
    m = re.search(r"(\d[\d\s\u00a0]*(?:[.,]\d+)?\s?%|\d[\d\s\u00a0]*(?:[.,]\d+)?\s?(?:₽|руб\.?|млн|млрд|тыс\.?|человек[а]?|россиян[а]?))", head)
    if tpl in ("announce", "question") and m and len(str(ptype)) and str(ptype) == "Новость":
        tpl = "stat"
    card = {"template": tpl, "theme": theme, "pose": pose if tpl != "stat" else None,
            "badge": badge or (str(ptype).upper() if ptype else "NEUROFLOW AI"),
            "title": title, "accent": accent, "bullets": bl[:5]}
    # CTA: последняя строка с призывом или @-упоминанием
    cta = ""
    for l in reversed(lines[-3:]):
        c = clean_line(l)
        if re.search(r"напишите|пишите|заберите|ссылка|@\w+bot|переходите", c, re.I):
            cta = re.sub(r"@\w+", "", c).strip(" —-,")[:34].strip()
            break
    card["cta"] = cta or "Напишите в сообщения"
    if tpl == "stat":
        card["stat"] = m.group(1).strip() if m else (clean_line(lines[0])[:12] if lines else "AI")
        card["statLabel"] = clean_line(lines[1])[:80] if len(lines) > 1 else head
        card["stats"] = [{"value": s.split(" — ")[0][:14], "label": (s.split(" — ")[1] if " — " in s else s)[:34]} for s in bl[:3]]
        card["pose"] = None
    if tpl in ("question", "case") and not card.get("subtitle"):
        # короткая строка-подзаголовок: первый обычный абзац после заголовка
        for l in lines[1:4]:
            if not re.match(r"^\s*(\d+[\.\)]|[-—•▫️▪️*])\s+", l):
                c = clean_line(l)
                if 15 <= len(c) <= 95:
                    card["subtitle"] = c; break
    card["footnote"] = "Neuroflow AI · Россия"
    return card

def card_from_prompt(prompt):
    """prompt из n8n: JSON карточки, либо текст поста (запасной вариант)."""
    s = str(prompt or "").strip()
    if s.startswith("{"):
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                # допускаем обёртки {"card": {...}} и поля text/type
                if "card" in obj and isinstance(obj["card"], dict):
                    c = dict(obj["card"])
                else:
                    c = dict(obj)
                if "text" in obj and not c.get("title"):
                    return auto_card(obj.get("text", ""), obj.get("type", ""), obj.get("badge", ""))
                return c
        except Exception:
            pass
    # не JSON: возможно, HTML-текст поста
    return auto_card(s, "", "")

class Handler(BaseHTTPRequestHandler):
    server_version = "NeuroflowCardRender/1.0"
    def log_message(self, fmt, *args):
        line = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), fmt % args)
        try:
            with open(HERE / "service.log", "a", encoding="utf-8") as f: f.write(line + "\n")
        except Exception: pass
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*"); self.end_headers()
        try: self.wfile.write(body)
        except Exception: pass
    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        try: return json.loads(raw.decode("utf-8"))
        except Exception: return {}
    def do_OPTIONS(self):
        self.send_response(204); self.send_header("Access-Control-Allow-Origin", "*"); self.send_header("Access-Control-Allow-Headers", "*"); self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS"); self.end_headers()
    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/health":
            return self._send(200, {"ok": True, "poses": len(POSES), "templates": TEMPLATES, "themes": THEMES, "service": "neuroflow-card-render"})
        if p == "/poses":
            return self._send(200, {"poses": POSES})
        return self._send(404, {"ok": False, "error": "not found"})
    def do_POST(self):
        p = self.path.split("?")[0]
        body = self._body()
        try:
            if p in ("/render", "/render.png", "/render.json"):
                card = body.get("card") if isinstance(body.get("card"), dict) else body
                out = HERE / ".tmp" / ("srv-%d.png" % int(time.time()*1000))
                path, meta = render_card(card, out)
                data = Path(path).read_bytes()
                try: Path(path).unlink()
                except Exception: pass
                if p == "/render.json":
                    return self._send(200, {"ok": True, "meta": meta, "width": 1280, "height": 720, "png_base64": base64.b64encode(data).decode("ascii")})
                return self._send(200, data, "image/png")
            if p == "/v1/images/generations":
                prompt = body.get("prompt") or body.get("card") or ""
                text = body.get("text") or ""
                ptype = body.get("type") or ""
                s = str(prompt).strip()
                badge = (str(ptype).upper() + " · NEUROFLOW AI") if ptype else "NEUROFLOW AI"
                card = None
                if s.startswith("{"):
                    try:
                        obj = json.loads(s)
                        if isinstance(obj, dict):
                            card = obj.get("card") if isinstance(obj.get("card"), dict) else obj
                    except Exception:
                        card = None
                if not card or not card.get("title"):
                    card = auto_card(text, ptype, badge) if text else (card or auto_card(s, "", ""))
                out = HERE / ".tmp" / ("api-%d.png" % int(time.time()*1000))
                path, meta = render_card(card, out)
                data = Path(path).read_bytes()
                try: Path(path).unlink()
                except Exception: pass
                return self._send(200, {"created": int(time.time()), "data": [{"b64_json": base64.b64encode(data).decode("ascii")}], "meta": meta})
            return self._send(404, {"ok": False, "error": "not found", "path": p})
        except Exception as e:
            traceback.print_exc()
            return self._send(500, {"ok": False, "error": str(e)[:500]})

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8790); ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print("card render service on http://%s:%d" % (a.host, a.port), flush=True)
    srv.serve_forever()
