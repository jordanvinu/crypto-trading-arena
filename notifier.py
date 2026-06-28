import urllib.request
import urllib.parse
import json
import config

class TelegramNotifier:
    def __init__(self):
        self.token = config.TELEGRAM_BOT_TOKEN
        self.chat_id = config.TELEGRAM_CHAT_ID
        self.enabled = config.has_telegram_config()
        
        if not self.enabled:
            print("[Notifier] Telegram not configured. Alerts will only be logged locally.")

    def send_message(self, text: str) -> bool:
        """Sends a message to the configured Telegram chat."""
        if not self.enabled:
            print(f"[Notifier - Simulated] {text}")
            return False

        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "Markdown"
        }
        
        headers = {
            "Content-Type": "application/json"
        }
        
        try:
            req = urllib.request.Request(
                url, 
                data=json.dumps(payload).encode('utf-8'), 
                headers=headers, 
                method='POST'
            )
            # Use urllib instead of requests to avoid external dependencies for simple calls
            with urllib.request.urlopen(req, timeout=10) as response:
                res_data = response.read().decode('utf-8')
                res_json = json.loads(res_data)
                return res_json.get("ok", False)
        except Exception as e:
            print(f"[Notifier - ERROR] Failed to send Telegram alert: {e}")
            return False

# Singleton instance
notifier = TelegramNotifier()

if __name__ == "__main__":
    # Test message
    import sys
    test_msg = "🔔 *Trading Bot Alert*\nThis is a test notification from your Antigravity Multi-Strategy Arena!"
    print("Sending test message...")
    success = notifier.send_message(test_msg)
    if success:
        print("Test message sent successfully!")
        sys.exit(0)
    else:
        print("Failed to send test message. Check your .env settings.")
        sys.exit(1)
