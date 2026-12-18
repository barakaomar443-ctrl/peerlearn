"""Gmail/SMTP hardening: port 465, App-password spaces, timeouts, error codes, unsafe plain-text login, odd host names.

Network cases use a throw-away server on 127.0.0.1 inside the test; nothing leaves the machine.
"""
import smtplib
import socket
import threading

import pytest

from services import email_service

ALL_VARS = ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM", "SMTP_SECURITY",
            "SMTP_TIMEOUT", "PEERLEARN_SMTP_HOST", "PEERLEARN_SMTP_PORT", "PEERLEARN_SMTP_USERNAME",
            "PEERLEARN_SMTP_PASSWORD", "PEERLEARN_SMTP_FROM", "PEERLEARN_SMTP_SSL", "PEERLEARN_SMTP_STARTTLS")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ALL_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(email_service, "last_error", "")


def configure(monkeypatch, **values):
    for key, value in values.items():
        monkeypatch.setenv(key, str(value))


class FakeSMTP:
    """Stands in for smtplib.SMTP / SMTP_SSL and records what the code did."""
    instances, login_calls = [], []
    starttls_error = login_error = send_error = None

    def __init__(self, host, port, timeout=None, context=None, **kw):
        self.host, self.port, self.timeout = host, port, timeout
        self.tls = False
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        if FakeSMTP.starttls_error:
            raise FakeSMTP.starttls_error
        self.tls = True

    def login(self, user, password):
        FakeSMTP.login_calls.append((user, password))
        if FakeSMTP.login_error:
            raise FakeSMTP.login_error

    def send_message(self, msg):
        if FakeSMTP.send_error:
            raise FakeSMTP.send_error


@pytest.fixture
def fake(monkeypatch):
    FakeSMTP.instances, FakeSMTP.login_calls = [], []
    FakeSMTP.starttls_error = FakeSMTP.login_error = FakeSMTP.send_error = None
    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(email_service.smtplib, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


def gmail(monkeypatch, **extra):
    configure(monkeypatch, SMTP_HOST="smtp.gmail.com", SMTP_USER="me@gmail.com", SMTP_PASSWORD="abcd efgh ijkl mnop",
              SMTP_FROM="PeerLearn <me@gmail.com>", **extra)


# ---- configuration ---------------------------------------------------------
def test_port_465_means_ssl_unless_told_otherwise(monkeypatch):
    gmail(monkeypatch, SMTP_PORT=465)
    assert email_service.get_email_status()["security"] == "ssl"
    monkeypatch.setenv("SMTP_SECURITY", "starttls")
    assert email_service.get_email_status()["security"] == "starttls"


def test_default_is_587_starttls_and_status_never_contains_the_password(monkeypatch):
    gmail(monkeypatch)
    status = email_service.get_email_status()
    assert (status["port"], status["security"], status["has_login"]) == (587, "starttls", True)
    assert "abcd" not in repr(status)


@pytest.mark.parametrize("raw, expected", [("10", 10.0), ("1", 3.0), ("500", 60.0), ("abc", 10.0), ("", 10.0)])
def test_timeout_is_clamped(monkeypatch, raw, expected):
    gmail(monkeypatch, SMTP_TIMEOUT=raw)
    assert email_service.get_email_status()["timeout"] == expected


def test_security_aliases(monkeypatch):
    gmail(monkeypatch)
    for word, expected in (("SSL", "ssl"), ("tls", "ssl"), ("none", "none"), ("STARTTLS", "starttls"), ("weird", "starttls")):
        monkeypatch.setenv("SMTP_SECURITY", word)
        assert email_service.get_email_status()["security"] == expected


# ---- sending ---------------------------------------------------------------
def test_gmail_app_password_spaces_are_removed_but_other_hosts_keep_them(monkeypatch, fake):
    gmail(monkeypatch)
    assert email_service.send_email("a@b.io", "s", "t") == (True, "")
    assert fake.login_calls[-1] == ("me@gmail.com", "abcdefghijklmnop")
    assert fake.instances[-1].tls and fake.instances[-1].timeout == 10.0
    configure(monkeypatch, SMTP_HOST="smtp.other.example", SMTP_PASSWORD="two words")
    email_service.send_email("a@b.io", "s", "t")
    assert fake.login_calls[-1][1] == "two words"


def test_password_is_never_sent_without_encryption_to_a_remote_host(monkeypatch, fake):
    gmail(monkeypatch, SMTP_SECURITY="none")
    assert email_service.send_email("a@b.io", "s", "t") == (False, "tls")
    assert fake.login_calls == [] and fake.instances == []


def test_plain_connection_is_allowed_for_a_local_test_server(monkeypatch, fake):
    configure(monkeypatch, SMTP_HOST="127.0.0.1", SMTP_PORT=1025, SMTP_FROM="a@test", SMTP_USER="u", SMTP_PASSWORD="p",
              SMTP_SECURITY="none")
    assert email_service.send_email("a@b.io", "s", "t") == (True, "")


@pytest.mark.parametrize("attr, exc, code", [
    ("login_error", smtplib.SMTPAuthenticationError(535, b"bad"), "auth"),
    ("send_error", smtplib.SMTPSenderRefused(530, b"Authentication Required", "me@gmail.com"), "auth"),
    ("send_error", smtplib.SMTPSenderRefused(553, b"bad sender", "x"), "rejected"),
    ("send_error", smtplib.SMTPRecipientsRefused({"a@b.io": (550, b"no")}), "rejected"),
    ("starttls_error", smtplib.SMTPNotSupportedError("STARTTLS extension not supported"), "tls"),
    ("send_error", TimeoutError("timed out"), "timeout"),
    ("send_error", ConnectionRefusedError(), "connection"),
    ("send_error", smtplib.SMTPServerDisconnected("gone"), "connection"),
    ("send_error", UnicodeEncodeError("ascii", "é", 0, 1, "x"), "rejected"),
])
def test_every_failure_maps_to_a_clear_code_and_never_raises(monkeypatch, fake, attr, exc, code):
    gmail(monkeypatch)
    setattr(fake, attr, exc)
    assert email_service.send_email("a@b.io", "s", "t") == (False, code)
    assert email_service.last_error == code


def test_unexpected_exceptions_become_error_not_a_crash(monkeypatch, fake):
    gmail(monkeypatch)
    fake.send_error = RuntimeError("boom with secret-token-123")
    assert email_service.send_email("a@b.io", "s", "t") == (False, "error")


def test_failures_do_not_log_credentials_or_message_text(monkeypatch, fake, caplog):
    gmail(monkeypatch)
    fake.login_error = smtplib.SMTPAuthenticationError(535, b"password abcdefghijklmnop wrong")
    with caplog.at_level("DEBUG", logger="peerlearn.email"):
        email_service.send_email("victim@example.com", "Subject-XYZ", "Body-TEXT-XYZ")
    logged = caplog.text
    for secret in ("abcd", "mnop", "Body-TEXT-XYZ", "Subject-XYZ", "victim@example.com"):
        assert secret not in logged


# ---- real sockets on localhost ---------------------------------------------
class LocalServer:
    """Minimal SMTP server. mode='ok' answers everything with 250; mode='silent' accepts and never speaks."""

    def __init__(self, mode="ok"):
        self.mode, self.received = mode, []
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        self._stop = False
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while not self._stop:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn):
        try:
            if self.mode == "silent":
                threading.Event().wait(8)
                return
            conn.sendall(b"220 test ESMTP\r\n")
            reader, data_mode = conn.makefile("rb"), False
            for line in reader:
                if data_mode:
                    if line == b".\r\n":
                        data_mode = False
                        conn.sendall(b"250 queued\r\n")
                    else:
                        self.received.append(line)
                    continue
                verb = line.strip().upper()
                if verb.startswith(b"DATA"):
                    data_mode = True
                    conn.sendall(b"354 go\r\n")
                elif verb.startswith(b"QUIT"):
                    conn.sendall(b"221 bye\r\n")
                    return
                else:
                    conn.sendall(b"250 ok\r\n")
        finally:
            conn.close()

    def close(self):
        self._stop = True
        self.sock.close()


@pytest.fixture
def local_server():
    servers = []

    def make(mode="ok"):
        servers.append(LocalServer(mode))
        return servers[-1]
    yield make
    for server in servers:
        server.close()


def test_real_message_reaches_a_local_server_with_a_non_ascii_computer_name(monkeypatch, local_server):
    """smtplib used to crash with UnicodeEncodeError when the OS host name (e.g. an Arabic PC name) is not ASCII."""
    server = local_server("ok")
    configure(monkeypatch, SMTP_HOST="127.0.0.1", SMTP_PORT=server.port, SMTP_FROM="PeerLearn <a@test>", SMTP_SECURITY="none")
    monkeypatch.setattr(socket, "getfqdn", lambda *a: "جهاز-أحمد.local")
    assert email_service.send_email("student@example.com", "Hello", "Plain body") == (True, "")
    assert any(b"Plain body" in line for line in server.received)


def test_a_server_that_never_answers_gives_timeout_quickly(monkeypatch, local_server):
    server = local_server("silent")
    configure(monkeypatch, SMTP_HOST="127.0.0.1", SMTP_PORT=server.port, SMTP_FROM="a@test", SMTP_SECURITY="none", SMTP_TIMEOUT=3)
    assert email_service.send_email("a@b.io", "s", "t") == (False, "timeout")


def test_a_closed_port_gives_connection(monkeypatch):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        closed_port = probe.getsockname()[1]
    configure(monkeypatch, SMTP_HOST="127.0.0.1", SMTP_PORT=closed_port, SMTP_FROM="a@test", SMTP_SECURITY="none")
    assert email_service.send_email("a@b.io", "s", "t") == (False, "connection")


def test_header_injection_is_still_refused(monkeypatch, fake):
    gmail(monkeypatch)
    assert email_service.send_email("a@b.io\nBcc: x@y.io", "s", "t") == (False, "rejected")
