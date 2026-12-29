import re
import ssl
import time
import socket
import smtplib
from email.header import Header
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid
from typing import Any, Dict, List, Optional, Tuple


AWS_SES_REGIONS: List[Dict[str, str]] = [
    {"region": "us-east-1", "zh_name": "美國東部（北維吉尼亞）", "name": "美國東部（北維吉尼亞）US East (N. Virginia)", "host": "email-smtp.us-east-1.amazonaws.com"},
    {"region": "us-east-2", "zh_name": "美國東部（俄亥俄）", "name": "美國東部（俄亥俄）US East (Ohio)", "host": "email-smtp.us-east-2.amazonaws.com"},
    {"region": "us-west-1", "zh_name": "美國西部（北加州）", "name": "美國西部（北加州）US West (N. California)", "host": "email-smtp.us-west-1.amazonaws.com"},
    {"region": "us-west-2", "zh_name": "美國西部（奧勒岡）", "name": "美國西部（奧勒岡）US West (Oregon)", "host": "email-smtp.us-west-2.amazonaws.com"},
    {"region": "ap-east-1", "zh_name": "亞太地區（香港）", "name": "亞太地區（香港）Asia Pacific (Hong Kong)", "host": "email-smtp.ap-east-1.amazonaws.com"},
    {"region": "ap-northeast-1", "zh_name": "亞太地區（東京）", "name": "亞太地區（東京）Asia Pacific (Tokyo)", "host": "email-smtp.ap-northeast-1.amazonaws.com"},
    {"region": "ap-northeast-2", "zh_name": "亞太地區（首爾）", "name": "亞太地區（首爾）Asia Pacific (Seoul)", "host": "email-smtp.ap-northeast-2.amazonaws.com"},
    {"region": "ap-northeast-3", "zh_name": "亞太地區（大阪）", "name": "亞太地區（大阪）Asia Pacific (Osaka)", "host": "email-smtp.ap-northeast-3.amazonaws.com"},
    {"region": "ap-southeast-1", "zh_name": "亞太地區（新加坡）", "name": "亞太地區（新加坡）Asia Pacific (Singapore)", "host": "email-smtp.ap-southeast-1.amazonaws.com"},
    {"region": "ap-southeast-2", "zh_name": "亞太地區（雪梨）", "name": "亞太地區（雪梨）Asia Pacific (Sydney)", "host": "email-smtp.ap-southeast-2.amazonaws.com"},
    {"region": "ap-southeast-3", "zh_name": "亞太地區（雅加達）", "name": "亞太地區（雅加達）Asia Pacific (Jakarta)", "host": "email-smtp.ap-southeast-3.amazonaws.com"},
    {"region": "ap-south-1", "zh_name": "亞太地區（孟買）", "name": "亞太地區（孟買）Asia Pacific (Mumbai)", "host": "email-smtp.ap-south-1.amazonaws.com"},
    {"region": "eu-west-1", "zh_name": "歐洲（愛爾蘭）", "name": "歐洲（愛爾蘭）Europe (Ireland)", "host": "email-smtp.eu-west-1.amazonaws.com"},
    {"region": "eu-west-2", "zh_name": "歐洲（倫敦）", "name": "歐洲（倫敦）Europe (London)", "host": "email-smtp.eu-west-2.amazonaws.com"},
    {"region": "eu-west-3", "zh_name": "歐洲（巴黎）", "name": "歐洲（巴黎）Europe (Paris)", "host": "email-smtp.eu-west-3.amazonaws.com"},
    {"region": "eu-central-1", "zh_name": "歐洲（法蘭克福）", "name": "歐洲（法蘭克福）Europe (Frankfurt)", "host": "email-smtp.eu-central-1.amazonaws.com"},
    {"region": "eu-north-1", "zh_name": "歐洲（斯德哥爾摩）", "name": "歐洲（斯德哥爾摩）Europe (Stockholm)", "host": "email-smtp.eu-north-1.amazonaws.com"},
    {"region": "eu-south-1", "zh_name": "歐洲（米蘭）", "name": "歐洲（米蘭）Europe (Milan)", "host": "email-smtp.eu-south-1.amazonaws.com"},
    {"region": "ca-central-1", "zh_name": "加拿大（中部）", "name": "加拿大（中部）Canada (Central)", "host": "email-smtp.ca-central-1.amazonaws.com"},
    {"region": "sa-east-1", "zh_name": "南美洲（聖保羅）", "name": "南美洲（聖保羅）South America (São Paulo)", "host": "email-smtp.sa-east-1.amazonaws.com"},
    {"region": "me-south-1", "zh_name": "中東（巴林）", "name": "中東（巴林）Middle East (Bahrain)", "host": "email-smtp.me-south-1.amazonaws.com"},
    {"region": "me-central-1", "zh_name": "中東（阿聯酋）", "name": "中東（阿聯酋）Middle East (UAE)", "host": "email-smtp.me-central-1.amazonaws.com"},
    {"region": "il-central-1", "zh_name": "以色列（特拉維夫）", "name": "以色列（特拉維夫）Israel (Tel Aviv)", "host": "email-smtp.il-central-1.amazonaws.com"},
    {"region": "af-south-1", "zh_name": "非洲（開普敦）", "name": "非洲（開普敦）Africa (Cape Town)", "host": "email-smtp.af-south-1.amazonaws.com"},
]


class CapturingSMTP(smtplib.SMTP):
    """SMTP subclass that captures protocol debug messages safely."""

    def __init__(self, *args, log_buffer: Optional[List[str]] = None, **kwargs):
        self._log_buffer = log_buffer if log_buffer is not None else []
        self._mask_next_client_send = False
        super().__init__(*args, **kwargs)
        self.set_debuglevel(1)

    def _print_debug(self, *args) -> None:
        line = " ".join(str(a) for a in args)
        sanitized = _sanitize_smtp_debug_line(line)
        self._log_buffer.append(sanitized)


class CapturingSMTP_SSL(smtplib.SMTP_SSL):
    """SMTP_SSL subclass that captures protocol debug messages safely."""

    def __init__(self, *args, log_buffer: Optional[List[str]] = None, **kwargs):
        self._log_buffer = log_buffer if log_buffer is not None else []
        super().__init__(*args, **kwargs)
        self.set_debuglevel(1)

    def _print_debug(self, *args) -> None:
        line = " ".join(str(a) for a in args)
        sanitized = _sanitize_smtp_debug_line(line)
        self._log_buffer.append(sanitized)


def _sanitize_smtp_debug_line(line: str) -> str:
    """Mask AUTH PLAIN / AUTH LOGIN base64 credentials in smtplib debug output."""
    # Mask AUTH PLAIN <base64>
    line = re.sub(
        r"(AUTH\s+PLAIN\s+)([A-Za-z0-9+/=]+)",
        r"\1[MASKED_CREDENTIALS]",
        line,
        flags=re.IGNORECASE,
    )
    # Mask standalone base64 payload lines during AUTH LOGIN challenge
    # e.g., send: 'dXNlcm5hbWU=\r\n'
    if line.startswith("send:"):
        payload_match = re.match(r"^(send:\s*['\"])([A-Za-z0-9+/=]{8,})(\\r\\n['\"])$", line.strip())
        if payload_match:
            cmd_check = payload_match.group(2).upper()
            known_cmds = {"STARTTLS", "NOOP", "QUIT", "RSET", "DATA", "HELP"}
            if cmd_check not in known_cmds:
                return f"{payload_match.group(1)}[MASKED_AUTH_DATA]{payload_match.group(3)}"
    return line


def diagnose_aws_smtp_error(error_text: str, port: int, encryption: str) -> str:
    """Provide actionable AWS SES troubleshooting hints based on common SMTP errors."""
    err = error_text.lower()

    if "535" in err or "authentication credentials invalid" in err or "auth" in err and "invalid" in err:
        return (
            "AWS SES 認證失敗 (535)：請確認使用的是 SES 控制台「SMTP Settings -> Create SMTP Credentials」"
            "產生的專用 SMTP 帳號密碼，而非一般 IAM Access Key ID / Secret Access Key；"
            "同時確認 SMTP 憑證所屬的 AWS Region 與當前 SMTP Host 區域一致。"
        )
    if "554" in err and ("not verified" in err or "email address is not verified" in err):
        return (
            "AWS SES 信箱未驗證 (554)：若您的 AWS SES 仍處於沙盒模式 (Sandbox)，"
            "「寄件者 (From)」與「所有收件者 (To/Cc/Bcc)」皆須在該 Region 的 Verified Identities 完成驗證；"
            "或向 AWS 申請移出 Sandbox (Production Access)。"
        )
    if "554" in err and "configuration set" in err:
        return "AWS SES Configuration Set 不存在或名稱拼寫錯誤，請檢查該 Region 下的 Configuration Set 設定或留空。"
    if "550" in err or "access denied" in err:
        return "權限不足或網域發信策略拒絕 (550)：請檢查 IAM 寄信權限 (ses:SendRawEmail) 或 SES Identity Authorization Policy。"
    if "wrong_version_number" in err or "ssl" in err and "unexpected_eof" in err or "record layer failure" in err:
        return (
            f"TLS/SSL 握手協定不匹配 (目前設定 Port {port} / {encryption})："
            "AWS SES 通常在 Port 587 / 2587 使用 STARTTLS，在 Port 465 / 2465 使用 SSL/TLS (TLS Wrapper)。"
        )
    if "starttls extension not supported" in err:
        return "伺服器未回應 STARTTLS 支援：若使用 Port 465 / 2465 請改選 SSL/TLS；若為本地測試伺服器請改選 NONE。"
    if "timed out" in err or "timeout" in err or "10060" in err or "connection refused" in err:
        if port == 25:
            return (
                "連線逾時 (Port 25)：多數雲端主機與 ISP 預設封鎖或限制對外 Port 25，"
                "建議改用 AWS SES 支援的 Port 587 (STARTTLS) 或 Port 465 (SSL/TLS) 或 2587 / 2465。"
            )
        return (
            f"無法連線至 SMTP 伺服器 (Port {port})：請檢查 Host 網址是否正確、"
            "防火牆 / Security Group 是否放行對外埠號，以及網路環境是否可連線至 AWS。"
        )
    if "getaddrinfo failed" in err or "name or service not known" in err or "11001" in err:
        return "DNS 解析失敗：請檢查 SMTP Host 主機名稱拼寫是否正確（例如 email-smtp.us-east-1.amazonaws.com）。"
    return ""


def parse_email_list(raw: str) -> List[str]:
    if not raw:
        return []
    parts = re.split(r"[,;，；\n]+", raw)
    return [p.strip() for p in parts if p.strip()]


def _open_and_authenticate(
    host: str,
    port: int,
    encryption: str,
    username: str,
    password: str,
    timeout: int = 15,
) -> Tuple[smtplib.SMTP, List[str]]:
    log_buffer: List[str] = []
    enc = (encryption or "STARTTLS").upper()
    context = ssl.create_default_context()

    if enc in ("SSL", "SSL/TLS", "TLS"):
        server: smtplib.SMTP = CapturingSMTP_SSL(
            host=host,
            port=port,
            timeout=timeout,
            context=context,
            log_buffer=log_buffer,
        )
        server.ehlo()
    else:
        server = CapturingSMTP(
            host=host,
            port=port,
            timeout=timeout,
            log_buffer=log_buffer,
        )
        server.ehlo()
        if enc == "STARTTLS":
            server.starttls(context=context)
            server.ehlo()

    if username or password:
        server.login(username, password)

    return server, log_buffer


def verify_smtp_connection(
    host: str,
    port: int,
    encryption: str,
    username: str,
    password: str,
    timeout: int = 15,
) -> Dict[str, Any]:
    """Test TCP + TLS/STARTTLS + SMTP AUTH without sending an email."""
    start = time.perf_counter()
    server: Optional[smtplib.SMTP] = None
    log_buffer: List[str] = []
    try:
        server, log_buffer = _open_and_authenticate(
            host=host,
            port=port,
            encryption=encryption,
            username=username,
            password=password,
            timeout=timeout,
        )
        noop_code, noop_msg = server.noop()
        duration_ms = int((time.perf_counter() - start) * 1000)
        server.quit()
        return {
            "success": True,
            "duration_ms": duration_ms,
            "message": f"連線與 SMTP 認證成功 (NOOP {noop_code} {noop_msg.decode('utf-8', errors='replace')})，耗時 {duration_ms} ms",
            "diagnosis_hint": "",
            "smtp_log": "\n".join(log_buffer),
        }
    except Exception as exc:
        duration_ms = int((time.perf_counter() - start) * 1000)
        err_msg = f"{type(exc).__name__}: {exc}"
        if server is not None:
            try:
                server.close()
            except Exception:
                pass
        return {
            "success": False,
            "duration_ms": duration_ms,
            "message": err_msg,
            "diagnosis_hint": diagnose_aws_smtp_error(err_msg, port, encryption),
            "smtp_log": "\n".join(log_buffer),
        }


def _extract_ses_message_id(log_lines: List[str]) -> str:
    """Extract AWS SES Message ID from '250 Ok <message-id>' reply line in debug logs."""
    for line in reversed(log_lines):
        match = re.search(r"250\s+Ok\s+([0-9a-fA-F\-]{16,})", line)
        if match:
            return match.group(1)
    return ""


def send_test_email(
    account: Dict[str, Any],
    to_addrs: List[str],
    subject: str,
    body_text: str = "",
    body_html: str = "",
    content_mode: str = "html",
    from_email_override: str = "",
    from_name_override: Optional[str] = None,
    cc_addrs: Optional[List[str]] = None,
    bcc_addrs: Optional[List[str]] = None,
    reply_to: str = "",
    config_set: str = "",
    message_tags: str = "",
    attachments: Optional[List[Dict[str, Any]]] = None,
    timeout: int = 20,
) -> Dict[str, Any]:
    """Build MIME email and send through the configured AWS SES / SMTP account."""
    cc_list = cc_addrs or []
    bcc_list = bcc_addrs or []
    all_recipients = to_addrs + cc_list + bcc_list
    if not all_recipients:
        return {
            "success": False,
            "duration_ms": 0,
            "ses_message_id": "",
            "error_message": "至少需要填寫一個收件者信箱 (To)",
            "diagnosis_hint": "",
            "smtp_log": "",
        }

    sender_email = (from_email_override or account["from_email"]).strip()
    sender_name = (
        from_name_override.strip()
        if from_name_override is not None
        else (account.get("from_name") or "").strip()
    )

    # Build MIME structure
    has_attachments = bool(attachments)
    mode = (content_mode or "html").lower()

    if mode == "text":
        body_part: Any = MIMEText(body_text or "", "plain", "utf-8")
    elif mode == "html":
        alt = MIMEMultipart("alternative")
        fallback_text = body_text.strip() if body_text else re.sub(r"<[^>]+>", "", body_html or "")
        alt.attach(MIMEText(fallback_text, "plain", "utf-8"))
        alt.attach(MIMEText(body_html or "", "html", "utf-8"))
        body_part = alt
    else:  # multipart explicit text + html
        alt = MIMEMultipart("alternative")
        alt.attach(MIMEText(body_text or "", "plain", "utf-8"))
        alt.attach(MIMEText(body_html or "", "html", "utf-8"))
        body_part = alt

    if has_attachments:
        msg: Any = MIMEMultipart("mixed")
        msg.attach(body_part)
        for att in attachments or []:
            part = MIMEApplication(att["content"], Name=att["filename"])
            part.add_header(
                "Content-Disposition",
                "attachment",
                filename=("utf-8", "", att["filename"]),
            )
            msg.attach(part)
    else:
        msg = body_part

    if sender_name:
        msg["From"] = formataddr((str(Header(sender_name, "utf-8")), sender_email))
    else:
        msg["From"] = sender_email

    msg["To"] = ", ".join(to_addrs)
    if cc_list:
        msg["Cc"] = ", ".join(cc_list)
    if reply_to.strip():
        msg["Reply-To"] = reply_to.strip()

    msg["Subject"] = Header(subject, "utf-8")
    msg["Date"] = formatdate(localtime=True)
    domain_part = sender_email.split("@")[-1] if "@" in sender_email else "aws-smtp-test.local"
    msg["Message-ID"] = make_msgid(domain=domain_part)

    # AWS SES optional headers
    effective_config_set = (config_set if config_set != "" else account.get("config_set", "")).strip()
    if effective_config_set:
        msg["X-SES-CONFIGURATION-SET"] = effective_config_set
    if message_tags.strip():
        msg["X-SES-MESSAGE-TAGS"] = message_tags.strip()

    start = time.perf_counter()
    server: Optional[smtplib.SMTP] = None
    log_buffer: List[str] = []

    try:
        server, log_buffer = _open_and_authenticate(
            host=account["host"],
            port=int(account["port"]),
            encryption=account["encryption"],
            username=account["username"],
            password=account["password"],
            timeout=timeout,
        )
        refused = server.sendmail(sender_email, all_recipients, msg.as_string())
        duration_ms = int((time.perf_counter() - start) * 1000)
        server.quit()

        ses_msg_id = _extract_ses_message_id(log_buffer)
        if refused:
            return {
                "success": False,
                "duration_ms": duration_ms,
                "ses_message_id": ses_msg_id,
                "from_addr": sender_email,
                "error_message": f"部分收件者被拒絕: {refused}",
                "diagnosis_hint": diagnose_aws_smtp_error(str(refused), int(account["port"]), account["encryption"]),
                "smtp_log": "\n".join(log_buffer),
            }

        return {
            "success": True,
            "duration_ms": duration_ms,
            "ses_message_id": ses_msg_id,
            "from_addr": sender_email,
            "error_message": "",
            "diagnosis_hint": "",
            "smtp_log": "\n".join(log_buffer),
        }
    except (smtplib.SMTPException, socket.error, ssl.SSLError, OSError) as exc:
        duration_ms = int((time.perf_counter() - start) * 1000)
        err_msg = f"{type(exc).__name__}: {exc}"
        if server is not None:
            try:
                server.close()
            except Exception:
                pass
        return {
            "success": False,
            "duration_ms": duration_ms,
            "ses_message_id": "",
            "from_addr": sender_email,
            "error_message": err_msg,
            "diagnosis_hint": diagnose_aws_smtp_error(err_msg, int(account["port"]), account["encryption"]),
            "smtp_log": "\n".join(log_buffer),
        }
