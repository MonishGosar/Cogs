"""One chat call to Sarvam, to prove the key works.

Setup:  pip install sarvamai   (then paste your key into .env)
Run:    python hello.py
"""
import os
import sys
from pathlib import Path

from sarvamai import SarvamAI

sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252

# Load .env without another dependency. utf-8-sig because Notepad may add a BOM.
env_file = Path(__file__).with_name(".env")
if env_file.exists():
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        name, sep, value = line.partition("=")
        if sep and not name.lstrip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))

key = os.environ.get("SARVAM_API_KEY")
if not key:
    sys.exit("SARVAM_API_KEY is empty. Paste your key into .env and run this again.")

client = SarvamAI(api_subscription_key=key)
response = client.chat.completions_v2(
    model="sarvam-105b-conversations",
    messages=[{"role": "user", "content": "Ek line mein bataiye: 'kuch atka hai kya?' ka matlab kya hai?"}],
    max_tokens=100,
)
print(response.choices[0].message.content)
