# Cogs

An AI that does a process coordinator's job in a factory. It asks the person who answers for each step of an order, by WhatsApp or phone, in their language. It asks how much is done and what is in the way, remembers who promised what by when, and checks at that time. The owner hears only about what it cannot settle.

Sarvam Year-End Hackathon, Open Initiative track. Submissions close 12 AM IST on 30 Dec 2026, so 29 Dec is the last full day.

**Next, before any new screen: real people on the Test calls screen,** first in the browser, then on a real phone, then one voice note on WhatsApp. The browser call has run end to end with real Sarvam, but only with synthetic voices. Phone calls and WhatsApp are built and have only met stand-ins.

`COGS_BUILD_PLAN.md` is the full spec (kept local, not in the public repo). Read the section you are about to build before building it. Where it disagrees with this file or the live Sarvam docs, the docs win, then this file.

## How we work

- One milestone at a time (M0 to M6, plan section 10). Finish it, say how to check it, commit, then wait for Monish.
- Reach for the least code: no code, then existing code, then a platform feature, then new code. Ask before adding a dependency outside plan section 6.
- Explain in simple words, the deciding point first.
- Commits name Monish only. Add no co-author or "generated with" lines, in commits or pull requests.
- `README.md` stays short, and its status table stays true. Its pictures are in `docs/`; take them again when a screen changes.
- Report test results exactly as they came out, including when the follow-up question does not help.

## Run it

- `uvicorn app:app --reload`, then open http://localhost:8000. If a change to a `.py` file does not show, restart it.
- `/` explains the product. `/dashboard` is where everything stands, and where signing in and the demo lead. `/today` is what needs the owner, `/orders` is how far each order is, `/team` is the people, `/steps` is how work runs, `/apps` is connected apps, `/tests` is test calls.
- Until someone signs in, every screen shows a made-up factory. The first one is a blow moulding plant (`demo.FIRST`); `/sample/jewellery` and `/sample/steel` switch it; `/mine` goes back.
- `.env.example` lists every setting. On your own computer, press "Use it on this computer" on `/sign-in`; no account or key is needed. It works only from this computer, never through a tunnel, and never when `PUBLIC_URL` is set (`is_here`). Online without Google keys, set `OWNER_KEY` and open `/owner/<that key>` once.
- `python listen.py` runs real voice notes from `recordings/` through Sarvam and prints what the owner would see. It needs only `SARVAM_API_KEY`.
- `pytest` before every commit.

## How it decides

- `today.py` holds every rule about orders, promises, follow-ups and headlines. Templates only draw what they are given, so new rules go there with a test.
- **The AI chases first.** The owner is told when a promise moves to another day, moves twice, lands after the due date, or was never made; after two calls without a clear answer; and at once for danger.
- **Each step has its own date:** the owner says once how many days before the order is due it must finish (`leads`). Late, promises and reminders use that date.
- **"It is fine" is checked against the numbers.** Every question starts with the last count and the date (`today.question`). If the step is behind or the count has not moved, we ask for the reason (`today.slipping`). Two answers without one go to the owner.
- **Problems told late** keep the time the work stopped. People whose step is due by tomorrow, or behind, are asked once a day without waiting for the owner.
- **Late** is plain arithmetic: the pace so far against the due date. Name the first late step, because the ones after it only wait.
- **Two counts clash** only if both are equally fresh. An older count is out of date, not wrong.
- **A manager hears first,** if the person has one and we can write to them. The owner hears two hours later if it is still open, and at once for danger (`today.with_manager`). No manager, or one out of reach, means the owner hears at once.
- **Every date given for a promise is kept,** with the reason. The second time we ask, we are firmer (`today.nudge`): other people are waiting, and who hears next. Never angry, never a threat.
- **The owner can decide** what to do about a problem. The person is told if we can write to them, and it is checked two hours later like a promise.
- **A problem stays open** until someone clearly says it is solved. An unclear answer does not close it.
- **One answer is never taken alone** (`today.against`): it is compared with the step before (only if both counted today), with problems other steps report, and with that person's usual pace. We state what others reported and ask. We never say or hint that anyone lied. Insisting sends both facts to the manager or the owner.
- **Two counts that clash** are both asked again, once a day (`whatsapp.count_again`).
- `judge.py` turns a finished call into a status. "Fine" has to be earned, and a hint of danger or a temporary fix is never fine.
- `intake.py` turns what someone said into a saved answer, a new count and a reply. WhatsApp and `listen.py` use it, and calls must too. Replies are built from what was saved, then translated.
- `sarvam.py` is the only file that talks to Sarvam. It drops any number, name or time the words do not support.
- Headlines say what people reported, never that all is well. People who were not called are counted out loud.
- The owner's screen states facts. It never says that a worker first said something else.
- `SCREENS` in `app.py` is the menu. Every app screen shows it, and the landing page links to each one, so add a new screen there.
- `templates/_parts.html` draws the screens for the app and the landing page, so the landing page always shows the real ones.
- `demo.py` plays the sample from the visitor's cookie. It stores nothing. Never present it as a test result.
- **One dark button per screen**, on the first thing that needs the owner. **Numbers in headlines are words**, because the headline font's "1" reads as an "l".

## Test calls

- `trial.py` has thirteen cases for a friend to act out, each with what must happen and a check for it. Read the conversation as well as the result: on 26 Dec all ten browser cases passed while two behaved badly, so make a check stricter when you see that.
- Every test is its own small database in `data/tests/`, with a made-up workshop. It never touches the owner's factory.
- **In the browser:** our own loop. The page records one answer, `intake.take` handles it as on WhatsApp, and Bulbul speaks the reply. It needs only `SARVAM_API_KEY`. A link needs https on any device but this one, or the browser refuses the microphone.
- **On a phone:** `sarvam.ring` places the call and Sarvam's agent talks, following `agent/prompt.md`. `sarvam.outcome` asks for the result while the Test calls screen is open, so no public address or webhook is needed. `intake.take` then reads the whole call.
- Only the `OWNER_KEY` account and emails in `CALL_ACCOUNTS` may make tests, up to 40 a day. The agent's text and the variables in `trial.ring` must match; a test checks it.
- Guests can start a temporary browser demo on `/tests` without signing in. All guests share ten starts per Indian calendar day. Only the count persists. The server clears each temporary workshop at the end or after twenty minutes. Guests cannot create hosted tests or dial a number.
- A no said in a test phone call holds for every later test, even after it is deleted.
- Real rounds do not ring phones yet. Only the Test calls screen does.

## WhatsApp

- `whatsapp.py` asks Twilio for new messages every five seconds. There is no webhook, so it needs no public address and nobody can send it a fake message.
- The Twilio sandbox needs no approval. Each person sends "join <two words>" to its shared number, and again after three days. Clear "When a message comes in" in its settings, or Twilio answers too.
- WhatsApp allows free messages only for 24 hours after someone's last one. We never write first, and the owner sees who has to.
- Messages from strangers, from people who have not agreed, and from people who stopped are not read. Voice notes are deleted from Twilio once their words are saved.
- `WHATSAPP_OWNER` gets each thing that needs the owner, once, as soon as it does. At night only danger is sent. The owner must have written to us in the last day.
- All messages belong to one factory: the account in `WHATSAPP_ACCOUNT`, or the `OWNER_KEY` one.
- Not confirmed until the first real message: that Twilio lists sandbox messages when asked. If it does not, add a webhook that checks `X-Twilio-Signature`.

## Accounts and connected apps

- `signin.py`: Google sign-in, sessions, and one database file per account in `data/`. `db.FILE` is set for each request by `account()`. Reading the database without it is an error on purpose.
- `connectors.py`: Google Drive (people from a Sheet), Gmail and Outlook (find orders), Notion (save today's summary). Each asks for the smallest permission that does its one job.
- Google lets anyone sign in with name and email even while its app is in testing. Publishing it needs `/privacy` and `/terms`, so keep both true when what we save changes. `CONTACT_EMAIL` shows on them.
- The Google button follows Google's branding rules (white, #747775 border, the four-colour G). Don't restyle it.
- Permissions for other apps stay in memory, for an hour at most. Never write them to disk or a log.
- Anything read from an email or a sheet is a suggestion. The owner adds it by hand.
- Anyone can sign in, so signing in must never be enough to spend money. When calls are built, only accounts named in the environment may place them.

## Hosting

- `render.yaml` runs it on Render's free plan, at a subdomain of Monish's domain. The DNS is at GoDaddy; the main site is on Vercel and stays there.
- The free plan loses its files and sleeps after 15 quiet minutes. `store.py` copies every SQLite file to one Postgres table at Neon (`DATABASE_URL`) a moment after it changes, and brings all of them back at the start. If they can't be read, the app doesn't start, because an empty start would save over the real data.
- During a deploy two copies run for a moment, and the later save wins. Don't deploy while someone is using it.
- While it sleeps, WhatsApp isn't answered and promises aren't checked. A real factory needs a paid plan.
- Not Vercel: its functions have no lasting disk, so SQLite data is lost, and nothing would watch WhatsApp. One process only, or everyone is answered twice.
- The in-app helper idea (agent-native.com) needs React and Node. If we build a helper, use Sarvam chat and our own screens.

## The look

- Quiet. Pale steel by default, a soft warm tint at the top when someone is stuck, and the one dark button. No strong gradients.
- The headline font is for page headlines only. Step names and everything else use Figtree.
- The dashboard holds four counts in one strip, the first thing that needs the owner, the next checks and the orders. No scores, percentages or trends. A new owner sees only the setup list.
- The landing page opens with one example call that can be played (`static/call/`, voices by Sarvam). It must always say it is an example. If its words change, make the sound files again.
- Rounded cards are only for things to act on. Facts and lists use lines, not boxes.
- The menu has two groups: the three screens for every day, then the ones for setting up.
- If a screen needs a second look to understand, take something away.

## Any kind of factory

- A factory is a list of steps, its orders, and one answer: does work pass from one step to the next? Until the owner has answered, assume it does not.
- One person per step is enough, such as the supervisor or an outside workshop.
- `people.py` reads a list from Excel, WhatsApp, a CSV or a Google Sheet, in any column order. Every row is shown before it is saved.
- People who have not agreed are saved with an empty `consent_at`. A yes belongs to one phone number. Asking to stop outlives being deleted.

## Words

- The app and the landing page are in plain English. Calls and the worker's quotes stay in the worker's language, with English under the quote.
- Use shop-floor words: stand, shear, fitter, dispatch. Sample details must make sense to someone who runs such a plant.
- Say what the product does, literally, and put the screen next to the sentence. No storytelling lines or clever phrases. Monish rejected "The belt snapped at eleven. You found out at seven."
- We say it "does your process coordinator's job", because that is a real job title in Indian factories. Say what it takes over (asking, dates, reminders, reporting delays) and what stays with people (going to the machine, quality, arguments). Never say this to the workers it calls.
- Landing copy follows Monish's content-writer skill: one idea per sentence, no em dashes, nothing that needs a second read.
- The first question on the landing page says whether real calls work. Update it in the same commit that changes the answer (M2 calls, M4 test results).
- The product name is `brand` in `app.py`, because it may still change.
- Cogs always speaks in a male voice in every language. Keep the browser voices, translation gender, landing audio and phone agent voice consistent.

## Lines we hold

- **The repo is public.** Names, numbers and transcripts in it are fictional. Secrets live in `.env`, which only Monish edits; code reads them from the environment and never prints them.
- **Clean room.** Everything here is written for this project. Nothing comes from an employer or its clients.
- **Consent first.** Only people with `consent_at` set and `stopped_at` empty get called, between 9 am and 8 pm, with at most one retry per round.
- **Unsure means `unclear`.** A Prism error, an empty transcript or a short call becomes `unclear`. `fine` has to be earned by evidence.
- **Help, not surveillance.** Leave out scores, rankings, attendance and location. "No answer" is grey, because not answering is not a fault.
- **The public link never rings a phone.** Strangers see samples. Real calls need an account we have allowed.
- **Tell people the call is recorded**, in the greeting and where they agree to it.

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
- **Sarvam is the voice, not the phone line.** The line is rented inside Sarvam (needs KYC, then a number for 30 days at a time) or brought from Twilio, Exotel and others. We use Twilio only for WhatsApp, because Sarvam's own WhatsApp channel is for enterprise customers.
- **A phone call reports back only once it ends.** While it runs we know only "Calling", so that is all the screen says.
- **An unknown interaction returns 200 with an empty list.** Treat empty as "not ready yet".
- **Do Not Disturb numbers can fail** with a TRAI NDNC reason. Show `failure_reason`; it is not a no-answer.
- **The web SDK is `@sarvam/voice-agents-sdk`.** `sarvam-conv-ai-sdk` is its old name. Our proxy needs one route, `GET {baseUrl}orgs/{org}/workspaces/{ws}/apps/{app}/url`; audio then goes straight to Sarvam.
- **List answers are kept for a minute,** even empty ones. `sarvam.outcome` changes the end time in each request, so it always gets a new one.
- **Calls run committed agent versions only.** Commit after each prompt change and update `SARVAM_APP_VERSION`.
- **Times come back as spoken.** Asked for HH:MM, `sarvam-105b-conversations` wrote "10 o'clock". `clock_time` reads both.
- **The English can change a number.** 4800 in Hindi came back as 4820 in English, so a count must be in the worker's own words.
- **Translate with `classic-colloquial`.** `modern-colloquial` gives "answers को read करते हैं".
- **Prism refuses extra keys.** A question takes `type`, `instructions` and `criteria`; anything else is a 422.
