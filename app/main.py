import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

from app import database as db
from app.auth import (
    SESSION_COOKIE_NAME,
    create_session_token,
    hash_password,
    pwd_version_tag,
    verify_password,
    verify_session_token,
)
from app.smtp_service import (
    AWS_SES_REGIONS,
    parse_email_list,
    send_test_email,
    verify_smtp_connection,
)

APP_DIR = Path(__file__).resolve().parent


def bootstrap_admin_from_env() -> None:
    """Optionally initialize first admin user from environment variables if DB has no users."""
    if db.count_users() > 0:
        return
    env_user = os.getenv("ADMIN_USERNAME", "").strip()
    env_pwd = os.getenv("ADMIN_PASSWORD", "")
    if env_user and env_pwd:
        db.create_user(env_user, hash_password(env_pwd))


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    bootstrap_admin_from_env()
    yield


app = FastAPI(
    title="AWS SES / SMTP 測試與帳號管理系統",
    version="1.1.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))


def get_current_user(request: Request) -> Optional[Dict[str, Any]]:
    token = request.cookies.get(SESSION_COOKIE_NAME, "")
    return verify_session_token(token)


def require_auth(request: Request) -> Dict[str, Any]:
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="尚未登入或登入已過期，請重新登入")
    return user


def _set_auth_cookie(response: Response, token: str) -> None:
    expire_hours = int(os.getenv("SESSION_EXPIRE_HOURS", str(24 * 7)))
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=expire_hours * 3600,
        httponly=True,
        samesite="lax",
        path="/",
    )


# ==================== PYDANTIC SCHEMAS ====================
class SetupAdminPayload(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=6, max_length=128)


class LoginPayload(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class ChangePasswordPayload(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6, max_length=128)


class AccountCreatePayload(BaseModel):
    name: str = Field(..., min_length=1)
    aws_region: str = ""
    host: str = Field(..., min_length=1)
    port: int = Field(default=587, ge=1, le=65535)
    encryption: str = Field(default="STARTTLS")
    username: str = ""
    password: str = ""
    from_email: str = Field(..., min_length=3)
    from_name: str = ""
    config_set: str = ""
    notes: str = ""


class AccountUpdatePayload(BaseModel):
    name: str = Field(..., min_length=1)
    aws_region: str = ""
    host: str = Field(..., min_length=1)
    port: int = Field(default=587, ge=1, le=65535)
    encryption: str = Field(default="STARTTLS")
    username: str = ""
    password: Optional[str] = None
    from_email: str = Field(..., min_length=3)
    from_name: str = ""
    config_set: str = ""
    notes: str = ""


class RawConnectionTestPayload(BaseModel):
    account_id: Optional[int] = None
    host: str = Field(..., min_length=1)
    port: int = Field(default=587, ge=1, le=65535)
    encryption: str = Field(default="STARTTLS")
    username: str = ""
    password: str = ""


# ==================== HTML PAGE ROUTES ====================
@app.get("/login", response_class=HTMLResponse)
async def serve_login(request: Request):
    if get_current_user(request):
        return RedirectResponse(url="/accounts", status_code=302)
    needs_setup = db.count_users() == 0
    return templates.TemplateResponse(
        request,
        "login.html",
        {"needs_setup": needs_setup},
    )


@app.get("/", response_class=HTMLResponse)
@app.get("/accounts", response_class=HTMLResponse)
@app.get("/send", response_class=HTMLResponse)
@app.get("/logs", response_class=HTMLResponse)
async def serve_ui(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    path = request.url.path.strip("/")
    initial_tab = path if path in ("accounts", "send", "logs") else "accounts"
    return templates.TemplateResponse(
        request,
        "index.html",
        {"initial_tab": initial_tab, "current_username": user["username"]},
    )


# ==================== AUTH API ROUTES ====================
@app.get("/api/auth/status")
async def api_auth_status(request: Request):
    user = get_current_user(request)
    return {
        "authenticated": user is not None,
        "username": user["username"] if user else None,
        "needs_setup": db.count_users() == 0,
    }


@app.post("/api/auth/setup")
async def api_auth_setup(payload: SetupAdminPayload, response: Response):
    if db.count_users() > 0:
        raise HTTPException(status_code=403, detail="系統已完成初始化設定，請直接登入")

    username = payload.username.strip()
    if len(username) < 2:
        raise HTTPException(status_code=400, detail="管理員帳號至少需 2 個字元")

    pwd_hash = hash_password(payload.password)
    created = db.create_user(username, pwd_hash)
    token = create_session_token(created["id"], created["username"], pwd_version_tag(pwd_hash))
    _set_auth_cookie(response, token)
    return {"ok": True, "username": created["username"]}


@app.post("/api/auth/login")
async def api_auth_login(payload: LoginPayload, response: Response):
    if db.count_users() == 0:
        raise HTTPException(status_code=400, detail="系統尚未建立管理員帳號，請先完成首次設定")

    user = db.get_user_by_username(payload.username)
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="帳號或密碼錯誤")

    token = create_session_token(
        user["id"], user["username"], pwd_version_tag(user["password_hash"])
    )
    _set_auth_cookie(response, token)
    return {"ok": True, "username": user["username"]}


@app.post("/api/auth/logout")
async def api_auth_logout(response: Response):
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


@app.post("/api/auth/change-password")
async def api_change_password(
    payload: ChangePasswordPayload,
    response: Response,
    current_user: Dict[str, Any] = Depends(require_auth),
):
    user_record = db.get_user_by_id(current_user["id"])
    if not user_record or not verify_password(
        payload.current_password, user_record["password_hash"]
    ):
        raise HTTPException(status_code=400, detail="目前密碼輸入不正確")

    new_hash = hash_password(payload.new_password)
    db.update_user_password(current_user["id"], new_hash)
    new_token = create_session_token(
        current_user["id"], current_user["username"], pwd_version_tag(new_hash)
    )
    _set_auth_cookie(response, new_token)
    return {"ok": True}


# ==================== PROTECTED SMTP & SEND ROUTES ====================
@app.get("/api/aws-regions")
async def get_aws_regions(_user: Dict[str, Any] = Depends(require_auth)):
    return {"regions": AWS_SES_REGIONS}


@app.get("/api/accounts")
async def api_list_accounts(_user: Dict[str, Any] = Depends(require_auth)):
    return {"accounts": db.list_accounts()}


@app.post("/api/accounts")
async def api_create_account(
    payload: AccountCreatePayload,
    _user: Dict[str, Any] = Depends(require_auth),
):
    created = db.create_account(payload.model_dump())
    return {"account": created}


@app.put("/api/accounts/{account_id}")
async def api_update_account(
    account_id: int,
    payload: AccountUpdatePayload,
    _user: Dict[str, Any] = Depends(require_auth),
):
    updated = db.update_account(account_id, payload.model_dump())
    if not updated:
        raise HTTPException(status_code=404, detail="找不到該 SMTP 帳號")
    return {"account": updated}


@app.delete("/api/accounts/{account_id}")
async def api_delete_account(
    account_id: int,
    _user: Dict[str, Any] = Depends(require_auth),
):
    ok = db.delete_account(account_id)
    if not ok:
        raise HTTPException(status_code=404, detail="找不到該 SMTP 帳號")
    return {"deleted": True}


@app.post("/api/accounts/test-raw")
async def api_test_raw_connection(
    payload: RawConnectionTestPayload,
    _user: Dict[str, Any] = Depends(require_auth),
):
    pwd = payload.password
    if not pwd and payload.account_id:
        existing = db.get_account(payload.account_id, include_password=True)
        if existing:
            pwd = existing["password"]

    result = verify_smtp_connection(
        host=payload.host.strip(),
        port=payload.port,
        encryption=payload.encryption.strip().upper(),
        username=payload.username.strip(),
        password=pwd,
    )
    if payload.account_id:
        db.update_account_test_status(
            payload.account_id,
            "SUCCESS" if result["success"] else "FAILED",
            result["message"],
        )
    return result


@app.post("/api/accounts/{account_id}/test")
async def api_test_saved_account(
    account_id: int,
    _user: Dict[str, Any] = Depends(require_auth),
):
    account = db.get_account(account_id, include_password=True)
    if not account:
        raise HTTPException(status_code=404, detail="找不到該 SMTP 帳號")

    result = verify_smtp_connection(
        host=account["host"],
        port=int(account["port"]),
        encryption=account["encryption"],
        username=account["username"],
        password=account["password"],
    )
    db.update_account_test_status(
        account_id,
        "SUCCESS" if result["success"] else "FAILED",
        result["message"],
    )
    return {
        **result,
        "account": db.get_account(account_id, include_password=False),
    }


@app.post("/api/send")
async def api_send_test_email(
    _user: Dict[str, Any] = Depends(require_auth),
    account_id: int = Form(...),
    to_addrs: str = Form(...),
    subject: str = Form(...),
    content_mode: str = Form("html"),
    body_text: str = Form(""),
    body_html: str = Form(""),
    from_email: str = Form(""),
    from_name: str = Form(""),
    cc_addrs: str = Form(""),
    bcc_addrs: str = Form(""),
    reply_to: str = Form(""),
    config_set: str = Form(""),
    message_tags: str = Form(""),
    files: List[UploadFile] = File(default=[]),
):
    account = db.get_account(account_id, include_password=True)
    if not account:
        raise HTTPException(status_code=404, detail="請選擇有效的 SMTP 帳號")

    to_list = parse_email_list(to_addrs)
    cc_list = parse_email_list(cc_addrs)
    bcc_list = parse_email_list(bcc_addrs)
    if not to_list:
        raise HTTPException(status_code=400, detail="請至少填寫一個收件者信箱 (To)")

    attachments = []
    for upload in files:
        if upload.filename:
            content = await upload.read()
            attachments.append({"filename": upload.filename, "content": content})

    result = send_test_email(
        account=account,
        to_addrs=to_list,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        content_mode=content_mode,
        from_email_override=from_email,
        from_name_override=from_name,
        cc_addrs=cc_list,
        bcc_addrs=bcc_list,
        reply_to=reply_to,
        config_set=config_set,
        message_tags=message_tags,
        attachments=attachments,
    )

    log_entry = db.create_send_log(
        {
            "account_id": account["id"],
            "account_name": account["name"],
            "smtp_host": f"{account['host']}:{account['port']} ({account['encryption']})",
            "from_addr": result.get("from_addr") or from_email or account["from_email"],
            "to_addrs": ", ".join(to_list),
            "cc_addrs": ", ".join(cc_list),
            "bcc_addrs": ", ".join(bcc_list),
            "subject": subject,
            "status": "SUCCESS" if result["success"] else "FAILED",
            "ses_message_id": result.get("ses_message_id", ""),
            "duration_ms": result.get("duration_ms", 0),
            "error_message": result.get("error_message", ""),
            "diagnosis_hint": result.get("diagnosis_hint", ""),
            "smtp_log": result.get("smtp_log", ""),
        }
    )

    return {
        **result,
        "log": log_entry,
    }


@app.get("/api/logs")
async def api_list_logs(
    limit: int = 50,
    _user: Dict[str, Any] = Depends(require_auth),
):
    return {"logs": db.list_send_logs(limit=min(max(limit, 1), 200))}


@app.delete("/api/logs")
async def api_clear_logs(_user: Dict[str, Any] = Depends(require_auth)):
    deleted_count = db.clear_send_logs()
    return {"deleted_count": deleted_count}
