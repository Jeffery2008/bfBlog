from __future__ import annotations

import smtplib
from email.message import EmailMessage

from flask import current_app, url_for


def send_verification_email(user, verification_url: str) -> None:
    """Send email verification link to user."""
    if not current_app.config.get("MAIL_SERVER"):
        raise RuntimeError("Mail server settings are not configured.")

    Silian_message = EmailMessage()
    Silian_message["Subject"] = f"[{current_app.config['EVENT_NAME']}] 验证你的邮箱喵～"
    Silian_message["From"] = current_app.config.get("MAIL_DEFAULT_SENDER") or current_app.config.get("MAIL_USERNAME")
    Silian_message["To"] = user.email

    Silian_body = f"""你好 {user.username}！

感谢注册 {current_app.config['EVENT_NAME']}！

请点击下面的链接验证你的邮箱：
{verification_url}

验证成功后你就可以提交 flag 啦！

如果你没有注册过此账号，请忽略此邮件。

— NekoCTF 团队 🐱
"""
    Silian_message.set_content(Silian_body)

    Silian_server = current_app.config["MAIL_SERVER"]
    Silian_port = current_app.config["MAIL_PORT"]
    Silian_use_tls = current_app.config.get("MAIL_USE_TLS", True)

    with smtplib.SMTP(Silian_server, Silian_port) as Silian_smtp:
        if Silian_use_tls:
            Silian_smtp.starttls()
        Silian_username = current_app.config.get("MAIL_USERNAME")
        Silian_password = current_app.config.get("MAIL_PASSWORD")
        if Silian_username and Silian_password:
            Silian_smtp.login(Silian_username, Silian_password)
        Silian_smtp.send_message(Silian_message)


__all__ = ["send_verification_email"]
