import asyncio
import json
import requests
from datetime import datetime, timezone
from pathlib import Path
import config

class EventSentinel:
    HIGH_IMPACT_KEYWORDS = ["Fed", "FOMC", "CPI", "NFP", "Interest Rate", "Powell", "ECB", "Bank Holiday"]
    
    def __init__(self):
        self.status_file = config.DATA_DIR / "macro_status.json"
        self.status = {"freeze": False, "message": "CLEAR"}

    async def start(self):
        """Runs in the background, checking the calendar every 15 minutes."""
        print("[EventSentinel] Starting Macro Event Monitor...")
        while True:
            try:
                await asyncio.to_thread(self._check_events)
                
                with open(self.status_file, "w") as f:
                    json.dump(self.status, f)
            except Exception as e:
                print(f"[EventSentinel] Error checking events: {e}")
                
            await asyncio.sleep(900) # Check every 15 mins

    def _check_events(self):
        try:
            r = requests.get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", timeout=10)
            if r.status_code == 200:
                events = r.json()
                freeze = False
                msg = "CLEAR"
                
                for event in events:
                    impact = event.get("impact", "")
                    title = event.get("title", "")
                    date_str = event.get("date", "")
                    
                    if impact == "High" and any(k.lower() in title.lower() for k in self.HIGH_IMPACT_KEYWORDS):
                        # Parse date: 2026-06-25T14:30:00-04:00
                        try:
                            event_time = datetime.fromisoformat(date_str).astimezone(timezone.utc)
                            now = datetime.now(timezone.utc)
                            minutes_until = (event_time - now).total_seconds() / 60
                            
                            if -30 < minutes_until < 120:
                                freeze = True
                                msg = f"MACRO FREEZE: '{title}' in {int(minutes_until)} minutes. Go flat."
                                break
                        except ValueError:
                            pass
                            
                self.status = {"freeze": freeze, "message": msg}
        except Exception as e:
            # If the calendar API is unreachable, do NOT leave a stale freeze active.
            # Default to CLEAR so bots aren't locked out indefinitely.
            self.status = {"freeze": False, "message": f"CLEAR - Calendar API Offline: {e}"}
            print(f"[EventSentinel] Fetch failed: {e}")

# Global singleton
sentinel = EventSentinel()
