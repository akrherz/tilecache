#!/usr/bin/env python

# BSD Licensed, Copyright (c) 2006-2010 TileCache Contributors

import time
from typing import Optional
from urllib.parse import urlencode

# httpx leaks memory for me at least!!!
import requests
from urllib3.exceptions import ReadTimeoutError

from TileCache import (
    BackendWMSFailure,
    BackendWMSNonImageResponse,
    BackendWMSTimeout,
    BackendWMSUnavailable,
)

# setting this to True will exchange more useful error messages
# for privacy, hiding URLs and error messages.
HIDE_ALL = False


class WMS(object):
    fields = ("bbox", "srs", "width", "height", "format", "layers", "styles")
    defaultParams = {"version": "1.1.1", "request": "GetMap", "service": "WMS"}
    __slots__ = ("base", "params", "client", "data", "response")

    def __init__(self, base: str, params, user=None, password=None):
        """Constructor"""
        self.base = base
        if self.base[-1] not in "?&":
            if "?" in self.base:
                self.base += "&"
            else:
                self.base += "?"

        self.params = {}

        for key, val in self.defaultParams.items():
            if self.base.lower().rfind("%s=" % key.lower()) == -1:
                self.params[key] = val
        for key in self.fields:
            if key in params:
                self.params[key] = params[key]
            elif self.base.lower().rfind("%s=" % key.lower()) == -1:
                self.params[key] = ""

    def url(self):
        """Generate URL"""
        return self.base + urlencode(self.params)

    def fetch(self) -> Optional[bytes]:
        """Fetch image from backend"""
        data = None
        for attempt in range(1, 3):
            try:
                resp = requests.get(self.url(), timeout=20)
                # Error if we don't get a 200
                resp.raise_for_status()
                # Error if we don't get an image back
                if not resp.headers.get("content-type", "").startswith(
                    "image/"
                ):
                    # Account for an edge case of Mapserver failing due to
                    # file getting replaced underneath its cached reference
                    if (
                        attempt == 1
                        and resp.text.find("IReadBlock failed at") > -1
                    ):
                        time.sleep(1)
                        continue
                    msg = (
                        "Did not get image data back. \n"
                        f"URL: {self.url()}\nStatus: {resp.status_code}\n"
                        f"Response: \n{resp.text}"
                    )
                    raise BackendWMSNonImageResponse(msg)
                data = resp.content
                break
            except requests.HTTPError as exc:
                if attempt == 2:
                    if (
                        exc.response is not None
                        and exc.response.status_code == 503
                    ):
                        raise BackendWMSUnavailable(
                            "WMS service unavailable"
                        ) from exc
                    raise BackendWMSFailure("WMS image failure") from exc
            except requests.Timeout as exc:
                if attempt == 2:
                    raise BackendWMSTimeout("WMS request timed out") from exc
            except requests.ConnectionError as exc:
                if attempt == 2:
                    if any(
                        isinstance(arg, ReadTimeoutError) for arg in exc.args
                    ):
                        raise BackendWMSTimeout(
                            "WMS request timed out"
                        ) from exc
                    raise BackendWMSFailure("WMS connection failure") from exc
        return data

    def setBBox(self, box):
        """set bounding box"""
        self.params["bbox"] = ",".join(map(str, box))
