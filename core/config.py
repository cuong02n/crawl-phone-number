import json
import os
import re
from urllib.parse import quote

from .request_errors import ProxyConfigError

VIETTEL_PAGE_SIZE = 45

ROOT_DIR = os.path.dirname(os.path.dirname(__file__))
CONFIG_PATH = os.path.join(ROOT_DIR, "config.json")


def load_config() -> dict:
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r") as f:
            return json.load(f)
    return {"proxy_dns": "", "username": "", "password": "", "proxy_mode": "sticky"}


def save_config(data: dict):
    with open(CONFIG_PATH, "w") as f:
        json.dump(data, f, indent=2)


def build_proxies(config: dict, session_id: str | None = None) -> dict:
    proxy_dns = config.get("proxy_dns", "").strip()
    if not proxy_dns:
        raise ProxyConfigError("PROXY_MISSING · Chưa cấu hình proxy. Mở Settings và lưu host:port.")
    match = re.fullmatch(r"([a-zA-Z0-9.-]+|\[[0-9a-fA-F:]+\]):([0-9]{1,5})", proxy_dns)
    if not match or not 1 <= int(match[2]) <= 65535:
        raise ProxyConfigError("PROXY_ADDRESS · Nhập host:port với cổng 1–65535, không kèm http://.")
    username = config.get("username", "").strip()
    password = config.get("password", "").strip()
    if password and not username:
        raise ProxyConfigError("PROXY_USER · Đã nhập mật khẩu nhưng thiếu tên đăng nhập proxy.")
    if username and session_id:
        username = f"{username}-session-{session_id}"
    url = f"http://{quote(username, safe='')}:{quote(password, safe='')}@{proxy_dns}" if username else f"http://{proxy_dns}"
    return {"http": url, "https": url}
