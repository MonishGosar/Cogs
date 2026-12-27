# Cogs

**An AI that does your process coordinator's job.** It asks every department how an order is going, in their own language. It writes down who promised what, checks on time, and tells the owner only what it can't settle.

Built with [Sarvam](https://www.sarvam.ai) for the Sarvam Year-End Hackathon, December 2026.

**[Open Cogs](https://cogs-mc2a.onrender.com).** It runs on a free server that sleeps, so the first visit can take a minute.

![The landing page, with an example call in Hindi between Cogs and Rafiq in blow moulding](docs/landing.png)

## The problem

In a small factory, one person spends the day asking "how much is done?" The usual answer is "theek hai" (it's fine). The owner finds out about a stopped machine hours later, when the order is already late.

## What Cogs does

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
git clone https://github.com/MonishGosar/Cogs.git
cd Cogs
pip install -r requirements.txt
uvicorn app:app
```

Open http://localhost:8000 and press **Try the demo**. The demo is a made-up blow moulding plant and needs no keys.

To talk to Cogs locally, copy `.env.example` to `.env`, add your `SARVAM_API_KEY`, restart and open **Test calls**.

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
| Talking to Cogs in the browser | Works with real Sarvam. Tried only with computer-made voices so far |
| WhatsApp voice notes, through Twilio | Built. No real message yet |
| Ringing a phone, through Sarvam Voice Agents | Built. No real call yet |
| Google sign-in | Built. Needs your own Google client ID |

[Talk to Cogs](https://cogs-mc2a.onrender.com/tests) without signing in. Choose a language and press **Agree and start**. Tap to speak, then press **Done speaking**. Use **Copy demo link** to share a fresh conversation in that language. Guests share ten starts a day, resetting at midnight in India. Each guest transcript clears from the server at the end or after twenty minutes.

Approved hosts can also create private test links in **Test calls**. The host can read and delete those transcripts.

The live demo accepts up to seven spoken answers. Use **Add another update** to correct a count or change a promise, or **End the call** when you’re done. It sends no reminders and is separate from the thirteen scored test cases.

![Setting up a Cogs test call in the browser or by phone](docs/test.png)

![The live browser demo before the first answer, with a fictional plating order](docs/demo.png)

*We ran the twelve browser cases with computer-made voices. All twelve passed, but only after we read the conversations and fixed several poor replies. We still need to try it on a noisy shop floor.*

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
