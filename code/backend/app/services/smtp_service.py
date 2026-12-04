from email.message import EmailMessage
from html import escape
import logging
import socket
import aiosmtplib

from app.config import settings

logger = logging.getLogger("ilfa.smtp")


async def send_email_async(to_email: str, subject: str, body_text: str, body_html: str) -> None:
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body_text)
    msg.add_alternative(body_html, subtype="html")

    port = settings.smtp_port
    use_tls = settings.smtp_use_tls
    kwargs = {
        "hostname": settings.smtp_host,
        "local_hostname": socket.getfqdn().encode("idna").decode("ascii"),
        "port": port,
        "use_tls": use_tls,
        "timeout": 15,
    }
    if port == 587 and not use_tls:
        kwargs["start_tls"] = True
    if settings.smtp_user and settings.smtp_password:
        kwargs["username"] = settings.smtp_user
        kwargs["password"] = settings.smtp_password

    await aiosmtplib.send(msg, **kwargs)
    logger.info("SMTP email sent to %s subject=%r", to_email, subject)


async def send_registration_code_email(to_email: str, full_name: str, code: str) -> None:
    subject = "Ilfa One — Код подтверждения регистрации"
    body_text = (
        f"Здравствуйте, {full_name}!\n\n"
        f"Ваш код подтверждения регистрации в Ilfa One: {code}\n"
        f"Код действителен 10 минут.\n"
    )
    body_html = (
        f"<div style='font-family:Arial,sans-serif;max-width:480px;margin:0 auto;padding:20px;'>"
        f"<h2>Подтверждение регистрации в Ilfa One</h2>"
        f"<p>Здравствуйте, <strong>{escape(full_name)}</strong>!</p>"
        f"<p>Введите этот 6-значный код для подтверждения email (действует 10 минут):</p>"
        f"<div style='font-size:28px;font-weight:700;letter-spacing:6px;padding:14px 20px;"
        f"background:#131314;color:#FFFFFF;border-radius:10px;text-align:center;'>{code}</div>"
        f"</div>"
    )
    await send_email_async(to_email, subject, body_text, body_html)


async def send_delete_patient_code_email(
    to_email: str,
    admin_name: str,
    patient_id: str,
    patient_name: str,
    code: str,
) -> None:
    subject = f"Ilfa One — 2FA код удаления пациента {patient_id}"
    body_text = (
        f"Здравствуйте, {admin_name}!\n\n"
        f"Запрошено безвозвратное удаление пациента: {patient_name} (ID: {patient_id}).\n"
        f"Код подтверждения (действует 5 минут): {code}\n"
    )
    body_html = (
        f"<div style='font-family:Arial,sans-serif;max-width:480px;margin:0 auto;padding:20px;'>"
        f"<h2>Подтверждение удаления пациента (2FA)</h2>"
        f"<p>Администратор: <strong>{admin_name}</strong></p>"
        f"<p>Пациент: <strong>{patient_name}</strong> (<code>{patient_id}</code>)</p>"
        f"<p>Код подтверждения (действует 5 минут):</p>"
        f"<div style='font-size:28px;font-weight:700;letter-spacing:6px;padding:14px 20px;"
        f"background:#131314;color:#F43F5E;border-radius:10px;text-align:center;'>{code}</div>"
        f"</div>"
    )
    await send_email_async(to_email, subject, body_text, body_html)
