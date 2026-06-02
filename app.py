import os, html, time, smtplib, logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import Flask, request, abort

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)
app = Flask(__name__)

# ── Variables de entorno ────────────────────────────────
TELEGRAM_TOKEN  = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_SECRET = os.environ["TELEGRAM_SECRET"]
GMAIL_USER      = os.environ["GMAIL_USER"]
GMAIL_APP_PASS  = os.environ["GMAIL_APP_PASSWORD"]

EMAIL_DESTINO   = "manuel.cuenca.rueda@gmail.com"
ZONA_HORARIA    = ZoneInfo("Europe/Madrid")
_ultimo_email   = {}
THROTTLE_SEG    = 30

def puede_enviar(uid):
    ahora = time.time()
    if uid in _ultimo_email and ahora - _ultimo_email[uid] < THROTTLE_SEG:
        return False
    _ultimo_email[uid] = ahora
    return True

def build_html(user, msg, tipo):
    nombre   = html.escape(user.get("first_name",""))
    apellido = html.escape(user.get("last_name","") or "")
    username = html.escape(user.get("username","") or "")
    uid      = user.get("id","")
    ahora    = datetime.now(ZONA_HORARIA).strftime("%d/%m/%Y a las %H:%M:%S")
    enlace   = f"https://t.me/{username}" if username else f"tg://user?id={uid}"
    link_tag = f'<a href="{enlace}">{"@"+username if username else "Abrir chat"}</a>'
    msg_safe = html.escape(msg)
    return f"""<!DOCTYPE html><html><body style="font-family:Arial;background:#f4f4f4;padding:20px">
<div style="max-width:600px;margin:auto;background:#fff;border-radius:8px;overflow:hidden">
  <div style="background:#2563eb;padding:20px"><h2 style="color:#fff;margin:0">📨 Nuevo mensaje de Telegram</h2></div>
  <div style="padding:24px">
    <table style="width:100%">
      <tr><td style="color:#6b7280;width:130px">👤 Usuario</td><td><b>{nombre} {apellido}</b> {link_tag}</td></tr>
      <tr><td style="color:#6b7280">🪪 ID</td><td style="font-family:monospace">{uid}</td></tr>
      <tr><td style="color:#6b7280">🗓️ Fecha</td><td>{ahora} (Madrid)</td></tr>
      <tr><td style="color:#6b7280">📎 Tipo</td><td>{html.escape(tipo)}</td></tr>
    </table>
    <div style="background:#f0f4ff;border-left:4px solid #2563eb;padding:16px;margin:16px 0;border-radius:4px;white-space:pre-wrap">{msg_safe}</div>
    <a href="{enlace}" style="background:#2563eb;color:#fff;padding:10px 20px;border-radius:6px;text-decoration:none;font-weight:bold">Responder en Telegram →</a>
  </div>
  <div style="background:#f9fafb;padding:12px;text-align:center;font-size:12px;color:#9ca3af">Email automático de tu Telegram Bot</div>
</div></body></html>"""

def send_email(asunto, html_body, texto):
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = asunto
        msg["From"]    = GMAIL_USER
        msg["To"]      = EMAIL_DESTINO
        msg.attach(MIMEText(texto, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))
        with smtplib.SMTP("smtp.gmail.com", 587) as s:
            s.ehlo(); s.starttls()
            s.login(GMAIL_USER, GMAIL_APP_PASS)
            s.sendmail(GMAIL_USER, EMAIL_DESTINO, msg.as_string())
        logger.info(f"Email enviado: {asunto}")
        return True
    except Exception as e:
        logger.error(f"Error email: {e}")
        return False

@app.route("/webhook", methods=["POST"])
def webhook():
    if request.headers.get("X-Telegram-Bot-Api-Secret-Token","") != TELEGRAM_SECRET:
        abort(403)
    data = request.get_json(silent=True)
    if not data: abort(400)
    m = data.get("message") or data.get("edited_message")
    if not m: return "ok", 200
    user = m.get("from", {})
    uid  = user.get("id", 0)
    if "text" in m:       tipo, msg = "Texto", m["text"]
    elif "photo" in m:    tipo, msg = "📷 Foto", m.get("caption","[Foto]")
    elif "document" in m: tipo, msg = "📄 Documento", m.get("caption","[Doc]")
    elif "sticker" in m:  tipo, msg = "🎭 Sticker", m.get("sticker",{}).get("emoji","[Sticker]")
    elif "voice" in m:    tipo, msg = "🎤 Voz", "[Nota de voz]"
    else:                 tipo, msg = "Otro", "[Tipo no soportado]"
    if not puede_enviar(uid):
        return "ok", 200
    uname = user.get("username","")
    nombre = user.get("first_name","Usuario")
    asunto = f"[Telegram Bot] {tipo} de {'@'+uname if uname else nombre}"
    html_body = build_html(user, msg, tipo)
    texto = f"Nuevo mensaje\nUsuario: {nombre}\nID: {uid}\nTipo: {tipo}\n\n{msg}"
    send_email(asunto, html_body, texto)
    return "ok", 200

@app.route("/", methods=["GET"])
def health():
    return "Bot activo ✅", 200

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)