# Atka?

For small factories: rolling mills, machine shops, foundries, fabrication units. An AI phones each worker in their language, asks "Kuch atka hai kya?" (is anything stuck?), asks once more when the answer is vague, and shows the owner only the people who need help.

Sarvam Year-End Hackathon, Open Initiative track. Submissions close 12 AM IST on 30 Dec 2026, so 29 Dec is the last full day.

`ATKA_BUILD_PLAN.md` is the full spec (kept local, not in the public repo). Read the section you are about to build before building it. Where it disagrees with this file or the live Sarvam docs, the docs win, then this file.

## How we work

- One milestone at a time (M0 to M6, plan section 10). Finish it, say how to check it, commit, then wait for Monish.
- Reach for the least code: no code, then existing code, then a platform feature, then new code. Ask before adding a dependency outside plan section 6.
- Explain in simple words, the deciding point first.
- Report test results exactly as they came out, including when the follow-up question does not help.

## Run it

- `uvicorn app:app --reload`, then open http://localhost:8000.
- `/` explains the product. `/today` is who needs a call, `/process` is where the work is stuck, `/team` is the people, `/steps` is how the work runs.
- Without the owner's cookie, every screen shows a made-up factory. `/sample/steel`, `/sample/machine` and `/sample/maintenance` switch it.
- To see your own team, set `OWNER_KEY` in `.env` and open `/owner/<that key>` once. Opening a sample hides your team until you open that link again.
- `pytest` before every commit.

## How the screens decide

- `today.py` turns people into the headlines, the order, the steps and the warmth at the top of the page. Templates only draw what they are given, so new rules go in `today.py` with a test.
- `templates/_parts.html` draws the Today list and the Process line for both the app and the landing page, so the landing page always shows the real screens.
- `static/live.js` fetches the same page again and swaps in what changed. There is no second copy of the drawing code.
- `demo.py` works out a visitor's sample round from their own cookie. It stores nothing and never reads the database.
- **One dark button per screen**, on the first person who needs a call.
- **Numbers in headlines are words** ("One person is stuck"), because the headline font's "1" reads as an "l".
- "Everyone is fine" appears only when everyone was reached and nobody is stuck or unclear.
- **The Process line breaks** only after a step where someone is stuck, and only when work passes in order. Departments sit side by side with no line.
- **Only someone who is stuck is shown in full.** Everyone else is a name and one word that opens.
- A person's story shows what they said, never counts compared across days. That would be scoring.

## The look

- Quiet. Pale steel by default, a soft warm tint at the top when someone is stuck, and the one dark button. No strong gradients.
- The headline font is for page headlines only. Step names and everything else use Figtree.
- If a screen needs a second look to understand, take something away.

## Any kind of factory

- A factory is a list of steps plus one answer: does work pass from one step to the next? Each person belongs to one step, or none yet.
- `people.py` reads a list pasted from Excel, WhatsApp or a CSV, in any column order. It saves nothing. Every row is shown to the owner before it is saved, and rows with a problem come back with the reason.
- A step name in the list that we don't know becomes a new step.
- People who have not agreed yet are saved with an empty `consent_at` and shown as "Waiting for a yes".

## Words

- The app and the landing page are in plain English. Calls and the worker's quotes stay in the worker's language, with English under the quote.
- Use shop-floor words: stand, shear, fitter, dispatch. Sample details must make sense to someone who runs such a plant.
- Say what the product does, literally, and put the screen next to the sentence. No storytelling lines or clever phrases. Monish rejected "The belt snapped at eleven. You found out at seven."
- Landing copy follows Monish's content-writer skill: one idea per sentence, no em dashes, nothing that needs a second read.
- The first question on the landing page says whether real calls work. Update it in the same commit that changes the answer (M2 calls, M4 test results).
- The product name is `brand` in `app.py`, because it may still change.

## Lines we hold

- **The repo is public.** Names, numbers and transcripts in it are fictional. Secrets live in `.env`, which only Monish edits; code reads them from the environment and never prints them.
- **Clean room.** Everything here is written for this project. Nothing comes from an employer or its clients.
- **Consent first.** Only people with `consent_at` set and `stopped_at` empty get called, between 9 am and 8 pm, with at most one retry per round.
- **Unsure means `unclear`.** A Prism error, an empty transcript or a short call becomes `unclear`. `fine` has to be earned by evidence.
- **Help, not surveillance.** Leave out scores, rankings, attendance and location. "No answer" is grey, because not answering is not a fault.
- **The public link is demo mode.** Placing a real call needs `OWNER_KEY`.

## Sarvam AI

Before writing or changing code that calls Sarvam, read https://docs.sarvam.ai/api/developer-tools/build-with-ai.md and follow its "Instructions for AI agents". Look up every endpoint, parameter and model ID in the docs (append `.md` to a page URL, or use the `sarvam-docs` MCP server) instead of relying on memory.

### Which model does which job

| Job | Use | Why |
|---|---|---|
| The live call | Voice Agents platform | It picks the speech and language models itself; there is no model setting |
| Judge the transcript | `sarvam-prism` | Returns probabilities, not text. Reads Hinglish and 10 Indian languages |
| Speak the summary | `bulbul:v4-flash` | Newest voices. Always pass `model`; the default is the older v3 |
| Check the API key | `sarvam-105b-conversations` | `hello.py` only |

Compose the spoken summary from a template, so it can only say what the database says.

### Traps (checked against the docs on 25 Dec 2026)

- **Four calls at once** on pay as you go. The fifth is rejected, not queued, so our code queues.
- **Two keys, two hosts.** `api.sarvam.ai` takes `api-subscription-key`. `apps.sarvam.ai` (calls, transcripts) takes `X-API-Key` with a workspace key.
- **Pass the key to `SarvamAI(...)` explicitly.** Its default is read from the environment at import time, before `.env` is loaded.
- **`interaction_id` contains a slash** (`20250920/1ae0...`) and goes into a URL path.
- **The outbound webhook is unsigned and English only** (`en_text`). The worker's own words come from the analytics API: `List interactions` with `include_transcript=true` returns both languages, cached for 60 seconds.
- **A phone call reports back only once it ends.** While it runs we know only "Calling", so that is all the screen says.
- **An unknown interaction returns 200 with an empty list.** Treat empty as "not ready yet".
- **Do Not Disturb numbers can fail** with a TRAI NDNC reason. Show `failure_reason`; it is not a no-answer.
- **The web SDK is `@sarvam/voice-agents-sdk`.** `sarvam-conv-ai-sdk` is its old name. Our proxy needs one route, `GET {baseUrl}orgs/{org}/workspaces/{ws}/apps/{app}/url`; audio then goes straight to Sarvam.
- **Calls run committed agent versions only.** Commit after each prompt change and update `SARVAM_APP_VERSION`.
- **Prism refuses extra keys.** A question takes `type`, `instructions` and `criteria`; anything else is a 422.
