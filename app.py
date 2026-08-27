import os
import time
from dotenv import load_dotenv
from flask import Flask, render_template
import requests

load_dotenv()

app = Flask(__name__)

NOTION_TOKEN = os.getenv("NOTION_TOKEN")
DB_KEYS = [
    "DB_USD",
    "DB_AUD",
    "DB_EUR",
    "DB_GBP",
    "DB_CAD",
    "DB_CHF",
    "DB_JPY",
    "DB_NZD",
]

cache = {"timestamp": 0, "data": []}
CACHE_DURATION = 300  # 5 minutes cache duration


def get_notion_fundamentals():
  currencies = {}
  if not NOTION_TOKEN:
    return currencies

  HEADERS = {
      "Authorization": f"Bearer {NOTION_TOKEN}",
      "Content-Type": "application/json",
      "Notion-Version": "2022-06-28",
  }

  for db_key in DB_KEYS:
    db_id = os.getenv(db_key)
    if not db_id:
      continue

    fallback_code = db_key.replace("DB_", "")
    url = f"https://api.notion.com/v1/databases/{db_id}/query"
    try:
      response = requests.post(url, headers=HEADERS, timeout=5)
      if response.status_code == 200:
        results = response.json().get("results", [])
        for page in results:
          props = page.get("properties", {})
          score = 0.0

          for prop_name, prop_data in props.items():
            p_type = prop_data.get("type")
            if p_type in ["number", "formula", "rollup"]:
              parsed_val = None
              if p_type == "number":
                parsed_val = prop_data.get("number")
              elif p_type == "formula":
                parsed_val = prop_data.get("formula", {}).get("number")
              elif p_type == "rollup":
                rollup_obj = prop_data.get("rollup", {})
                if "number" in rollup_obj and rollup_obj["number"] is not None:
                  parsed_val = rollup_obj["number"]
                elif "array" in rollup_obj and rollup_obj["array"]:
                  first_item = rollup_obj["array"][0]
                  if "number" in first_item:
                    parsed_val = first_item.get("number")

              if parsed_val is not None:
                if prop_name in ["Score", "Final Score", "Value", "Points"]:
                  score = float(parsed_val)
                  break
                elif score == 0.0:
                  score = float(parsed_val)

          currencies[fallback_code] = {"score": score}
    except Exception as e:
      print(f"[DEBUG] Error fetching Notion database {db_key}: {e}")
  return currencies


@app.route("/")
def dashboard():
  current_time = time.time()

  # Check cache or fetch fresh Notion data
  if cache["data"] and (current_time - cache["timestamp"] < CACHE_DURATION):
    currency_rankings = cache["data"]
  else:
    notion_currencies = get_notion_fundamentals()
    currency_rankings = []

    for curr, data in notion_currencies.items():
      score = float(data.get("score", 0.0))

      if score > 0.6:
        bias = f"Very Bullish {curr}"
        row_class = "row-very-bullish"
      elif score > 0.1:
        bias = f"Bullish {curr}"
        row_class = "row-bullish"
      elif score < -0.6:
        bias = f"Very Bearish {curr}"
        row_class = "row-very-bearish"
      elif score < -0.1:
        bias = f"Bearish {curr}"
        row_class = "row-bearish"
      else:
        bias = f"Neutral {curr}"
        row_class = "row-neutral"

      currency_rankings.append({
          "currency": curr,
          "score": round(score, 2),
          "bias": bias,
          "row_class": row_class,
      })

    # Sort currencies from strongest to weakest score
    currency_rankings = sorted(
        currency_rankings, key=lambda x: x["score"], reverse=True
    )

    cache["data"] = currency_rankings
    cache["timestamp"] = time.time()

  return render_template("index.html", currency_rankings=currency_rankings)


if __name__ == "__main__":
  app.run(debug=True, port=8080)