import json
import os
import re
import urllib.request
import urllib.error

def _load_env():
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

def normalize_indian_mobile(value):
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 10 and digits[0] in "6789":
        return "+91" + digits
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return "+" + digits
    if len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
        return "+91" + digits[1:]
    return None

def textbee_status():
    _load_env()
    return {
        "configured": bool(
            os.getenv("TEXTBEE_API_KEY") and
            os.getenv("TEXTBEE_DEVICE_ID")
        ),
        "provider": "TextBee",
    }

def chatwoot_status():
    _load_env()
    required = [
        "CHATWOOT_BASE_URL",
        "CHATWOOT_API_TOKEN",
        "CHATWOOT_ACCOUNT_ID",
        "CHATWOOT_INBOX_ID",
    ]
    return {
        "configured": all(os.getenv(k) for k in required),
        "provider": "Chatwoot",
    }

def send_textbee_sms(phone, message, consent=False, confirm_send=False):
    _load_env()

    if not confirm_send:
        raise ValueError("SMS blocked: explicit send confirmation required.")
    if not consent:
        raise ValueError("SMS blocked: recipient SMS consent is required.")

    normalized = normalize_indian_mobile(phone)
    if not normalized:
        raise ValueError("Invalid Indian mobile number.")

    if not message or not str(message).strip():
        raise ValueError("Message cannot be empty.")

    api_key = os.getenv("TEXTBEE_API_KEY")
    device_id = os.getenv("TEXTBEE_DEVICE_ID")
    api_url = os.getenv(
        "TEXTBEE_API_URL",
        "https://api.textbee.dev/api/v1/gateway/send-sms"
    )

    if not api_key or not device_id:
        raise RuntimeError("TextBee is not configured.")

    payload = {
        "recipients": [normalized],
        "message": str(message).strip(),
        "deviceId": device_id,
    }
    request = urllib.request.Request(
        api_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            body = response.read().decode("utf-8", errors="replace")
            return {
                "success": 200 <= response.status < 300,
                "status_code": response.status,
                "response": body[:2000],
                "phone": normalized,
            }
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return {
            "success": False,
            "status_code": exc.code,
            "response": body[:2000],
            "phone": normalized,
        }
