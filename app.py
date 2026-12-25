"""The web app. Run: uvicorn app:app --reload

Without the owner's cookie every page shows a made-up factory, and nothing can be saved or called.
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
import people
import today
from settings import load_env

load_env()

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")
templates.env.globals.update(brand="Atka", words=today.WORDS, say=today.say, languages=db.LANGUAGES,
                             businesses=demo.BUSINESSES)

SAMPLE_ONLY = "This is a sample team, so nothing is saved."
CANNOT_CALL = "Real phone calls aren't connected yet."


# --- Who is looking -------------------------------------------------------

def owner_token():
    key = os.environ.get("OWNER_KEY", "")
    return hashlib.sha256(key.encode()).hexdigest() if key else None


def is_owner(request):
    """Opening a sample hides the owner's team until they open their private link again."""
    token = owner_token()
    if not token or "business" in request.cookies:
        return False
    return hmac.compare_digest(request.cookies.get("owner", "").encode(), token.encode())


def owner_only(request):
    if not is_owner(request):
        raise HTTPException(403, SAMPLE_ONLY)


@app.get("/owner/{key}")
def owner_link(key: str, request: Request):
    """The private link. Opened once; the cookie remembers."""
    token = owner_token()
    if not token or not hmac.compare_digest(hashlib.sha256(key.encode()).hexdigest(), token):
        raise HTTPException(404)
    response = RedirectResponse("/today", status_code=303)
    remember(response, request, "owner", token, days=365)
    response.delete_cookie("business")
    return response


@app.get("/sample/{business}")
def open_sample(business: str, request: Request, view: str = "today"):
    if business not in demo.BUSINESSES or view not in ("today", "orders", "team", "steps"):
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
    return templates.TemplateResponse(request, f"{template or name}.html", {"page": name, **data})


@app.get("/")
def landing(request: Request):
    """Explains the product to a stranger. It shows the real screens with the made-up teams."""
    return page(request, "landing", samples={key: demo.build(0, key) for key in demo.BUSINESSES})


@app.get("/today")
def today_page(request: Request):
    """What needs the owner, and what the AI is chasing."""
    return page(request, "today", "screen", view=current(request))


@app.get("/orders")
def orders_page(request: Request):
    """How far each order is, step by step."""
    return page(request, "orders", "screen", view=current(request))


@app.get("/team")
def team_page(request: Request):
    team, process = setup(request)
    return page(request, "team", sample=not is_owner(request), team=today.by_step(process["steps"], team),
                size=len(team), steps=process["steps"])


@app.get("/steps")
def steps_page(request: Request):
    team, process = setup(request)
    return page(request, "steps", sample=not is_owner(request), flow=process["flow"],
                steps=today.by_step(process["steps"], team))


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
    # Their answers and stories start with the first real call (M2).
    team, process = setup(request)
    team = [{**p, "state": p["look"]} for p in team if not p["stopped_at"]]
    return today.build(db.list_orders(), team, datetime.now(db.IST), sample=False, **process)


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
        raise HTTPException(503, CANNOT_CALL)  # real calls arrive with M2
    response = JSONResponse({"ok": True})
    forget_round(response)
    remember(response, request, "demo_started", str(time.time()))
    return response


@app.post("/api/calls/{call_id}/sorted")
def mark_sorted(call_id: int, request: Request, value: bool = Body(embed=True)):
    if is_owner(request):
        raise HTTPException(404)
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
def save_steps(request: Request, steps: list[dict] = Body(max_length=50), flow: bool = Body()):
    owner_only(request)
    db.save_process(steps, flow)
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
    return JSONResponse({"message": str(error)}, 422)


@app.exception_handler(HTTPException)
def show_http_error(request: Request, error: HTTPException):
    return JSONResponse({"message": error.detail}, error.status_code)
