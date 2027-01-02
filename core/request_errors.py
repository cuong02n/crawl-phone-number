"""Safe, actionable diagnostics shared by the proxy check and job workers."""
import re
import requests


class ProxyConfigError(ValueError):
    pass


class SessionSetupError(RuntimeError):
    """Public session diagnostic. Never include headers, tokens or redirect URLs."""


class CarrierLimitError(SessionSetupError):
    """Safe public diagnostic when the carrier limits the search session."""


def describe_error(exc: Exception) -> str:
    if isinstance(exc, CarrierLimitError):
        return f"RATE_LIMIT · {exc}"
    if isinstance(exc, SessionSetupError):
        return f"SESSION · {exc}"
    if isinstance(exc, ProxyConfigError):
        return str(exc)
    text = str(exc).lower()
    status = getattr(getattr(exc, "response", None), "status_code", None)
    match = re.match(r"http (\d{3})", text)
    if match:
        status = int(match[1])
    if "419 persists" in text:
        status = 419
    if status == 407 or "407 proxy" in text or "tunnel connection failed: 407" in text or "err_invalid_auth_credentials" in text:
        return "HTTP 407 · Proxy từ chối xác thực. Kiểm tra tài khoản, mật khẩu và quyền sử dụng proxy."
    if status:
        hint = {401: "Kiểm tra token hoặc phiên đăng nhập.", 403: "Máy chủ từ chối truy cập. Kiểm tra quyền truy cập.",
                419: "Phiên đã hết hạn. Lấy lại cookie và CSRF.", 429: "Quá nhiều yêu cầu. Dừng và thử lại sau."}
        return f"HTTP {status} · " + hint.get(status, "Máy chủ trả lỗi. Kiểm tra dịch vụ đích.")
    if isinstance(exc, requests.exceptions.SSLError) or "err_cert_" in text:
        return "TLS · Không xác minh được kết nối bảo mật. Kiểm tra chứng chỉ và đồng hồ máy."
    if any(k in text for k in ("getaddrinfo failed", "nameresolutionerror", "err_name_not_resolved", "name or service not known")):
        return "DNS · Không phân giải được tên máy chủ. Kiểm tra địa chỉ proxy hoặc DNS của backend."
    if "cookie(s)" in text:
        return "SESSION · Không nhận được cookie đúng hạn. Kiểm tra trang đăng nhập và tạo lại phiên."
    if "err_connection_reset" in text or "econnreset" in text:
        return "RESET · Kết nối bị ngắt. Kiểm tra mạng hoặc proxy trước khi thử lại."
    if isinstance(exc, (requests.Timeout, TimeoutError)) or "timed out" in text or "timeout" in text:
        return "TIMEOUT · Hết thời gian chờ. Kiểm tra kết nối mạng và phản hồi của dịch vụ."
    if isinstance(exc, requests.exceptions.ProxyError) or "err_proxy" in text or "err_tunnel" in text:
        return "PROXY_CONNECT · Không kết nối được proxy. Kiểm tra host, cổng và trạng thái dịch vụ."
    if isinstance(exc, requests.ConnectionError):
        return "CONNECTION · Không kết nối được máy chủ. Kiểm tra mạng và dịch vụ đích."
    if "ec=1 " in text:
        return "RATE_LIMIT · Nhà mạng giới hạn tần suất. Dừng và thử lại sau."
    if "incomplete vnpt" in text:
        return "INCOMPLETE · VNPT trả thiếu hoặc lệch số lượng. Kiểm tra rồi thử lại."
    if "empty response" in text:
        return "EMPTY · Nhà mạng trả nội dung rỗng."
    if "non-json" in text or isinstance(exc, requests.exceptions.JSONDecodeError):
        return "INVALID_JSON · Phản hồi không phải JSON. Kiểm tra phiên và dịch vụ nhà mạng."
    code = re.match(r"errorcode=(-?\d+)", text)
    if code:
        return f"API · Nhà mạng trả mã lỗi {code[1]}. Kiểm tra tham số và phiên."
    if "proxy chưa" in text:
        return "PROXY_MISSING · Chưa cấu hình proxy. Mở Settings và lưu host:port."
    if "executable doesn" in text:
        return "BROWSER · Thiếu Chromium. Chạy python -m playwright install chromium trên backend."
    return f"{type(exc).__name__} · Yêu cầu thất bại. Kiểm tra định dạng phản hồi và cấu hình dịch vụ."
