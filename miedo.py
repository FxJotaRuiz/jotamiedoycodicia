#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Be Trader Academy — Índice de Miedo y Codicia diario a Telegram
----------------------------------------------------------------
Una vez al día, publica en el grupo VIP el índice de Miedo y Codicia
(hoy, ayer y hace 7 días) usando la API gratuita de alternative.me.
Ligero: no usa navegador. Pensado como worker en Railway.

Variables de entorno:
  BOT_TOKEN   (obligatoria)  token del bot (admin en el grupo destino)
  CHAT_ID     (obligatoria)  grupo/canal destino (ej. -1002687349925)
  HORA        (opcional)  hora de envío HH:MM (def 09:00, hora española)
  THREAD      (opcional)  id del tema/subforo donde publicar
  TZ_NAME     (opcional)  zona horaria (def Europe/Madrid)
"""

import os
import time
from datetime import datetime
from io import BytesIO
from math import cos, radians, sin
try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None
import requests
from PIL import Image, ImageDraw, ImageFont

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
CHAT_ID   = os.environ.get("CHAT_ID", "").strip()
HORA      = os.environ.get("HORA", "09:00").strip()
THREAD    = os.environ.get("THREAD", "").strip()
TZ_NAME   = os.environ.get("TZ_NAME", "Europe/Madrid").strip()

API = f"https://api.telegram.org/bot{BOT_TOKEN}"
TZ  = ZoneInfo(TZ_NAME) if ZoneInfo else None
_last_sent = None

# clasificación EN -> (ES, emoji)
CLASE = {
    "Extreme Fear":  ("Miedo extremo",  "😱"),
    "Fear":          ("Miedo",          "😨"),
    "Neutral":       ("Neutral",        "😐"),
    "Greed":         ("Codicia",        "🤑"),
    "Extreme Greed": ("Codicia extrema","🤩"),
}


def log(*a):
    print(datetime.now(TZ).strftime("[%H:%M:%S]"), *a, flush=True)


def es(clasif):
    return CLASE.get(clasif, (clasif, "📊"))


def fetch_fng():
    """Devuelve lista de dicts (hoy primero) de la API de alternative.me."""
    r = requests.get("https://api.alternative.me/fng/?limit=8",
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    r.raise_for_status()
    return r.json()["data"]


def construir_mensaje(d):
    hoy, ayer, semana = d[0], d[1], d[7]
    h_es, h_emo = es(hoy["value_classification"])
    a_es, _     = es(ayer["value_classification"])
    s_es, _     = es(semana["value_classification"])
    return (
        "📊 Índice de Miedo y Codicia\n\n"
        f"{h_emo} Hoy: {hoy['value']} — {h_es}\n"
        f"Ayer: {ayer['value']} — {a_es}\n"
        f"Hace 7 días: {semana['value']} — {s_es}"
    )


def _fng_img_url():
    return f"https://alternative.me/crypto/fear-and-greed-index.png?t={int(time.time())}"


def _render_gauge(today):
    """Genera una imagen con el mismo dato que se usa en el pie de foto."""
    score = int(today["value"])
    if not 0 <= score <= 100:
        raise ValueError("Índice fuera del rango 0–100")
    classification, _ = es(today["value_classification"])
    image = Image.new("RGB", (800, 480), "#ffffff")
    draw = ImageDraw.Draw(image)
    ink = "#162333"
    title = ImageFont.load_default(size=34)
    label = ImageFont.load_default(size=24)
    number = ImageFont.load_default(size=50)
    draw.text((400, 40), "Índice de Miedo y Codicia", fill=ink, font=title, anchor="mt")

    colors = ("#d34443", "#ec8546", "#edbc4d", "#9ebd54", "#49a66a")
    gauge = (177, 115, 623, 561)
    for band, color in enumerate(colors):
        start = 180 + band * 36
        draw.arc(gauge, start, start + 36, fill=color, width=28)

    angle = radians(180 + score * 1.8)
    center_x, center_y = 400, 338
    tip = (center_x + 185 * cos(angle), center_y + 185 * sin(angle))
    draw.line(((center_x, center_y), tip), fill=ink, width=8)
    draw.ellipse((391, 329, 409, 347), fill=ink)
    draw.text((191, 367), "0", fill=ink, font=label, anchor="mt")
    draw.text((609, 367), "100", fill=ink, font=label, anchor="mt")
    draw.text((400, 365), str(score), fill=ink, font=number, anchor="mt")
    draw.text((400, 433), classification, fill=ink, font=label, anchor="mt")

    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def _photo_bytes(today):
    try:
        img = requests.get(_fng_img_url(), headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        img.raise_for_status()
        with Image.open(BytesIO(img.content)) as original:
            if original.format != "PNG":
                raise ValueError("La imagen original no es PNG")
            original.verify()
        return img.content
    except (requests.RequestException, OSError, ValueError) as error:
        log(f"  aviso: imagen original no disponible ({type(error).__name__}); genero el gráfico")
        return _render_gauge(today)


def send_photo(caption, today):
    """Publica foto y pie juntos. El programador vuelve a intentar si falla Telegram."""
    photo = _photo_bytes(today)
    data = {"chat_id": CHAT_ID, "caption": caption[:1024]}
    if THREAD:
        data["message_thread_id"] = THREAD
    response = requests.post(f"{API}/sendPhoto", timeout=40, data=data,
                             files={"photo": ("fng.png", photo, "image/png")})
    response.raise_for_status()
    if not response.json().get("ok"):
        raise RuntimeError("Telegram no confirmó el envío de la foto")


def is_due(now):
    """A la hora fijada, una vez al día, con recuperación de 6h ante reinicios."""
    global _last_sent
    hh, mm = HORA.split(":")
    target = now.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
    if _last_sent is not None and _last_sent.date() == now.date():
        return False
    return 0 <= (now - target).total_seconds() <= 6 * 3600


def main():
    faltan = [k for k, v in {"BOT_TOKEN": BOT_TOKEN, "CHAT_ID": CHAT_ID}.items() if not v]
    if faltan:
        raise SystemExit("Faltan variables: " + ", ".join(faltan))
    log(f"Arrancando. Envío diario a las {HORA} ({TZ_NAME}) -> {CHAT_ID}")
    global _last_sent
    while True:
        now = datetime.now(TZ)
        if is_due(now):
            try:
                d = fetch_fng()
                send_photo(construir_mensaje(d), d[0])
                _last_sent = now
                log(f"  -> Índice enviado: hoy {d[0]['value']} ({d[0]['value_classification']})")
            except requests.RequestException as e:
                status = f" HTTP {e.response.status_code}" if e.response is not None else ""
                log(f"  X error de red: {type(e).__name__}{status}; reintento en 30 segundos")
            except Exception as e:
                log("  X error:", e)
        time.sleep(30)


if __name__ == "__main__":
    main()
