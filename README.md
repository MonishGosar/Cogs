# Atka

**An AI that does your process coordinator's job.** It asks every department how an order is going, in their own language. It writes down who promised what, checks on time, and tells the owner only what it can't settle.

Built with [Sarvam](https://www.sarvam.ai) for the Sarvam Year-End Hackathon, December 2026.

**Open it: [atka-mc2a.onrender.com](https://atka-mc2a.onrender.com).** It runs on a free server that sleeps, so the first visit can take a minute.

![The landing page, with an example call in Hindi between Atka and Rafiq in blow moulding](docs/landing.png)

## The problem

In a small factory, one person spends the day asking "how much is done?" The usual answer is "theek hai" (it's fine). The owner finds out about a stopped machine hours later, when the order is already late.

## What Atka does

1. **Asks with the facts in hand.** Each question starts with the last count and the date, so "it's fine" isn't enough.
2. **Looks at the whole picture.** One answer is checked against the steps before and after it, and against that person's usual pace. If someone says 6,000 are trimmed but only 5,200 are moulded, it asks which count is right.
3. **Checks every promise.** Someone says 2 pm, so it checks at 2:15 pm. It keeps every date they give, and the reason it moved.
4. **Tells the right person.** The manager hears first. The owner hears if it's still open two hours later, or at once if someone is in danger.

![The dashboard: one thing needs the owner, two things are being followed up](docs/dashboard.png)

Each order is one line through every step. A step turns orange when its work has stopped.

![The orders screen: ten thousand cans moving through six steps](docs/orders.png)

## Try it

You need Python 3.11 or newer.

```bash
git clone https://github.com/MonishGosar/sarvam-hackathon.git
cd sarvam-hackathon
pip install -r requirements.txt
uvicorn app:app
```

Open http://localhost:8000 and press **Try the demo**. The demo is a made-up blow moulding plant and needs no keys.

To talk to Atka yourself, copy `.env.example` to `.env`, add your `SARVAM_API_KEY`, and restart. Then open **Sign in**, press **Use it on this computer**, and go to **Test calls**.

## How it uses Sarvam

| Step | Sarvam model |
|---|---|
| Turn the voice into text, in their words and in English | `saaras:v4` |
| Judge the answer: fine, stuck, not clear or danger | `sarvam-prism` |
| Read the count, the name and the time | `sarvam-105b-conversations` |
| Translate the reply | `mayura:v1` |
| Speak the reply | `bulbul:v4-flash` |

The models read what was said. Plain Python rules decide what it means for the order, so every decision can be explained and tested. A number that isn't in the person's own words is dropped.

## What works today

| | Status |
|---|---|
| Demo factories, orders, team, steps | Works |
| Talking to Atka in the browser | Works with real Sarvam. Tried only with computer-made voices so far |
| WhatsApp voice notes, through Twilio | Built. No real message yet |
| Ringing a phone, through Sarvam Voice Agents | Built. No real call yet |
| Google sign-in | Built. Needs your own Google client ID |

**Test calls** has thirteen cases to act out, such as "says it's fine, but the step is late". It shows what should happen beside what Atka understood.

![A finished test: a stop reported hours later, with the time, the name and the promise](docs/test.png)

*This voice was made by a computer, not a worker. We ran the twelve browser cases this way. All twelve passed, but only after we read the conversations and fixed several poor replies. That's a check of the code, not proof that it works on a noisy shop floor.*

## Rules it keeps

- It contacts only people who have agreed, between 9 am and 8 pm. "Stop" means stop.
- It says it's an AI at the start of every call.
- It keeps no attendance, location or scores.
- When it isn't sure, it says so. It never guesses "fine".

## Find your way around the code

| File | What it does |
|---|---|
| `today.py` | Every rule about orders, dates, promises and who hears |
| `intake.py` | Turns what someone said into a saved answer and a reply |
| `sarvam.py` | The only file that talks to Sarvam |
| `trial.py` | The test calls |
| `whatsapp.py`, `signin.py`, `connectors.py` | WhatsApp, accounts, other apps |
| `app.py`, `db.py` | The web pages and the database |
| `store.py` | Keeps a copy of the data online, for hosts that lose their disk |

Run the tests with `pytest`. They need no keys. To put it online, see `render.yaml`.
