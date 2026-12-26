"""Reads a list of people pasted from Excel, WhatsApp or a CSV file. Nothing is saved here."""
import csv
import io
import re

from db import LANGUAGES, tidy

MOST = 500  # people in one paste

# Column titles we understand, checked in this order: "Site name" is a step, "Worker name" is a name.
TITLES = {
    "step": {"step", "team", "department", "dept", "site", "group", "section", "area"},
    "manager": {"manager", "reports", "boss"},
    "task": {"task", "work", "job", "role"},
    "language": {"language", "lang"},
    "name": {"name", "worker", "employee", "workman"},
    "phone": {"phone", "mobile", "mob", "cell", "contact", "whatsapp", "number"},
}
OTHERS = {"contractor", "father", "husband", "supervisor", "id", "code", "token", "serial", "sr", "salary", "account"}  # not the worker's own name or phone
PHONE = re.compile(r"\+?\d[\d\s\-().]{5,16}\d")


def read(text, steps=()):
    """Every line becomes a dict with name, phone, step, language and task. Order does not matter."""
    rows = split(text)[:MOST + 1]
    columns = titles(rows[0]) if rows else None
    if columns:
        found = [{key: tidy(row[i]) if i < len(row) else "" for key, i in columns.items()} for row in rows[1:]]
    else:
        found = [guess(row, steps) for row in rows]
    return [finish(person, steps) for person in found[:MOST]]


def split(text):
    text = text.strip("\ufeff\r\n ")
    delimiter = "\t" if "\t" in text else ";" if text.count(";") > text.count(",") else ","
    # One stray quote mark would swallow every line after it, so quotes count only in pairs.
    quoting = csv.QUOTE_NONE if text.count('"') % 2 else csv.QUOTE_MINIMAL
    rows = csv.reader(io.StringIO(text), delimiter=delimiter, quoting=quoting, skipinitialspace=True)
    return [row for row in rows if any(cell.strip() for cell in row)]


def titles(row):
    """Which column is which, if the first line is a title row."""
    columns = {}
    for i, cell in enumerate(row):
        words = set(re.findall(r"[a-z]+", cell.casefold()))
        if words & OTHERS:
            continue
        for key, known in TITLES.items():
            if words & known and key not in columns:
                columns[key] = i
                break
    return columns if {"name", "phone"} <= columns.keys() and not any(PHONE.search(cell) for cell in row) else None


def guess(row, steps):
    """No titles, so look at what each piece is: a number, a language, a step we know, or plain words."""
    pieces = []
    for cell in row:
        phone = PHONE.search(cell)
        pieces += [cell[:phone.start()], phone.group(), cell[phone.end():]] if phone else [cell]
    pieces = [re.sub(r"^\d{1,3}[.)]\s*", "", piece.strip(" \t-:,")) for piece in pieces]  # "1. Suresh"

    person, words = {}, []
    known = {step.casefold(): step for step in steps}
    languages = {language.casefold(): language for language in LANGUAGES}
    for piece in filter(None, map(tidy, pieces)):
        key = piece.casefold()
        if "phone" not in person and PHONE.fullmatch(piece):
            person["phone"] = piece
        elif "language" not in person and key in languages:
            person["language"] = piece
        elif "step" not in person and key in known:
            person["step"] = piece
        elif not piece.isdigit():  # a lone number is a serial number
            words.append(piece)
    return {**person, "name": words[0] if words else "", "task": ", ".join(words[1:])}


def finish(person, steps):
    same = {word.casefold(): word for word in (*LANGUAGES, *steps)}
    fix = lambda word: same.get(word.casefold(), word)
    return {
        "name": person.get("name", ""), "phone": person.get("phone", ""), "task": person.get("task", ""), "manager": person.get("manager", ""),
        "language": fix(person.get("language") or LANGUAGES[0]), "step": fix(person.get("step", "")),
    }
