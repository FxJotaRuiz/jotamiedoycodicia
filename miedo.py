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
try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None
import requests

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
        "📊 <b>Índice de Miedo y Codicia</b>\n\n"
        f"{h_emo} <b>Hoy: {hoy['value']} — {h_es}</b>\n"
        f"Ayer: {ayer['value']} — {a_es}\n"
        f"Hace 7 días: {semana['value']} — {s_es}"
    )


# URL de la imagen (velocímetro) que genera alternative.me
# Imagen (velocímetro) del índice. El parámetro evita el caché/redirección que causaba el 400.
import time as _t
def _fng_img_url():
    return f"https://alternative.me/crypto/fear-and-greed-index.png?t={int(_t.time())}"

def _send_text(caption):
    data = {"chat_id": CHAT_ID, "text": caption, "parse_mode": "HTML"}
    if THREAD:
        data["message_thread_id"] = THREAD
    requests.post(f"{API}/sendMessage", timeout=20, data=data).raise_for_status()


def send_photo(caption):
    """Intenta enviar el velocímetro con el texto como pie. Si la imagen falla, manda solo texto."""
    try:
        img = requests.get(_fng_img_url(), headers={"User-Agent": "Mozilla/5.0"},
                           timeout=30, allow_redirects=True)
        img.raise_for_status()
        ct = img.headers.get("Content-Type", "")
        if "image" not in ct or not img.content:
            raise ValueError(f"la URL no devolvió una imagen (Content-Type: {ct})")
        data = {"chat_id": CHAT_ID, "caption": caption[:1024], "parse_mode": "HTML"}
        if THREAD:
            data["message_thread_id"] = THREAD
        r = requests.post(f"{API}/sendPhoto", timeout=40, data=data,
                          files={"photo": ("fng.png", img.content, "image/png")})
        r.raise_for_status()
    except Exception as e:
        log("  aviso: no pude enviar la imagen, mando solo texto:", e)
        _send_text(caption)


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
                send_photo(construir_mensaje(d))
                _last_sent = now
                log(f"  -> Índice enviado: hoy {d[0]['value']} ({d[0]['value_classification']})")
            except Exception as e:
                log("  X error:", e)
        time.sleep(30)


if __name__ == "__main__":
    main()
