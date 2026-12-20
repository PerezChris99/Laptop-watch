import pytest

import laptopwatch_billing.email_delivery as email_delivery


def clear_email_environment(monkeypatch):
    for name in (
        "LW_EMAIL_SMTP_HOST",
        "LW_EMAIL_SMTP_PORT",
        "LW_EMAIL_SMTP_USERNAME",
        "LW_EMAIL_SMTP_PASSWORD",
        "LW_EMAIL_FROM",
    ):
        monkeypatch.delenv(name, raising=False)


def test_no_smtp_configuration_keeps_self_service_disabled(monkeypatch):
    clear_email_environment(monkeypatch)
    assert email_delivery.smtp_sender_from_env() is None


@pytest.mark.parametrize(
    "settings",
    [
        {"LW_EMAIL_SMTP_HOST": "smtp.example.com"},
        {"LW_EMAIL_FROM": "accounts@example.com"},
        {
            "LW_EMAIL_SMTP_HOST": "smtp.example.com",
            "LW_EMAIL_FROM": "accounts@example.com",
            "LW_EMAIL_SMTP_USERNAME": "user",
        },
        {
            "LW_EMAIL_SMTP_HOST": "smtp.example.com",
            "LW_EMAIL_FROM": "accounts@example.com",
            "LW_EMAIL_SMTP_PORT": "not-a-port",
        },
        {
            "LW_EMAIL_SMTP_HOST": "smtp.example.com",
            "LW_EMAIL_FROM": "accounts@example.com\\r\\nBcc: victim@example.com",
        },
    ],
)
def test_incomplete_or_unsafe_smtp_configuration_is_rejected(monkeypatch, settings):
    clear_email_environment(monkeypatch)
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(RuntimeError):
        email_delivery.smtp_sender_from_env()


def test_starttls_is_mandatory_for_submission_ports(monkeypatch):
    clear_email_environment(monkeypatch)
    monkeypatch.setenv("LW_EMAIL_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("LW_EMAIL_SMTP_PORT", "587")
    monkeypatch.setenv("LW_EMAIL_FROM", "accounts@example.com")
    monkeypatch.setenv("LW_EMAIL_SMTP_USERNAME", "mailer")
    monkeypatch.setenv("LW_EMAIL_SMTP_PASSWORD", "secret")

    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            calls.append(("connect", host, port, timeout))

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def ehlo(self):
            calls.append(("ehlo",))

        def starttls(self, context):
            assert context.check_hostname is True
            assert context.verify_mode == 2
            calls.append(("starttls",))

        def login(self, username, password):
            calls.append(("login", username, password))

        def send_message(self, message):
            calls.append(("send", message["From"], message["To"], message["Subject"]))

    monkeypatch.setattr(email_delivery.smtplib, "SMTP", FakeSMTP)
    sender = email_delivery.smtp_sender_from_env()
    assert sender is not None
    sender("owner@example.com", "Verify LaptopWatch", "one-time token")
    assert [item[0] for item in calls] == ["connect", "ehlo", "starttls", "ehlo", "login", "send"]
    assert calls[-1] == ("send", "accounts@example.com", "owner@example.com", "Verify LaptopWatch")


def test_implicit_tls_is_used_for_port_465(monkeypatch):
    clear_email_environment(monkeypatch)
    monkeypatch.setenv("LW_EMAIL_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("LW_EMAIL_SMTP_PORT", "465")
    monkeypatch.setenv("LW_EMAIL_FROM", "accounts@example.com")
    calls = []

    class FakeSMTPSSL:
        def __init__(self, host, port, timeout, context):
            assert context.check_hostname is True
            assert context.verify_mode == 2
            calls.append(("tls-connect", host, port, timeout))

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def ehlo(self):
            calls.append(("ehlo",))

        def send_message(self, message):
            calls.append(("send", message["To"]))

    monkeypatch.setattr(email_delivery.smtplib, "SMTP_SSL", FakeSMTPSSL)
    sender = email_delivery.smtp_sender_from_env()
    assert sender is not None
    sender("owner@example.com", "Recovery", "recovery token")
    assert calls == [
        ("tls-connect", "smtp.example.com", 465, 10),
        ("ehlo",),
        ("send", "owner@example.com"),
    ]
