"""A real test with real voices. Needs only an API key.

1. Ask people to send a voice note, up to 30 seconds: "How much is done, and is anything in the way?"
   Record a few next to a running machine.
2. Put the files in recordings/ and name them "Step Name (truth).ogg", for example "Plating Ramesh (stuck).ogg".
   The truth is what they really meant: urgent, stuck, unclear or fine. Leave it out if you don't know.
3. Run: python listen.py

It prints what Sarvam heard, what the owner's screen would say, and how often it was right.
recordings/ is never committed. Ask everyone for permission first.
"""
import re
import sys
from datetime import datetime
from pathlib import Path

import judge
import sarvam
import today
from db import IST
from settings import load_env

SOUND = {".ogg", ".opus", ".mp3", ".wav", ".m4a", ".aac", ".amr", ".flac", ".webm", ".mp4"}
WORST_FIRST = ("urgent", "stuck", "unclear", "fine")
ASKED = "How much is done at {step} today? Is anything in the way? Who will fix it, and by when?"


def label(path):
    """"Plating Ramesh (stuck).ogg" is step Plating, name Ramesh, truth stuck."""
    match = re.fullmatch(r"(.*?)\s*(?:\((\w+)\))?", path.stem.strip())
    *step, name = (match[1] or "Someone").split() or ["Someone"]
    truth = (match[2] or "").lower()
    return {"step": " ".join(step) or "Unknown step", "name": name, "truth": truth if truth in WORST_FIRST else None}


def listen(client, path, now):
    """One voice note, all the way to what the owner would see."""
    who = label(path)
    heard = sarvam.hear(client, path.name, path.read_bytes())
    asked = {"speaker": "assistant", "text": ASKED.format(step=who["step"])}

    # Judged twice, on their own words and on the English. If the two differ, the more worrying one counts.
    statuses = []
    for text in (heard["words"], heard["english"]):
        turns = [{"role": "worker", "text": text}]
        found = sarvam.answers(client, [asked, {"speaker": "worker", "text": text}]) if text.strip() else None
        statuses.append(judge.decide(found, turns, enough=1))
    status = min(statuses, key=WORST_FIRST.index)

    both = [asked, {"speaker": "worker", "text": heard["words"]}, {"speaker": "worker, in English", "text": heard["english"]}]
    more = sarvam.details(client, both, now)
    item = {"id": 1, **who, "order": None, "state": "done", "status": status, "at": now, "text": more["problem"] or heard["english"],
            "promise": {"what": more["problem"] or "It", "who": more["who"] or who["name"], "by": more["by"]} if more["by"] else None}
    return {**who, **heard, "status": status, "done": more["done"], "screen": screen(item, now)}


def screen(item, now):
    view = today.build([], [item], now, sample=True)
    if view["needs"]:
        return f"NEEDS YOU: {item['text']} {view['needs'][0]['why']}"
    if view["following"]:
        chase = view["following"][0]
        return f"FOLLOWING UP: {chase['title']} {chase['text']} {chase['next']}."
    return "ON TRACK"


def score(results):
    """Counts, not percentages: a handful of recordings proves very little."""
    known = [r for r in results if r["truth"]]
    trouble = [r for r in known if r["truth"] in ("urgent", "stuck")]
    fine = [r for r in known if r["truth"] == "fine"]
    if not known:
        return "No truth in the file names, so nothing to score. Name them like \"Plating Ramesh (stuck).ogg\"."
    return "\n".join([
        f"Problems marked fine:  {sum(r['status'] == 'fine' for r in trouble)} of {len(trouble)}  (this is the one that matters)",
        f"Problems caught:       {sum(r['status'] in ('urgent', 'stuck') for r in trouble)} of {len(trouble)}",
        f"False alarms:          {sum(r['status'] in ('urgent', 'stuck') for r in fine)} of {len(fine)}",
    ])


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    load_env()
    folder = Path(__file__).with_name("recordings")
    folder.mkdir(exist_ok=True)
    files = sorted(path for path in folder.iterdir() if path.suffix.lower() in SOUND)
    if not files:
        sys.exit("recordings/ is empty. Put a few voice notes there, named like \"Plating Ramesh (stuck).ogg\".")
    try:
        client = sarvam.connect()
    except sarvam.Trouble as trouble:
        sys.exit(str(trouble))

    results = []
    for path in files:
        print(f"\n{path.name}")
        try:
            r = listen(client, path, datetime.now(IST))
        except sarvam.Trouble as trouble:
            print(f"  Skipped. {trouble}")
            continue
        results.append(r)
        print(f"  Heard:   {r['words']}\n  English: {r['english']}\n  Count:   {r['done'] if r['done'] is not None else 'none said'}\n"
              f"  Judged:  {r['status']}{'' if not r['truth'] else ', and that is right' if r['truth'] == r['status'] else ', but it was ' + r['truth']}\n"
              f"  Screen:  {r['screen']}")
    print(f"\n{len(results)} of {len(files)} recordings read.\n{score(results)}")


if __name__ == "__main__":
    main()
