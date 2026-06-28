import asyncio
import json
import requests
import xml.etree.ElementTree as ET
from pathlib import Path
import traceback
import config

class IntelligenceBus:
    def __init__(self):
        self.feed_file = config.DATA_DIR / "intel_feed.json"
        self.data = {
            "btc_dominance": "Unknown",
            "global_market_cap": "Unknown",
            "news_headlines": [],
            "fear_and_greed": "Unknown"
        }

    async def start(self):
        """Runs continuously in the background fetching macro data every 60s."""
        print("[IntelBus] Starting 24/7 Macro Intelligence Feeds...")
        while True:
            try:
                # Use to_thread to avoid blocking the main async loop with requests
                await asyncio.to_thread(self._fetch_coingecko)
                await asyncio.to_thread(self._fetch_cointelegraph)
                await asyncio.to_thread(self._fetch_fear_and_greed)
                
                # Write to disk so other processes can read it easily
                with open(self.feed_file, "w") as f:
                    json.dump(self.data, f)
            except Exception as e:
                print(f"[IntelBus] Error in refresh loop: {e}")
                
            await asyncio.sleep(60)

    def _fetch_coingecko(self):
        try:
            r = requests.get("https://api.coingecko.com/api/v3/global", timeout=10)
            if r.status_code == 200:
                d = r.json().get("data", {})
                btc_dom = d.get("market_cap_percentage", {}).get("btc", 0)
                total_mcap = d.get("total_market_cap", {}).get("usd", 0)
                
                self.data["btc_dominance"] = f"{btc_dom:.2f}%"
                self.data["global_market_cap"] = f"${total_mcap / 1_000_000_000_000:.2f} Trillion"
        except Exception as e:
            print(f"[IntelBus] CoinGecko fetch failed: {e}")

    def _fetch_cointelegraph(self):
        try:
            r = requests.get("https://cointelegraph.com/rss", timeout=10)
            if r.status_code == 200:
                root = ET.fromstring(r.content)
                headlines = []
                for item in root.findall(".//item")[:5]: # Top 5
                    title = item.find("title")
                    if title is not None:
                        headlines.append(title.text)
                self.data["news_headlines"] = headlines
        except Exception as e:
            print(f"[IntelBus] Cointelegraph fetch failed: {e}")

    def _fetch_fear_and_greed(self):
        try:
            r = requests.get("https://api.alternative.me/fng/?limit=1", timeout=10)
            if r.status_code == 200:
                d = r.json().get("data", [])
                if d:
                    self.data["fear_and_greed"] = f"{d[0]['value_classification']} ({d[0]['value']}/100)"
        except Exception as e:
            print(f"[IntelBus] Fear and Greed fetch failed: {e}")

# Global singleton instance
bus = IntelligenceBus()
