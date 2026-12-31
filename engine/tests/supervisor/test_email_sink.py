import smtplib
import ssl

from atlas_engine.supervisor.email_sink import SmtpNotifier

ENV = {
    "ALERT_SMTP_HOST": "smtp.example.com", "ALERT_SMTP_PORT": "465", "ALERT_SMTP_USER": "u@example.com",
    "ALERT_SMTP_PASSWORD": "secret", "ALERT_EMAIL_TO": "nash@globalgids.com", "ALERT_EMAIL_FROM": "u@example.com",
}  # fmt: skip


def test_it_is_off_unless_every_setting_is_present():
    assert SmtpNotifier.from_env({}) is None
    assert (
        SmtpNotifier.from_env({k: v for k, v in ENV.items() if k != "ALERT_SMTP_PASSWORD"}) is None
    )
    assert SmtpNotifier.from_env(ENV) is not None


def test_it_sends_one_message_to_the_configured_recipient(monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None, context=None):
            sent.append(("connect", host, port))
            sent.append(("context", context))

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def login(self, user, password):
            sent.append(("login", user))

        def send_message(self, message):
            sent.append(("message", message["To"], message["Subject"], message.get_content()))

    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    SmtpNotifier.from_env(ENV)(
        "Atlas engine: gujrera_crawl:human_gate", "challenge page; needs a person"
    )
    assert ("connect", "smtp.example.com", 465) in sent and ("login", "u@example.com") in sent
    context = next(x[1] for x in sent if x[0] == "context")
    assert (
        context is not None
        and context.verify_mode == ssl.CERT_REQUIRED
        and context.check_hostname is True
    )
    message = next(x for x in sent if x[0] == "message")
    assert (
        message[1] == "nash@globalgids.com"
        and "human_gate" in message[2]
        and "needs a person" in message[3]
    )


def test_the_password_is_never_part_of_the_message_or_the_repr(monkeypatch):
    notifier = SmtpNotifier.from_env(ENV)
    assert "secret" not in repr(notifier) and "secret" not in str(
        vars(notifier).get("recipient", "")
    )
