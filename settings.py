"""Loads .env into the environment, without another dependency."""
import os
from pathlib import Path


def load_env():
    env_file = Path(__file__).with_name(".env")
    if not env_file.exists():
        return
    # utf-8-sig because Notepad may add a BOM
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        name, sep, value = line.partition("=")
        if sep and not name.lstrip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))
