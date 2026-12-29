import socket
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import database as db
from app.main import app


class MockSESServer:
    """Minimal mock AWS SES SMTP server for testing AUTH, NOOP, and DATA."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.sock.listen(5)
        self._stop = False
        self.received_messages = []
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        self.sock.settimeout(0.5)
        while not self._stop:
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle_client, args=(conn,), daemon=True).start()

    def _handle_client(self, conn: socket.socket):
        with conn:
            conn.sendall(b"220 email-smtp.us-east-1.amazonaws.com ESMTP SimpleEmailService\r\n")
            in_data = False
            data_buf = []
            buf = b""
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                buf += chunk
                while b"\r\n" in buf:
                    line_bytes, buf = buf.split(b"\r\n", 1)
                    line = line_bytes.decode("utf-8", errors="replace")
                    if in_data:
                        if line == ".":
                            in_data = False
                            self.received_messages.append("\r\n".join(data_buf))
                            data_buf = []
                            conn.sendall(b"250 Ok 0100018f99887766-aabbccdd-1122-3344-5566-77889900aabb-000000\r\n")
                        else:
                            data_buf.append(line)
                        continue

                    upper = line.upper()
                    if upper.startswith("EHLO") or upper.startswith("HELO"):
                        conn.sendall(
                            b"250-email-smtp.amazonaws.com\r\n"
                            b"250-8BITMIME\r\n"
                            b"250-AUTH PLAIN LOGIN\r\n"
                            b"250 Ok\r\n"
                        )
                    elif upper.startswith("AUTH PLAIN"):
                        if "INVALID" in upper:
                            conn.sendall(b"535 Authentication Credentials Invalid\r\n")
                        else:
                            conn.sendall(b"235 Authentication successful.\r\n")
                    elif upper.startswith("NOOP"):
                        conn.sendall(b"250 Ok\r\n")
                    elif upper.startswith("MAIL FROM"):
                        conn.sendall(b"250 Ok\r\n")
                    elif upper.startswith("RCPT TO"):
                        conn.sendall(b"250 Ok\r\n")
                    elif upper == "DATA":
                        in_data = True
                        conn.sendall(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                    elif upper.startswith("QUIT"):
                        conn.sendall(b"221 Bye\r\n")
                        return
                    else:
                        conn.sendall(b"250 Ok\r\n")

    def close(self):
        self._stop = True
        self.sock.close()


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch):
    test_db = tmp_path / "test_smtp.db"
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", test_db)
    db.init_db()

    mock_ses = MockSESServer()
    with TestClient(app) as client:
        yield client, mock_ses
    mock_ses.close()


def test_auth_and_account_crud_and_send(test_env):
    client, mock_ses = test_env

    # 0. Unauthenticated requests must be redirected (HTML) or rejected 401 (API)
    for route in ("/", "/accounts", "/send", "/logs"):
        unauth_page = client.get(route, follow_redirects=False)
        assert unauth_page.status_code == 302
        assert unauth_page.headers["location"] == "/login"

    assert client.get("/api/accounts").status_code == 401
    assert client.get("/api/logs").status_code == 401

    # Login page shows initial setup mode when no admin exists
    login_page = client.get("/login")
    assert login_page.status_code == 200
    assert "首次啟用：建立管理員帳號" in login_page.text

    # Initial admin setup
    setup_res = client.post(
        "/api/auth/setup",
        json={"username": "admin", "password": "InitialPassword123"},
    )
    assert setup_res.status_code == 200
    assert setup_res.json()["username"] == "admin"

    # Second setup attempt must be forbidden (403)
    setup_again = client.post(
        "/api/auth/setup",
        json={"username": "hacker", "password": "Password123"},
    )
    assert setup_again.status_code == 403

    # Test logout & re-login
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/accounts").status_code == 401
    assert (
        client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "WrongPassword"},
        ).status_code
        == 401
    )
    login_ok = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "InitialPassword123"},
    )
    assert login_ok.status_code == 200
    old_cookie = client.cookies.get("aws_smtp_session")

    # Test change password & verify old session token is invalidated
    chg_res = client.post(
        "/api/auth/change-password",
        json={
            "current_password": "InitialPassword123",
            "new_password": "UpdatedPassword456",
        },
    )
    assert chg_res.status_code == 200
    new_cookie = client.cookies.get("aws_smtp_session")
    assert new_cookie != old_cookie

    client.cookies.set("aws_smtp_session", old_cookie)
    assert client.get("/api/accounts").status_code == 401
    client.cookies.set("aws_smtp_session", new_cookie)

    # 1. Verify HTML pages render when authenticated
    for route in ("/", "/accounts", "/send", "/logs"):
        res = client.get(route)
        assert res.status_code == 200
        assert "SMTP 帳號管理與發信測試工具" in res.text

    # 2. Verify AWS regions list
    regions_res = client.get("/api/aws-regions")
    assert regions_res.status_code == 200
    assert any(r["region"] == "us-east-1" for r in regions_res.json()["regions"])

    # 3. Create SMTP account
    create_res = client.post(
        "/api/accounts",
        json={
            "name": "AWS US-East-1 測試帳號",
            "aws_region": "us-east-1",
            "host": "127.0.0.1",
            "port": mock_ses.port,
            "encryption": "NONE",
            "username": "AKIAIOSFODNN7EXAMPLE",
            "password": "SuperSecretSmtpPassword123",
            "from_email": "sender@example.com",
            "from_name": "TechTop AWS",
            "config_set": "my-ses-config-set",
            "notes": "Sandbox test",
        },
    )
    assert create_res.status_code == 200
    acc = create_res.json()["account"]
    acc_id = acc["id"]
    assert "password" not in acc
    assert "SuperSecret" not in acc["password_masked"]

    # 4. Test connection on saved account & verify credential masking in log
    conn_res = client.post(f"/api/accounts/{acc_id}/test")
    assert conn_res.status_code == 200
    conn_data = conn_res.json()
    assert conn_data["success"] is True
    assert "[MASKED_CREDENTIALS]" in conn_data["smtp_log"]
    assert "SuperSecretSmtpPassword123" not in conn_data["smtp_log"]

    # 5. Update account without overriding password (empty password preserves existing)
    upd_res = client.put(
        f"/api/accounts/{acc_id}",
        json={
            "name": "AWS US-East-1 正式帳號",
            "aws_region": "us-east-1",
            "host": "127.0.0.1",
            "port": mock_ses.port,
            "encryption": "NONE",
            "username": "AKIAIOSFODNN7EXAMPLE",
            "password": "",
            "from_email": "sender@example.com",
            "from_name": "TechTop Prod",
            "config_set": "prod-config-set",
            "notes": "Updated",
        },
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["account"]["name"] == "AWS US-East-1 正式帳號"

    # 6. Send test email with attachment & SES headers
    send_res = client.post(
        "/api/send",
        data={
            "account_id": str(acc_id),
            "to_addrs": "user1@example.com, user2@example.com",
            "cc_addrs": "cc@example.com",
            "subject": "AWS SES 自動化測試信件",
            "content_mode": "html",
            "body_html": "<h1>Hello AWS SES</h1>",
            "from_email": "sender@example.com",
            "from_name": "TechTop Prod",
            "config_set": "prod-config-set",
            "message_tags": "env=test",
        },
        files=[("files", ("report.txt", b"hello attachment", "text/plain"))],
    )
    assert send_res.status_code == 200
    send_data = send_res.json()
    assert send_data["success"] is True
    assert send_data["ses_message_id"].startswith("0100018f99887766")
    assert len(mock_ses.received_messages) == 1
    raw_mime = mock_ses.received_messages[0]
    assert "X-SES-CONFIGURATION-SET: prod-config-set" in raw_mime
    assert "X-SES-MESSAGE-TAGS: env=test" in raw_mime
    assert "report.txt" in raw_mime

    # 7. Verify send history logs endpoint
    logs_res = client.get("/api/logs")
    assert logs_res.status_code == 200
    logs = logs_res.json()["logs"]
    assert len(logs) == 1
    assert logs[0]["status"] == "SUCCESS"
    assert logs[0]["ses_message_id"] == send_data["ses_message_id"]

    # 8. Delete account
    del_res = client.delete(f"/api/accounts/{acc_id}")
    assert del_res.status_code == 200
    assert client.get("/api/accounts").json()["accounts"] == []
