import os
import sys
import pandas as pd
import numpy as np
from pathlib import Path

# Graceful fallback: if torch isn't installed, SubCortex returns neutral predictions
try:
    import torch
    import torch.nn as nn
    import torch.optim as optim
    TORCH_AVAILABLE = True
except ImportError:
    print("[pytorch_brain] WARNING: torch not installed. SubCortex will return neutral predictions.", file=sys.stderr)
    TORCH_AVAILABLE = False


# The Lizard Brain: A lightweight PyTorch LSTM for market pattern recognition.
# Designed to run locally on a $4 Hetzner server with ~200MB RAM footprint.

if TORCH_AVAILABLE:
    class MarketLSTM(nn.Module):
        def __init__(self, input_size=5, hidden_size=64, num_layers=2, output_size=3):
            """
            input_size: 5 (Open, High, Low, Close, Volume)
            output_size: 3 (0=Down, 1=Flat, 2=Up)
            """
            super(MarketLSTM, self).__init__()
            self.hidden_size = hidden_size
            self.num_layers = num_layers
            self.lstm = nn.LSTM(input_size, hidden_size, num_layers, batch_first=True, dropout=0.1)
            self.fc = nn.Linear(hidden_size, output_size)
            
        def forward(self, x):
            h0 = torch.zeros(self.num_layers, x.size(0), self.hidden_size).to(x.device)
            c0 = torch.zeros(self.num_layers, x.size(0), self.hidden_size).to(x.device)
            out, _ = self.lstm(x, (h0, c0))
            out = self.fc(out[:, -1, :])
            return out

    class SubCortex:
        def __init__(self, asset_name: str, base_dir: Path):
            self.asset_name = asset_name
            self.model_path = base_dir / "data" / f"lstm_{asset_name.replace('/', '_')}.pt"
            self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
            self.model = MarketLSTM().to(self.device)
            self.optimizer = optim.Adam(self.model.parameters(), lr=0.001)
            self.criterion = nn.CrossEntropyLoss()
            self._load_model()
            
        def _load_model(self):
            if self.model_path.exists():
                try:
                    self.model.load_state_dict(torch.load(self.model_path, map_location=self.device, weights_only=True))
                    self.model.eval()
                    print(f"[PyTorch] Loaded existing LSTM memory for {self.asset_name}")
                except Exception as e:
                    print(f"[PyTorch] Error loading model: {e}")
            else:
                print(f"[PyTorch] Created new, empty LSTM brain for {self.asset_name}")
                
        def _save_model(self):
            self.model_path.parent.mkdir(parents=True, exist_ok=True)
            torch.save(self.model.state_dict(), self.model_path)
            
        def predict(self, recent_candles: list) -> dict:
            if len(recent_candles) < 10:
                return {"prediction": "INSUFFICIENT_DATA", "confidence": 0.0}
            self.model.eval()
            df = pd.DataFrame(recent_candles, columns=['open', 'high', 'low', 'close', 'volume'])
            features = df.pct_change().dropna()
            if len(features) == 0:
                return {"prediction": "FLAT", "confidence": 1.0}
            tensor_data = torch.FloatTensor(features.values).unsqueeze(0).to(self.device)
            with torch.no_grad():
                outputs = self.model(tensor_data)
                probabilities = torch.softmax(outputs, dim=1).squeeze().tolist()
            classes = ["DOWN", "FLAT", "UP"]
            pred_idx = int(np.argmax(probabilities))
            return {
                "prediction": classes[pred_idx],
                "confidence": probabilities[pred_idx],
                "raw_probs": {"DOWN": probabilities[0], "FLAT": probabilities[1], "UP": probabilities[2]}
            }
            
        def train_midnight_batch(self, historical_data: list, labels: list):
            if not historical_data or len(historical_data) != len(labels):
                return
            self.model.train()
            inputs = torch.FloatTensor(historical_data).to(self.device)
            targets = torch.LongTensor(labels).to(self.device)
            outputs = self.model(inputs)
            loss = self.criterion(outputs, targets)
            self.optimizer.zero_grad()
            loss.backward()
            self.optimizer.step()
            print(f"[PyTorch] {self.asset_name} Midnight Training Complete. Loss: {loss.item():.4f}")
            self._save_model()

else:
    # Lightweight stub when torch is not installed
    class SubCortex:
        def __init__(self, asset_name: str, base_dir: Path):
            self.asset_name = asset_name
            print(f"[PyTorch] Stub mode active for {asset_name} (torch not installed)")
            
        def predict(self, recent_candles: list) -> dict:
            return {"prediction": "FLAT", "confidence": 0.0}
            
        def train_midnight_batch(self, historical_data: list, labels: list):
            pass

