import requests

url1 = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash-lite:generateContent?key=REDACTED"
url2 = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key=REDACTED"

payload = {
    "contents": [{"role": "user", "parts": [{"text": "Hello"}]}],
    "generationConfig": {"maxOutputTokens": 10}
}

try:
    r1 = requests.post(url1, json=payload, timeout=10)
    print("URL1 (lite):", r1.status_code, r1.text[:200])
except Exception as e: print("URL1 failed", e)

try:
    r2 = requests.post(url2, json=payload, timeout=10)
    print("URL2 (flash):", r2.status_code, r2.text[:200])
except Exception as e: print("URL2 failed", e)
