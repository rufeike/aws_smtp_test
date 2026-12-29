import argparse
import uvicorn


def main():
    parser = argparse.ArgumentParser(description="AWS SES / SMTP 測試與帳號管理系統")
    parser.add_argument("--host", default="127.0.0.1", help="監聽位址 (預設: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="監聽埠號 (預設: 8000)")
    parser.add_argument("--reload", action="store_true", help="開發模式自動重載")
    args = parser.parse_args()

    print(f"啟動 AWS SMTP 測試管理平台: http://{args.host}:{args.port}")
    print(f"  - SMTP 帳號管理頁: http://{args.host}:{args.port}/accounts")
    print(f"  - 測試郵件發送頁: http://{args.host}:{args.port}/send")
    print(f"  - 發送歷史記錄頁: http://{args.host}:{args.port}/logs")
    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
