#!/usr/bin/env python3
"""
Antigravity Chat API Server
Serves the dashboard on port 80 and provides a /chat POST endpoint
for the AI chat widget on the website. Includes session-based authentication.
"""
import json
import uuid
import time
import hashlib
import requests
import config
from http.server import HTTPServer, SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from http.cookies import SimpleCookie

BASE_DIR = Path(__file__).resolve().parent

# Session store: {token: {"expires": timestamp, "user": username}}
_sessions = {}
SESSION_MAX_AGE = 86400  # 24 hours

# Public paths that don't require authentication
PUBLIC_PATHS = {"/login.html", "/login", "/favicon.ico"}


def _create_session(username: str) -> str:
    """Create a new session token for the given user."""
    token = uuid.uuid4().hex
    _sessions[token] = {"expires": time.time() + SESSION_MAX_AGE, "user": username}
    # Garbage-collect expired sessions
    now = time.time()
    expired = [k for k, v in _sessions.items() if v["expires"] < now]
    for k in expired:
        del _sessions[k]
    return token


def _validate_session(cookie_header: str) -> bool:
    """Check if request has a valid session cookie."""
    if not cookie_header:
        return False
    try:
        cookie = SimpleCookie()
        cookie.load(cookie_header)
        if "session" not in cookie:
            return False
        token = cookie["session"].value
        session = _sessions.get(token)
        if session and session["expires"] > time.time():
            return True
    except Exception:
        pass
    return False


def _authenticate(username: str, password: str, invite_code: str) -> str:
    """Validate credentials. Returns session token or empty string."""
    # Check admin credentials
    if username and password:
        if username == config.DASHBOARD_USERNAME and password == config.DASHBOARD_PASSWORD:
            return _create_session(username)
        # Check guest credentials
        elif username == config.GUEST_USERNAME and password == config.GUEST_PASSWORD:
            return _create_session(f"guest_{username}")
    
    # Check invite code
    if invite_code and config.INVITE_CODE:
        if invite_code.strip() == config.INVITE_CODE.strip():
            return _create_session(f"invited_{invite_code[:8]}")
    
    return ""


# ============================================================
# AI Query Logic (Ollama → Gemini → OpenRouter fallback chain)
# ============================================================
GEMINI_MODEL = "gemini-2.0-flash-lite"
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def query_ollama(system_prompt: str, user_prompt: str) -> str:
    """Try local Ollama instance first."""
    try:
        url = f"{config.OLLAMA_BASE_URL}/api/chat"
        payload = {
            "model": config.OLLAMA_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "stream": False
        }
        res = requests.post(url, json=payload, timeout=30)
        if res.status_code == 200:
            data = res.json()
            return data.get("message", {}).get("content", "")
    except requests.exceptions.ConnectionError:
        pass  # Ollama not running, fall through silently
    except Exception as e:
        print(f"[ChatAPI] Ollama error: {e}")
    return ""


def query_ai(user_prompt: str, persona: str = "System") -> str:
    """Call AI with persona context. Fallback chain: Ollama → Gemini → OpenRouter."""
    portfolio_summary = "No portfolio data available yet."
    if config.DASHBOARD_DATA_FILE.exists():
        try:
            with open(config.DASHBOARD_DATA_FILE, "r") as f:
                d = json.load(f)
                portfolio_summary = (
                    f"Total Balance: ${d['total_balance_now']:.2f}, "
                    f"Return: {d['combined_return_pct']:.2f}%, "
                    f"Start: ${d['total_balance_start']:.2f}"
                )
        except: pass

    personas = {
        "Alice": "You are Alice, a Conservative AI crypto trader. You prioritize capital preservation and steady growth. You are cautious, measured, and always consider downside risk first.",
        "Bob": "You are Bob, a Moderate AI crypto trader. You balance risk and reward thoughtfully. You look for solid setups with good risk/reward ratios.",
        "Charlie": "You are Charlie, a Degen AI crypto trader. You love high risk, leverage, and meme coins. You speak with crypto slang and degen energy. You're fun, bold, and unafraid of volatility.",
        "System": "You are the Antigravity System Manager, overseeing a portfolio of 15 trading bots across Crypto, Stocks, Meme coins, Arbitrage, and Autonomous AI arenas."
    }
    role = personas.get(persona, personas["System"])
    
    system_prompt = f"""{role}
You are chatting with your owner via the Antigravity dashboard website.
Current Portfolio: {portfolio_summary}
Keep responses concise, insightful and formatted with markdown where appropriate. Don't hallucinate trading data."""

    # 1. Try Ollama (local, free, no rate limits)
    reply = query_ollama(system_prompt, user_prompt)
    if reply:
        return reply

    # 2. Try Gemini API
    if config.GEMINI_API_KEY:
        url = f"{GEMINI_BASE}/{GEMINI_MODEL}:generateContent?key={config.GEMINI_API_KEY}"
        payload = {
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "generationConfig": {"maxOutputTokens": 512}
        }
        try:
            res = requests.post(url, json=payload, timeout=25)
            data = res.json()
            if "candidates" in data:
                return data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception:
            pass

    # 3. Fallback to OpenRouter with valid free models
    if config.OPENROUTER_API_KEY:
        free_models = [
            "google/gemma-4-31b-it:free",
            "meta-llama/llama-3.3-70b-instruct:free",
            "qwen/qwen3-coder:free",
            "deepseek/deepseek-r1:free"
        ]
        last_error = None
        for model in free_models:
            try:
                res = requests.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers={"Authorization": f"Bearer {config.OPENROUTER_API_KEY}"},
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt}
                        ]
                    },
                    timeout=15
                )
                data = res.json()
                if "choices" in data:
                    return data["choices"][0]["message"]["content"]
                else:
                    last_error = data
                    continue
            except Exception as e:
                last_error = str(e)
                continue
                
        return f"⚠️ AI temporarily unavailable. All providers are rate-limited. Try again in a minute."
            
    return "⚠️ No AI provider configured. Please check your .env file."


class ArenaDashboardHandler(SimpleHTTPRequestHandler):
    """Serves static files + handles /chat and /login POST endpoints."""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def end_headers(self):
        if self.path.split("?")[0].endswith('.json'):
            self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate')
            self.send_header('Pragma', 'no-cache')
            self.send_header('Expires', '0')
        super().end_headers()

    def translate_path(self, path):
        base_path = super().translate_path(path)
        
        # If accessing /data/, /login.html, /favicon.ico, serve from BASE_DIR
        clean_path = path.split("?")[0]
        if clean_path.startswith("/data/") or clean_path == "/login.html" or clean_path == "/favicon.ico":
            return base_path
            
        # All other paths (/, /assets/..., /index.html) serve from frontend/dist
        dist_dir = str(BASE_DIR / "frontend" / "dist")
        if base_path.startswith(str(BASE_DIR)):
            return base_path.replace(str(BASE_DIR), dist_dir, 1)
        return base_path

    def do_GET(self):
        # SECURITY BLOCK: Prevent serving sensitive files
        if self.path.endswith(".env") or self.path.endswith(".py") or ".git" in self.path or ".jsonl" in self.path:
            self.send_error(403, "Forbidden")
            return
        
        # Parse path without query string
        clean_path = self.path.split("?")[0]
        
        # Allow public paths without auth
        if clean_path in PUBLIC_PATHS:
            super().do_GET()
            return
        
        # Allow Tailwind CDN and font CSS (loaded by login page)
        if clean_path.endswith(".css") or clean_path.endswith(".woff2") or clean_path.endswith(".woff"):
            super().do_GET()
            return
        
        # Check authentication for everything else
        cookie_header = self.headers.get("Cookie", "")
        if not _validate_session(cookie_header):
            # Redirect to login page
            self.send_response(302)
            self.send_header("Location", "/login.html")
            self.end_headers()
            return
        
        # Serve root as dashboard
        if clean_path == "/":
            self.path = "/index.html"
        
        super().do_GET()

    def do_POST(self):
        if self.path == "/login":
            self._handle_login()
        elif self.path == "/chat":
            # Check auth for chat endpoint too
            cookie_header = self.headers.get("Cookie", "")
            if not _validate_session(cookie_header):
                self._json_response(401, {"error": "Unauthorized"})
                return
            self._handle_chat()
        else:
            self.send_error(404, "Not Found")

    def _handle_login(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body)
            
            username = data.get("username", "").strip()
            password = data.get("password", "").strip()
            invite_code = data.get("invite_code", "").strip()
            
            token = _authenticate(username, password, invite_code)
            
            if token:
                self._json_response(200, {"session": token, "message": "Login successful"})
            else:
                self._json_response(401, {"error": "Invalid credentials or invite code"})
                
        except Exception as e:
            self._json_response(500, {"error": str(e)})

    def _handle_chat(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body)
            
            message = data.get("message", "").strip()
            persona = data.get("persona", "System")
            
            if not message:
                self._json_response(400, {"error": "Empty message"})
                return
            
            print(f"[ChatAPI] {persona}: {message[:60]}...")
            reply = query_ai(message, persona)
            self._json_response(200, {"reply": reply, "persona": persona})
            
        except Exception as e:
            self._json_response(500, {"error": str(e)})

    def _json_response(self, code: int, body: dict):
        resp = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(resp)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(resp)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def log_message(self, format, *args):
        # Suppress noisy GET logs for dashboard data polling
        try:
            if args and isinstance(args[0], str) and "/data/dashboard_data.json" in args[0]:
                return
        except:
            pass
        super().log_message(format, *args)


if __name__ == "__main__":
    port = 80
    print(f"[ArenaDashboard] Serving at http://0.0.0.0:{port}")
    print(f"[ArenaDashboard] Chat API ready at http://0.0.0.0:{port}/chat")
    print(f"[ArenaDashboard] Login required. Username: {config.DASHBOARD_USERNAME}")
    server = ThreadingHTTPServer(("0.0.0.0", port), ArenaDashboardHandler)
    server.serve_forever()
