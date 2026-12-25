"""Atka? web app. Run: uvicorn app:app --reload

Without the owner's cookie every page shows the sample team, and nothing can be saved or called.
"""
import hashlib
import hmac
import os
import time
from datetime import datetime

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import db
import demo
import today
from settings import load_env

load_env()

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

SAMPLE_ONLY = "Yeh sample team hai. Apni team owner ke link se judti hai."
CANNOT_CALL = "Call nahi ja pa rahe. Thodi der mein phir koshish kijiye."


# --- Who is looking -------------------------------------------------------

def owner_token():
    key = os.environ.get("OWNER_KEY", "")
    return hashlib.sha256(key.encode()).hexdigest() if key else None


def is_owner(request):
    token = owner_token()
    return bool(token) and hmac.compare_digest(request.cookies.get("owner", "").encode(), token.encode())


@app.get("/owner/{key}")
def owner_link(key: str, request: Request):
    """The private link. Opened once; the cookie remembers."""
    token = owner_token()
    if not token or not hmac.compare_digest(hashlib.sha256(key.encode()).hexdigest(), token):
        raise HTTPException(404)
    response = RedirectResponse("/aaj", status_code=303)
    remember(response, request, "owner", token, days=365)
    return response


def remember(response, request, name, value, days=1):
    response.set_cookie(name, value, max_age=days * 86400, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https")


# --- Landing --------------------------------------------------------------

@app.get("/")
def landing(request: Request):
    """Explains Atka to a stranger. The same page for everyone; the product itself is at /aaj."""
    return templates.TemplateResponse(request, "landing.html")


# --- Home -----------------------------------------------------------------

def owner_today():
    # Steps follow the order people were added. Their story starts with the first real call (M2).
    people = [{**w, "state": "none", "status": None, "sorted": False, "step": w["id"], "story": []}
              for w in db.list_workers() if not w["stopped_at"]]
    clock = datetime.now(db.IST).strftime("%I:%M %p").lstrip("0").lower()
    return today.build(people, clock, sample=False)


def visitor_round(request):
    """The sample round this visitor started, read from their own cookies."""
    now = time.time()

    def seconds(name):
        try:
            value = float(request.cookies.get(name, ""))
        except ValueError:
            return None
        return value if 0 <= now - value < 86400 else None  # also refuses nan and made-up times

    marked = request.cookies.get("demo_sorted", "").split(".")
    ids = {p["id"] for p in demo.TEAM if str(p["id"]) in marked}
    return {"started": seconds("demo_started"), "retried": seconds("demo_retried"), "sorted_ids": ids}


def current(request):
    return owner_today() if is_owner(request) else demo.build(time.time(), **visitor_round(request))


@app.get("/aaj")
def home(request: Request):
    return templates.TemplateResponse(request, "home.html", {"today": current(request)})


@app.get("/kaam")
def process(request: Request):
    """The work as one line of steps: where it stopped, what happened there and what comes next."""
    now = current(request)
    steps = today.line(now["people"])
    return templates.TemplateResponse(request, "kaam.html", {"today": now, "steps": steps, "where": today.where(steps)})


@app.get("/api/today")
def api_today(request: Request):
    return current(request)


@app.post("/api/rounds")
def start_round(request: Request):
    if is_owner(request):
        return JSONResponse({"message": CANNOT_CALL}, 503)  # real calls arrive with M2
    now = time.time()
    response = JSONResponse(demo.build(now, started=now))
    remember(response, request, "demo_started", str(now))
    response.delete_cookie("demo_sorted")
    response.delete_cookie("demo_retried")
    return response


@app.post("/api/calls/{call_id}/sorted")
def mark_sorted(call_id: int, request: Request, value: bool = Body(embed=True)):
    if is_owner(request):
        raise HTTPException(404)
    visit = visitor_round(request)
    visit["sorted_ids"] = visit["sorted_ids"] | {call_id} if value else visit["sorted_ids"] - {call_id}
    response = JSONResponse(demo.build(time.time(), **visit))
    remember(response, request, "demo_sorted", ".".join(map(str, sorted(visit["sorted_ids"]))))
    return response


@app.post("/api/calls/{call_id}/retry")
def retry(call_id: int, request: Request):
    if is_owner(request):
        raise HTTPException(404)
    visit = {**visitor_round(request), "retried": time.time()}
    response = JSONResponse(demo.build(time.time(), **visit))
    remember(response, request, "demo_retried", str(visit["retried"]))
    return response


# --- Team -----------------------------------------------------------------

@app.get("/team")
def team(request: Request):
    owner = is_owner(request)
    return templates.TemplateResponse(request, "team.html", {
        "sample": not owner,
        "workers": db.list_workers() if owner else demo.workers(),
        "languages": db.LANGUAGES,
        "say": today.say,
    })


def owner_only(request):
    if not is_owner(request):
        raise HTTPException(403, SAMPLE_ONLY)


@app.post("/api/workers")
def save_worker(request: Request, person: dict = Body()):
    owner_only(request)
    text = {k: str(person.get(k) or "") for k in ("name", "phone", "language", "task")}
    db.save_worker(**text, consent=person.get("consent") is True, worker_id=person.get("id"))
    return {"ok": True}


@app.post("/api/workers/{worker_id}/stop")
def stop_worker(worker_id: int, request: Request):
    owner_only(request)
    db.stop_worker(worker_id)
    return {"ok": True}


@app.delete("/api/workers/{worker_id}")
def delete_worker(worker_id: int, request: Request):
    owner_only(request)
    db.delete_worker(worker_id)
    return {"ok": True}


@app.exception_handler(db.Invalid)
def show_invalid(request: Request, error: db.Invalid):
    return JSONResponse({"message": str(error)}, 422)


@app.exception_handler(HTTPException)
def show_http_error(request: Request, error: HTTPException):
    return JSONResponse({"message": error.detail}, error.status_code)
