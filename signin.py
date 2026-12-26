"""Sign in with Google, and permission to read from other apps. Accounts and sessions live here.

Every account has its own database file, so no query can reach someone else's factory.
Permissions for other apps are kept in memory only, never on disk. They end after an hour or a restart.
"""
import base64
import hashlib
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode

import httpx

import store

web = httpx.Client(timeout=20)

PROVIDERS = {
    "google": {"ask": "https://accounts.google.com/o/oauth2/v2/auth", "token": "https://oauth2.googleapis.com/token",
               "extra": {"prompt": "select_account"}},
    "microsoft": {"ask": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
                  "token": "https://login.microsoftonline.com/common/oauth2/v2.0/token", "extra": {}},
    "notion": {"ask": "https://api.notion.com/v1/oauth/authorize", "token": "https://api.notion.com/v1/oauth/token",
               "extra": {"owner": "user"}},
}
WAIT = 600           # seconds a person has to finish signing in
STAY = 30 * 86400    # seconds a session lasts


class Refused(Exception):
    """Signing in or connecting did not work. The message is shown as it is."""


# --- Asking a provider ----------------------------------------------------

PENDING = {}  # state to what we asked for; the same browser must bring it back


def keys(provider):
    name = provider.upper()
    return os.environ.get(f"{name}_CLIENT_ID", ""), os.environ.get(f"{name}_CLIENT_SECRET", "")


def ready(provider):
    return all(keys(provider))


def begin(provider, scope, purpose, back):
    """The address to send the person to, and the state their browser must hold until they return."""
    if not ready(provider):
        raise Refused(f"{provider.capitalize()} isn't set up on this server yet.")
    now = time.time()
    for old in [state for state, asked in PENDING.items() if now - asked["at"] > WAIT]:
        del PENDING[old]
    if len(PENDING) > 1000:
        raise Refused("Too many people are signing in right now. Try again in a few minutes.")
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    PENDING[state] = {"provider": provider, "purpose": purpose, "back": back, "nonce": nonce, "verifier": verifier, "at": now}
    ask = {"client_id": keys(provider)[0], "redirect_uri": back, "response_type": "code", "state": state, **PROVIDERS[provider]["extra"]}
    if provider != "notion":  # Notion has no scopes in the address and does not document PKCE
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        ask.update(scope=scope, nonce=nonce, code_challenge=challenge, code_challenge_method="S256")
    return f"{PROVIDERS[provider]['ask']}?{urlencode(ask)}", state


def finish(provider, state, held, code):
    """Swaps the code for a token. Returns what we asked for and the provider's answer."""
    asked = PENDING.pop(state or "", None)  # used once, whatever happens next
    if not asked or not held or not secrets.compare_digest(state, held) or asked["provider"] != provider or time.time() - asked["at"] > WAIT:
        raise Refused("That took too long, or it was opened in another browser. Please try again.")
    if not code:
        raise Refused("No permission was given, so nothing was connected.")
    client, secret = keys(provider)
    form = {"grant_type": "authorization_code", "code": code, "redirect_uri": asked["back"]}
    try:
        if provider == "notion":
            answer = web.post(PROVIDERS[provider]["token"], json=form, auth=(client, secret))
        else:
            answer = web.post(PROVIDERS[provider]["token"], data={**form, "client_id": client, "client_secret": secret, "code_verifier": asked["verifier"]})
        token = answer.json()
    except (httpx.HTTPError, ValueError) as error:
        raise Refused(f"Could not reach {provider.capitalize()}. Please try again.") from error
    if answer.status_code != 200 or not token.get("access_token"):
        raise Refused(f"{provider.capitalize()} did not accept the sign-in. Please try again.")
    return asked, token


def person(token, asked):
    """Who Google says this is. The token came straight from Google over https, so its content can be read as it is."""
    try:
        middle = token["id_token"].split(".")[1]
        said = json.loads(base64.urlsafe_b64decode(middle + "=" * (-len(middle) % 4)))
        good = (said["iss"] in ("https://accounts.google.com", "accounts.google.com") and said["aud"] == keys("google")[0]
                and said["exp"] > time.time() and secrets.compare_digest(said["nonce"], asked["nonce"]) and said.get("email_verified") in (True, "true"))
        found = {"google_id": str(said["sub"]), "email": said["email"], "name": said.get("name") or said["email"]}
    except (KeyError, IndexError, ValueError, TypeError, AttributeError) as error:
        raise Refused("Google's answer could not be read. Please try again.") from error
    if not good:
        raise Refused("Google's answer did not match this sign-in. Please try again.")
    return found


# --- Accounts and sessions ------------------------------------------------

folder = store.folder


@contextmanager
def connect():
    folder().mkdir(parents=True, exist_ok=True)
    file = folder() / "accounts.db"
    con = sqlite3.connect(file)
    con.row_factory = sqlite3.Row
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY, google_id TEXT NOT NULL UNIQUE, email TEXT NOT NULL, name TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, account_id INTEGER NOT NULL, until REAL NOT NULL);
        """)
        with store.noticing(con, file), con:
            yield con
    finally:
        con.close()


def mark(token):
    """Only this mark is stored, so a copied database cannot be used to sign in."""
    return hashlib.sha256(token.encode()).hexdigest()


def sign_in(who):
    """Finds or makes the account, and returns a new session token for the browser."""
    token = secrets.token_urlsafe(32)
    with connect() as con:
        con.execute("INSERT INTO accounts (google_id, email, name) VALUES (:google_id, :email, :name)"
                    " ON CONFLICT (google_id) DO UPDATE SET email = excluded.email, name = excluded.name", who)
        account = con.execute("SELECT id FROM accounts WHERE google_id = ?", (who["google_id"],)).fetchone()["id"]
        con.execute("DELETE FROM sessions WHERE until < ?", (time.time(),))
        con.execute("INSERT INTO sessions VALUES (?, ?, ?)", (mark(token), account, time.time() + STAY))
    return token


def current(token):
    """The account behind a session token, or None."""
    if not token:
        return None
    with connect() as con:
        row = con.execute("SELECT accounts.id, email, name FROM sessions JOIN accounts ON accounts.id = account_id"
                          " WHERE token = ? AND until > ?", (mark(token), time.time())).fetchone()
    return {**row, "file": folder() / f"factory-{row['id']}.db"} if row else None


def file_of(email):
    """The database file of the account with this email, or None if they have never signed in."""
    with connect() as con:
        row = con.execute("SELECT id FROM accounts WHERE email = ? COLLATE NOCASE", (email,)).fetchone()
    return folder() / f"factory-{row['id']}.db" if row else None


def sign_out(token):
    with connect() as con:
        con.execute("DELETE FROM sessions WHERE token = ?", (mark(token or ""),))
