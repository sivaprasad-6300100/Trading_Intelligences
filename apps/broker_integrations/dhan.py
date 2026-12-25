"""Read-only Dhan client. There is deliberately no order function here."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from dotenv import dotenv_values

API = "https://api.dhan.co/v2/"
ALLOWED = {"profile", "fundlimit", "holdings", "charts/historical"}


class DhanError(Exception):
    pass


def keys():
    # Read on every call, so a new daily token works without a restart.
    values = dict(os.environ)
    for folder in (settings.BASE_DIR.parent, settings.BASE_DIR):
        values.update(dotenv_values(folder / ".env"))
    client = (values.get("DHAN_CLIENT_ID") or "").strip()
    token = (values.get("DHAN_ACCESS_TOKEN") or "").strip()
    if not client or not token:
        raise DhanError("Add DHAN_CLIENT_ID and DHAN_ACCESS_TOKEN to your .env file.")
    return client, token


def call(path, body=None):
    if path not in ALLOWED:
        raise DhanError("This app only reads data from Dhan.")
    client, token = keys()
    request = Request(API + path, data=json.dumps(body).encode() if body else None,
                      headers={"access-token": token, "client-id": client,
                               "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as error:
        try:
            detail = json.load(error)
            text = f"{detail.get('errorCode', '')} {detail.get('errorMessage', '')}".strip()
        except (ValueError, AttributeError):
            text = ""
        raise DhanError(f"Dhan refused the request ({error.code}). {text}")
    except (URLError, TimeoutError, ValueError):
        raise DhanError("Couldn't reach Dhan. Check your internet connection.")
