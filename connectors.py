"""Other apps an owner can connect. Each does one job, and only when the owner asks for it.

Permissions are kept in memory, never on disk. They end after an hour or when the server restarts.
"""
import base64
import re
import time

import signin

APPS = {
    "drive": {"title": "Google Drive", "does": "Add people from a Google Sheet.", "provider": "google", "then": "/team",
              "scope": "https://www.googleapis.com/auth/spreadsheets.readonly"},
    "gmail": {"title": "Gmail", "does": "Find new orders in your email.", "provider": "google", "then": "/orders",
              "scope": "https://www.googleapis.com/auth/gmail.readonly"},
    "outlook": {"title": "Outlook", "does": "Find new orders in your email.", "provider": "microsoft", "then": "/orders",
                "scope": "https://graph.microsoft.com/Mail.Read"},
    "notion": {"title": "Notion", "does": "Save today's summary as a page.", "provider": "notion", "then": "/apps", "scope": ""},
}
NOTION = "2026-12-01"
MAILS = 10         # newest emails to read at a time
LONGEST = 4000     # characters of each email

TOKENS = {}  # (account id, app) to token and when it ends


class NotConnected(signin.Refused):
    pass


def keep(account, app, token):
    seconds = min(int(token.get("expires_in") or 3600), 3600)
    TOKENS[account, app] = {"token": token["access_token"], "until": time.time() + seconds}


def connected(account, app):
    held = TOKENS.get((account, app))
    if held and held["until"] < time.time():
        TOKENS.pop((account, app), None)
        held = None
    return held


def forget(account, app=None):
    """Drops one permission, or all of them. Google is also told to cancel it."""
    for key in [key for key in TOKENS if key[0] == account and app in (None, key[1])]:
        held = TOKENS.pop(key)
        if APPS[key[1]]["provider"] == "google":
            try:
                signin.web.post("https://oauth2.googleapis.com/revoke", data={"token": held["token"]})
            except signin.httpx.HTTPError:
                pass  # it ends by itself within the hour


def call(account, app, method, url, **more):
    held = connected(account, app)
    title = APPS[app]["title"]
    if not held:
        raise NotConnected(f"Connect {title} first.")
    headers = {"Authorization": f"Bearer {held['token']}", **more.pop("headers", {})}
    try:
        answer = signin.web.request(method, url, headers=headers, **more)
        data = answer.json() if answer.content else {}
    except (signin.httpx.HTTPError, ValueError) as error:
        raise signin.Refused(f"Could not reach {title}. Please try again.") from error
    if answer.status_code == 401:
        TOKENS.pop((account, app), None)
        raise NotConnected(f"The {title} connection has ended. Connect it again.")
    if answer.status_code in (403, 404):
        raise signin.Refused(f"{title} says you can't open that. Check that it is shared with the account you connected.")
    if answer.status_code >= 400:
        raise signin.Refused(f"{title} could not do that. Please try again.")
    return data


# --- Google Drive ---------------------------------------------------------

def sheet(account, link):
    """The first tab of a Google Sheet, as the same kind of text people paste."""
    found = re.search(r"docs\.google\.com/spreadsheets/d/([A-Za-z0-9_-]{20,})", link or "")
    if not found:
        raise signin.Refused("Paste the link of a Google Sheet. It starts with docs.google.com/spreadsheets.")
    data = call(account, "drive", "GET", f"https://sheets.googleapis.com/v4/spreadsheets/{found[1]}/values/A1:Z1000")
    clean = lambda cell: re.sub(r"[\t\r\n]+", " ", str(cell))
    return "\n".join("\t".join(map(clean, row)) for row in data.get("values", []))


# --- Email ----------------------------------------------------------------

def emails(account, app):
    """Recent emails that may hold an order: dicts with sender, subject and text."""
    return (gmail if app == "gmail" else outlook)(account)


def gmail(account):
    root = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
    listed = call(account, "gmail", "GET", root, params={"q": 'newer_than:14d {order "purchase order" PO} -in:chats -category:promotions', "maxResults": MAILS})
    mails = []
    for message in listed.get("messages", []):
        full = call(account, "gmail", "GET", f"{root}/{message['id']}", params={"format": "full"})
        payload = full.get("payload", {})
        heads = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
        mails.append({"sender": heads.get("from", ""), "subject": heads.get("subject", ""), "text": (plain(payload) or full.get("snippet", ""))[:LONGEST]})
    return mails


def plain(part):
    """The first plain text in an email, however deep it sits."""
    data = (part.get("body") or {}).get("data")
    if part.get("mimeType") == "text/plain" and data:
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")
    return next((text for text in map(plain, part.get("parts") or []) if text), "")


def outlook(account):
    listed = call(account, "outlook", "GET", "https://graph.microsoft.com/v1.0/me/messages", headers={"Prefer": 'outlook.body-content-type="text"'},
                  params={"$search": '"order"', "$top": MAILS, "$select": "subject,from,body"})
    return [{"sender": ((m.get("from") or {}).get("emailAddress") or {}).get("address", ""), "subject": m.get("subject") or "",
             "text": ((m.get("body") or {}).get("content") or "")[:LONGEST]} for m in listed.get("value", [])]


# --- Notion ---------------------------------------------------------------

def save_summary(account, title, lines):
    """Makes a page with today's summary under the first page the owner shared. Returns its address."""
    head = {"Notion-Version": NOTION}
    shared = call(account, "notion", "POST", "https://api.notion.com/v1/search", headers=head,
                  json={"filter": {"property": "object", "value": "page"}, "page_size": 1}).get("results", [])
    if not shared:
        raise signin.Refused("Notion has no page to save to. Connect again and pick at least one page.")
    text = lambda words: [{"type": "text", "text": {"content": words[:2000]}}]
    made = call(account, "notion", "POST", "https://api.notion.com/v1/pages", headers=head, json={
        "parent": {"type": "page_id", "page_id": shared[0]["id"]},
        "properties": {"title": {"title": text(title)}},
        "children": [{"object": "block", "type": "paragraph", "paragraph": {"rich_text": text(line)}} for line in lines[:100]],
    })
    return made.get("url", "")
