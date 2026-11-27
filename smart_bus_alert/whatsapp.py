import os
import requests


def send_whatsapp_text(phone_number, message):
    """
    Send an individual WhatsApp message using the official Cloud API.

    The phone number must be in international format, digits only
    (for example: 919876543210). A business-initiated message outside
    the customer-service window generally requires an approved template.
    """
    token = os.getenv("WHATSAPP_TOKEN")
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    version = os.getenv("WHATSAPP_API_VERSION", "v22.0")

    if not token or not phone_number_id:
        return {
            "success": False,
            "message_id": None,
            "error": "WhatsApp API is not configured. No message was sent."
        }

    phone = "".join(ch for ch in (phone_number or "") if ch.isdigit())
    if not phone:
        return {
            "success": False,
            "message_id": None,
            "error": "Student has no valid registered phone number."
        }

    url = f"https://graph.facebook.com/{version}/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": phone,
        "type": "text",
        "text": {"preview_url": False, "body": message}
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=20)
        data = response.json()
        if response.ok and data.get("messages"):
            return {
                "success": True,
                "message_id": data["messages"][0].get("id"),
                "error": None
            }
        return {
            "success": False,
            "message_id": None,
            "error": data.get("error", {}).get("message", "WhatsApp API rejected the request.")
        }
    except requests.RequestException as exc:
        return {"success": False, "message_id": None, "error": str(exc)}
