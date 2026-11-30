"""Make the reference a live response is graded against: one web-search answer per company from a different
model (Gemini 2.5 Flash with Google Search), saved as returned. Make it BEFORE the live run, never after.

  usage (from the repository root):  GEMINI_API_KEY=... python3 evaluation/live/reference.py <domain> [...]
  output: evaluation/live/reference-<domain>.txt   (an existing file is never overwritten)
"""
import json
import os
import pathlib
import sys
import urllib.request

URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
HERE = pathlib.Path(__file__).resolve().parent
PROMPT = ("Use web search. For the company whose website is {d}, report current facts as JSON only, with keys: "
          "legal_name, hq_city, ceo (list if co-CEOs), founded_year, employees_estimate, total_funding_usd, "
          "cfo, coo, cto, major_investors (list), confusable_companies (other companies with similar names), "
          "and uncertain (fields where sources disagree). Use null when not established.")

for d in sys.argv[1:]:
    out = HERE / f"reference-{d}.txt"
    if out.exists():
        print(d, "already saved, skipped")
        continue
    body = {"contents": [{"parts": [{"text": PROMPT.format(d=d)}]}], "tools": [{"google_search": {}}]}
    req = urllib.request.Request(URL, json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    reply = json.load(urllib.request.urlopen(req, timeout=180))
    out.write_text("".join(p.get("text", "") for p in reply["candidates"][0]["content"]["parts"]), encoding="utf-8")
    print(d, "saved")
