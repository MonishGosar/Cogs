"""One chat call to Sarvam, to prove the key works.

Setup:  pip install -r requirements.txt   (then paste your key into .env)
Run:    python hello.py
"""
import os
import sys

from sarvamai import SarvamAI

from settings import load_env

sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252
load_env()

key = os.environ.get("SARVAM_API_KEY")
if not key:
    sys.exit("SARVAM_API_KEY is empty. In .env, put your key on the same line, right after the = sign. Then run this again.")

client = SarvamAI(api_subscription_key=key)
response = client.chat.completions_v2(
    model="sarvam-105b-conversations",
    messages=[{"role": "user", "content": "Ek line mein bataiye: 'kuch atka hai kya?' ka matlab kya hai?"}],
    max_tokens=100,
)
print(response.choices[0].message.content)
