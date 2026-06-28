import requests

try:
    r = requests.get('http://37.27.90.154/.env', timeout=5)
    print(f"Status: {r.status_code}")
    print(f"Body: {r.text[:100]}")
except Exception as e:
    print(f"Error: {e}")
