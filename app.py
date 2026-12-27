"""The web app. Run: uvicorn app:app --reload

Guests see a made-up factory and can try a limited browser conversation.
"""
import hashlib
import hmac
import os
import secrets
import time
from contextlib import asynccontextmanager
from datetime import datetime
from urllib.parse import quote, urlsplit

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as AnyHTTPException

import connectors
import db
import demo
import guest
import people
import sarvam
import signin
import store
import today
import trial
import whatsapp
from settings import load_env

load_env()

@asynccontextmanager
async def life(app):
    store.start()  # first, because WhatsApp reads what it brings back
    whatsapp.start()
    yield
    store.stop()


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=life)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")
templates.env.globals.update(brand="Cogs", words=today.WORDS, say=today.say, languages=db.LANGUAGES,
                             businesses=demo.BUSINESSES, first=demo.FIRST)

SAMPLE_ONLY = "This is a sample team, so nothing is saved."
CANNOT_CALL = "Phone calls and WhatsApp aren't set up yet."
LARGEST = 1_000_000  # bytes in one request
SCREENS = {"dashboard": "Dashboard", "today": "Today", "orders": "Orders", "team": "Team", "steps": "Steps", "apps": "Apps", "tests": "Test calls"}
templates.env.globals["screens"] = SCREENS


# --- Who is looking -------------------------------------------------------

@app.middleware("http")
async def guard(request: Request, call_next):
    """Changes must come from our own pages, and stay small."""
    if request.method not in ("GET", "HEAD"):
        origin, size = request.headers.get("origin"), request.headers.get("content-length", "0")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"message": "Open this from the app itself."}, 403)
        if "transfer-encoding" in request.headers or not size.isdigit() or int(size) > LARGEST:
            return JSONResponse({"message": "That is too large."}, 413)
    response = await call_next(request)
    response.headers.update({"X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"})
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def account(request):
    """Who is signed in, or None for a stranger. It also points the database at their own file."""
    if "business" in request.cookies:  # looking at a sample hides the real factory
        return None
    found = holder(request)
    if found:
        db.FILE.set(found["file"])
    return found


def holder(request):
    """Who is signed in, even while they look at a sample."""
    return signin.current(request.cookies.get("session")) or key_holder(request)


def is_owner(request):
    return account(request) is not None


def may_call(request):
    """Test calls cost money and can ring a phone, so signing in is not enough: the account must be named on the server."""
    found = account(request)
    named = {email.strip().casefold() for email in os.environ.get("CALL_ACCOUNTS", "").split(",") if email.strip()}
    return found if found and (found["id"] == "owner" or found["email"].casefold() in named) else None


def caller_only(request):
    """The folder this owner's tests are in."""
    owner_only(request)
    found = may_call(request)
    if not found:
        raise HTTPException(403, "This account can't make test calls yet. Its email must be in CALL_ACCOUNTS on the server.")
    return found["file"]


def owner_only(request):
    found = account(request)
    if not found:
        raise HTTPException(403, SAMPLE_ONLY)
    return found


HERE = ("localhost", "127.0.0.1")
THIS_RUN = secrets.token_hex(32)  # opens the factory on this computer without a key, until the app restarts


def is_here(request):
    """True only for a browser on the computer the app runs on. Never true online or through a tunnel."""
    passed_on = any(name in request.headers for name in ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip"))
    return (not os.environ.get("PUBLIC_URL") and not passed_on and request.url.hostname in HERE
            and bool(request.client) and request.client.host in ("127.0.0.1", "::1"))


def key_token():
    key = os.environ.get("OWNER_KEY", "")
    return hashlib.sha256(key.encode()).hexdigest() if key else None


def key_holder(request):
    """The private link: a way in for one owner when Google sign-in is not set up."""
    held = request.cookies.get("owner", "").encode()
    if any(hmac.compare_digest(held, token.encode()) for token in (key_token(), THIS_RUN if is_here(request) else None) if token):
        return {"id": "owner", "email": "", "name": "", "file": store.owner_file()}


@app.get("/owner/{key}")
def owner_link(key: str, request: Request):
    token = key_token()
    if not token or not hmac.compare_digest(hashlib.sha256(key.encode()).hexdigest(), token):
        raise HTTPException(404)
    response = RedirectResponse("/dashboard", status_code=303)
    remember(response, request, "owner", token, days=365)
    response.delete_cookie("business")
    return response


@app.get("/mine")
def leave_sample(request: Request):
    """From a sample back to the owner's own factory."""
    destination = "/tests" if request.query_params.get("view") == "tests" else "/dashboard"
    response = RedirectResponse(destination if holder(request) else "/sign-in", status_code=303)
    response.delete_cookie("business")
    return response


# --- Signing in and connecting --------------------------------------------

@app.get("/sign-in")
def sign_in_page(request: Request):
    if not signin.ready("google") and not is_here(request):
        return RedirectResponse("/dashboard" if holder(request) else f"/sample/{demo.FIRST}", status_code=303)
    return sign_in(request)


def sign_in(request, problem=""):
    return page(request, "sign-in", "signin", ready=signin.ready("google"), problem=problem, here=is_here(request), back=f"{home(request)}/auth/callback/google")


@app.post("/sign-in/here")
def use_here(request: Request):
    """Opens the factory on this computer. Other sites can't press this for you: guard() refuses their requests."""
    if not is_here(request):
        raise HTTPException(404)
    response = RedirectResponse("/dashboard", status_code=303)
    remember(response, request, "owner", THIS_RUN, days=30)
    response.delete_cookie("business")
    return response


@app.get("/privacy")
@app.get("/terms")
def plain_page(request: Request):
    name = request.url.path[1:]
    return page(request, name, "plain", title={"privacy": "What we save", "terms": "Terms of use"}[name], contact=os.environ.get("CONTACT_EMAIL", ""))


def home(request):
    """The address of this app, as others should open it."""
    return os.environ.get("PUBLIC_URL", "").rstrip("/") or str(request.base_url).rstrip("/")


@app.get("/auth/start/{what}")
def start(what: str, request: Request):
    """what: "google" to sign in, or the name of an app to connect."""
    if what != "google" and what not in connectors.APPS:
        raise HTTPException(404)
    if what != "google" and not is_owner(request):
        return RedirectResponse("/sign-in", status_code=303)
    app_ = connectors.APPS.get(what, {"provider": "google", "scope": "openid email profile"})
    where, state = signin.begin(app_["provider"], app_["scope"], what, f"{home(request)}/auth/callback/{app_['provider']}")
    response = RedirectResponse(where, status_code=303)
    remember(response, request, "asking", state)
    return response


@app.get("/auth/callback/{provider}")
def finish(provider: str, request: Request, state: str = "", code: str = ""):
    if provider not in signin.PROVIDERS:
        raise HTTPException(404)
    asked, token = signin.finish(provider, state, request.cookies.get("asking"), code)
    if asked["purpose"] == "google":
        response = RedirectResponse("/dashboard", status_code=303)
        remember(response, request, "session", signin.sign_in(signin.person(token, asked)), days=30)
        response.delete_cookie("business")
    else:
        connectors.keep(owner_only(request)["id"], asked["purpose"], token)
        response = RedirectResponse(connectors.APPS[asked["purpose"]]["then"], status_code=303)
    response.delete_cookie("asking")
    return response


@app.post("/sign-out")
def sign_out(request: Request):
    found = account(request)
    if found:
        connectors.forget(found["id"])
    signin.sign_out(request.cookies.get("session"))
    response = RedirectResponse("/", status_code=303)
    for name in ("session", "owner"):
        response.delete_cookie(name)
    return response


@app.get("/apps")
def apps_page(request: Request):
    return page(request, "apps", apps=links(request), chat=chat(request))


def chat(request):
    """How the team reaches us on WhatsApp, or None if this factory does not have it."""
    if not is_owner(request) or not whatsapp.serves():
        return None
    code = os.environ.get("WHATSAPP_JOIN", "").strip()
    hello = f"join {code.removeprefix('join ').strip()}" if code else "Hello"
    return {"owner": bool(whatsapp.owner()), "number": whatsapp.number(), "hello": hello, "link": f"https://wa.me/{whatsapp.number().lstrip('+')}?text={quote(hello)}"}


def links(request):
    """Every app with whether it is set up on this server and connected right now."""
    me = account(request)
    return {name: {**app_, "ready": signin.ready(app_["provider"]), "on": bool(me and connectors.connected(me["id"], name))}
            for name, app_ in connectors.APPS.items()}


@app.post("/api/apps/{name}/disconnect")
def disconnect(name: str, request: Request):
    connectors.forget(owner_only(request)["id"], name)
    return {"ok": True}


@app.post("/api/apps/drive/people")
def people_from_sheet(request: Request, link: str = Body(embed=True, max_length=2000)):
    """Reads a sheet into the same rows as a pasted list. Saves nothing."""
    text = connectors.sheet(owner_only(request)["id"], link)
    return {"people": db.check(people.read(text, db.get_process()["steps"]), db.phones())}


@app.post("/api/apps/{name}/orders")
def orders_from_email(name: str, request: Request):
    """Orders that seem to be in recent emails. Saves nothing: the owner adds each one."""
    me = owner_only(request)
    if name not in ("gmail", "outlook"):
        raise HTTPException(404)
    mails = connectors.emails(me["id"], name)
    return {"orders": sarvam.orders_in(sarvam.connect(), mails, datetime.now(db.IST).date()), "read": len(mails)}


@app.post("/api/apps/notion/summary")
def summary_to_notion(request: Request):
    me, view = owner_only(request), current(request)
    return {"url": connectors.save_summary(me["id"], f"{datetime.now(db.IST):%d %B %Y}, {view['time']}", today.summary(view))}


@app.get("/sample/{business}")
def open_sample(business: str, request: Request, view: str = "dashboard"):
    if business not in demo.BUSINESSES or view not in SCREENS:
        raise HTTPException(404)
    response = RedirectResponse(f"/{view}", status_code=303)
    remember(response, request, "business", business)
    forget_round(response)
    return response


def remember(response, request, name, value, days=1):
    response.set_cookie(name, value, max_age=days * 86400, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https")


def forget_round(response):
    for name in ("started", "sorted", "later"):
        response.delete_cookie(f"demo_{name}")


# --- Pages ----------------------------------------------------------------

def page(request, name, template=None, **data):
    me = account(request)
    return templates.TemplateResponse(request, f"{template or name}.html", {
        "page": name, "me": me, "sample": not me and name in SCREENS, "known": bool(holder(request)),
        "can_sign_in": signin.ready("google") or is_here(request), **data})


@app.get("/")
def landing(request: Request):
    """Explains the product to a stranger. It shows the real screens with the made-up teams."""
    return page(request, "landing", samples={key: demo.build(0, key) for key in demo.BUSINESSES})


@app.get("/dashboard")
def dashboard_page(request: Request):
    """Where everything stands. A new owner sees what is left to set up."""
    team, process = setup(request)
    view = current(request)
    return page(request, "dashboard", "screen", view=view, todo=today.setting_up(process["steps"], team, view["orders"]))


@app.get("/today")
def today_page(request: Request):
    """What needs the owner, and what the AI is chasing."""
    return page(request, "today", "screen", view=current(request), chat=chat(request))


@app.get("/orders")
def orders_page(request: Request):
    """How far each order is, step by step."""
    return page(request, "orders", "screen", view=current(request), apps=links(request))


@app.get("/team")
def team_page(request: Request):
    team, process = setup(request)
    return page(request, "team", team=today.by_step(process["steps"], team), chart=today.chart(team),
                size=len(team), steps=process["steps"], apps=links(request), chat=chat(request))


@app.get("/steps")
def steps_page(request: Request):
    team, process = setup(request)
    return page(request, "steps", flow=process["flow"], leads=process.get("leads") or {},
                steps=today.by_step(process["steps"], team))


@app.get("/tests")
def tests_page(request: Request):
    """Real voices, one case at a time."""
    language = request.query_params.get("language")
    if not holder(request) or language in db.LANGUAGES:
        sample = guest.preview(language if language in db.LANGUAGES else "Hindi")
        return page(request, "tests", "talk", guest=True, test=sample, voice=bool(os.getenv("SARVAM_API_KEY")),
                    daily=guest.DAILY, minutes=guest.MINUTES)
    me = may_call(request)
    client = sarvam.connect() if me and os.environ.get("SARVAM_API_KEY") and not sarvam.missing() else None
    tests = trial.results(me["file"], client) if me else []
    return page(request, "tests", tests=tests, cases=trial.CASES, allowed=bool(me), missing=sarvam.missing(), home=home(request),
                here=request.url.hostname in HERE, running=any(t["state"] in ("calling", "processing", "talking") for t in tests))


@app.get("/talk/{token}")
def talk_page(token: str, request: Request):
    """Where a friend answers. The link is the key, so nobody needs to sign in."""
    if not trial.find(token):
        raise HTTPException(404)
    return templates.TemplateResponse(request, "talk.html", {"page": "talk", "test": trial.result()})


def setup(request):
    """The people and the steps: the owner's own, or the sample's."""
    if is_owner(request):
        team, process = db.list_people(), db.get_process()
    else:
        business = visitor_round(request)["business"]
        team, process = demo.people(business), demo.BUSINESSES[business]
    for p in team:
        p["look"] = "waiting" if not p["consent_at"] else "none"
    return team, process


def current(request):
    """What the Today and Process screens show right now."""
    if not is_owner(request):
        return demo.build(time.time(), **visitor_round(request))
    now = datetime.now(db.IST)
    items = [{**i, "story": [(today.when(at, now), text) for at, text in i.get("story", [])]} for i in db.items(now)]
    return today.build(db.list_orders(), items, now, sample=False, **db.get_process())


def visitor_round(request):
    """The sample round this visitor started, read from their own cookies."""
    now = time.time()

    def seconds(name):
        try:
            value = float(request.cookies.get(name, ""))
        except ValueError:
            return None
        return value if 0 <= now - value < 86400 else None  # also refuses nan and made-up times

    business = request.cookies.get("business")
    business = business if business in demo.BUSINESSES else demo.FIRST
    marked = request.cookies.get("demo_sorted", "").split(".")
    ids = {call["id"] for call in demo.BUSINESSES[business]["calls"] if str(call["id"]) in marked}
    return {"business": business, "started": seconds("demo_started"), "later": seconds("demo_later"), "sorted_ids": ids}


# --- Calls ----------------------------------------------------------------

@app.post("/api/rounds")
def start_round(request: Request):
    if is_owner(request):
        if not whatsapp.serves():
            raise HTTPException(503, CANNOT_CALL)
        done = whatsapp.ask_everyone(sarvam.connect(), datetime.now(db.IST))
        away = f" {', '.join(done['away'])} must send us a message first." if done["away"] else ""
        return {"message": f"{today.say(done['asked'], 'person was', 'people were')} asked on WhatsApp.{away}"}
    response = JSONResponse({"ok": True})
    forget_round(response)
    remember(response, request, "demo_started", str(time.time()))
    return response


@app.post("/api/demo/start")
def start_demo(language: str = Body(embed=True, max_length=20), agreed: bool = Body(False)):
    """The public demo can only speak in this tab. Never accept a recipient or a case."""
    if not agreed or language not in db.LANGUAGES:
        raise db.Invalid("Choose a language and agree to start.")
    if not os.getenv("SARVAM_API_KEY"):
        raise HTTPException(503, "Voice is unavailable. You can still explore the sample factory.")
    try:
        available = guest.reserve(trial.now().date())
    except Exception:
        raise HTTPException(503, "We couldn't check today's demo limit. Please try again later.") from None
    if not available:
        raise HTTPException(429, "All ten guest conversations have been used today. Try again after midnight in India.")
    try:
        return guest.Conversation().start(sarvam.connect(), language)
    except sarvam.Trouble:
        raise HTTPException(503, "The voice service is unavailable. Please try again later.") from None


@app.post("/api/tests")
def make_test(request: Request, name: str = Body(max_length=200), language: str = Body(max_length=20), case: str = Body(max_length=20),
              way: str = Body(max_length=20), phone: str = Body("", max_length=40), agreed: bool = Body(False)):
    owner = caller_only(request)
    sarvam.connect()  # says so now if there is no key
    if way == "phone" and sarvam.missing():
        raise HTTPException(503, "Ringing a phone isn't set up yet.")
    token = trial.make(owner, name, language, case, way, phone, agreed)
    if way == "phone":
        try:
            trial.ring()
        except sarvam.Trouble:
            trial.delete(owner, token)
            raise
    return {"token": token}


@app.delete("/api/tests/{token}")
def delete_test(token: str, request: Request):
    trial.delete(caller_only(request), token)
    return {"ok": True}


def test_only(token):
    if not trial.find(token):
        raise HTTPException(404, "This test is no longer there.")


@app.post("/api/talk/{token}/start")
def start_talk(token: str):
    test_only(token)
    return trial.begin(sarvam.connect())


@app.post("/api/talk/{token}/answer")
def answer_talk(token: str, sound: bytes = Body(b"", media_type="application/octet-stream"), kind: str = "webm"):
    # iPhones record mp4 and laptops webm. Sarvam is told which by the file name.
    name = "answer." + (kind if kind in trial.SOUNDS else "webm")
    if conversation := guest.active.get(token):
        return conversation.answer(sarvam.connect(), sound, name)
    test_only(token)
    return trial.answer(sarvam.connect(), sound, name)


@app.post("/api/talk/{token}/end")
def end_talk(token: str):
    if conversation := guest.active.get(token):
        conversation.end()
        return {"ok": True}
    test_only(token)
    trial.hang_up()
    return {"ok": True}


@app.post("/api/calls/{call_id}/decide")
def decide(call_id: int, request: Request, decision: str = Body(embed=True, max_length=300)):
    """What the owner wants done. It goes to the person at once if we can write to them."""
    owner_only(request)
    decision = db.tidy(decision).rstrip(".")
    if not decision:
        raise db.Invalid("Write what you have decided.")
    name, told = whatsapp.pass_on(call_id, decision, datetime.now(db.IST))
    db.decide(call_id, decision)
    return {"message": f"Sent to {name}. We will check on it later." if told else f"Saved. We can't write to {name} right now, so please tell them yourself."}


@app.post("/api/calls/{call_id}/sorted")
def mark_sorted(call_id: int, request: Request, value: bool = Body(embed=True)):
    if is_owner(request):
        db.sort_answer(call_id, value)
        return {"ok": True}
    ids = visitor_round(request)["sorted_ids"]
    ids = ids | {call_id} if value else ids - {call_id}
    response = JSONResponse({"ok": True})
    remember(response, request, "demo_sorted", ".".join(map(str, sorted(ids))))
    return response


@app.post("/api/later")
def skip_ahead(request: Request):
    """Sample only: jump to the time when the AI checks on what it was promised."""
    if is_owner(request):
        raise HTTPException(404)
    response = JSONResponse({"ok": True})
    remember(response, request, "demo_later", str(time.time()))
    return response


# --- Setting up -----------------------------------------------------------

@app.post("/api/people/read")
def read_list(request: Request, text: str = Body(embed=True, max_length=100_000)):
    """Turns a pasted list into rows to check. Saves nothing, so visitors can try it too."""
    team, process = setup(request)
    taken = {p["phone"]: p["name"] for p in team}
    return {"people": db.check(people.read(text, process["steps"]), taken, sample=not is_owner(request))}


@app.post("/api/people")
def add_people(request: Request, rows: list[dict] = Body(alias="people", max_length=people.MOST),
               consent: bool = Body(False)):
    owner_only(request)
    left = db.add_people(rows, consent)
    return {"added": len(rows) - len(left), "left": left}


@app.put("/api/people/{person_id}")
def change_person(person_id: int, request: Request, person: dict = Body()):
    owner_only(request)
    db.change_person(person_id, person, consent=person.get("consent") is True)
    return {"ok": True}


@app.post("/api/people/{person_id}/stop")
def stop_person(person_id: int, request: Request):
    owner_only(request)
    db.stop_person(person_id)
    return {"ok": True}


@app.delete("/api/people/{person_id}")
def delete_person(person_id: int, request: Request):
    owner_only(request)
    db.delete_person(person_id)
    return {"ok": True}


@app.put("/api/steps")
def save_steps(request: Request, steps: list[dict] = Body(max_length=50), flow: bool = Body(), sure: bool = Body(False)):
    owner_only(request)
    db.save_process(steps, flow, sure)
    return {"ok": True}


@app.post("/api/orders")
def add_order(request: Request, order: dict = Body()):
    owner_only(request)
    db.add_order(order.get("what"), order.get("target"), order.get("due"), order.get("value"))
    return {"ok": True}


@app.put("/api/orders/{order_id}/counts")
def set_count(order_id: int, request: Request, step: str = Body(), done: str = Body()):
    owner_only(request)
    db.set_count(order_id, step, done)
    return {"ok": True}


@app.delete("/api/orders/{order_id}")
def delete_order(order_id: int, request: Request):
    owner_only(request)
    db.delete_order(order_id)
    return {"ok": True}


@app.exception_handler(db.Invalid)
def show_invalid(request: Request, error: db.Invalid):
    return JSONResponse({"message": str(error), "unsure": isinstance(error, db.Unsure)}, 422)


@app.exception_handler(RequestValidationError)
def show_unreadable(request: Request, error: RequestValidationError):
    return JSONResponse({"message": "Something is missing or too long. Check it and try again."}, 422)


@app.exception_handler(signin.Refused)
def show_refused(request: Request, error: signin.Refused):
    """On a page the person sees the message with a way forward. A script gets it as data."""
    if request.url.path.startswith("/api/"):
        return JSONResponse({"message": str(error)}, 409)
    response = sign_in(request, str(error))
    response.status_code = 400
    return response


@app.exception_handler(whatsapp.Trouble)
@app.exception_handler(sarvam.Trouble)
def show_trouble(request: Request, error: Exception):
    return JSONResponse({"message": str(error)}, 503)


@app.exception_handler(AnyHTTPException)
def show_http_error(request: Request, error: AnyHTTPException):
    """A person who opened a wrong address sees a page with a way back. A script gets it as data."""
    if request.method != "GET" or request.url.path.startswith(("/api/", "/static/")):
        return JSONResponse({"message": error.detail}, error.status_code)
    message = "This page doesn't exist." if error.status_code == 404 else error.detail
    response = page(request, "missing", message=message)
    response.status_code = error.status_code
    return response
