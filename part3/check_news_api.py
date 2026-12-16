"""Chan doan nhanh Alpaca News API: in so tin va ma symbol thuc te theo tung cach hoi."""
import os
from datetime import datetime, timedelta, timezone

from alpaca.data.historical.news import NewsClient
from alpaca.data.requests import NewsRequest
from dotenv import load_dotenv

load_dotenv()
client = NewsClient(os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_SECRET_KEY"))
end = datetime.now(timezone.utc)
for label, symbols in [("khong loc", None), ("BTCUSD", "BTCUSD"), ("BTC/USD", "BTC/USD"), ("BTC", "BTC")]:
    try:
        news = client.get_news(NewsRequest(symbols=symbols, start=end - timedelta(days=30), end=end, limit=5)).data["news"]
        print(f"[{label}] {len(news)} tin")
        for n in news[:3]:
            print("   ", n.created_at, n.symbols, "|", n.headline[:70])
    except Exception as e:
        print(f"[{label}] LOI: {e!r}")
