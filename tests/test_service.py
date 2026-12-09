"""Tests."""

import os
from io import BytesIO

import pytest
from werkzeug.test import Client

from TileCache import InvalidTMSRequest
from TileCache.Service import Service, _parse_formvars, wsgiHandler


@pytest.fixture
def client() -> Client:
    """Return a service object."""

    def app(environ, start_response):
        # build a full path to the tilecache.cfg file found in this directory
        cfg_fn = os.path.join(os.path.dirname(__file__), "tilecache.cfg")
        return wsgiHandler(environ, start_response, Service.load(cfg_fn))

    return Client(app)


def test_gh33_remove_900913(client: Client):
    """Test that the service can remove 900913 from the layername."""
    resp = client.get("/1.0.0/c-900913/7/32/49.png")
    assert resp.data[:4] == b"\x89PNG"


def test_idep(client: Client):
    """Test that we can generate a capabilities response."""
    resp = client.get("/1.0.0/idep::mrms-12z24h::2024-01-01/7/32/49.png")
    assert resp.status_code == 200, resp.data


def test_capabilities(client: Client):
    """Test that we can generate a capabilities response."""
    resp = client.get("/1.0.0/")
    assert resp.data[:4] == b"<?xm"


def test_invalid_layername(client: Client):
    """Test that we raise an exception."""
    resp = client.get("/1.0.0/doesntexst/robots.txt")
    assert resp.data.find(b"doesntexst") > 0


def test_bad_xyz(client: Client):
    """Test what happens when we send a bad loc."""
    with pytest.raises(InvalidTMSRequest):
        client.get("/1.0.0/usstates/7.333/32.33/49.33.png")


def test_wsgi_handler(client: Client):
    """Exercise API."""
    resp = client.get("/1.0.0/usstates/7/32/49.png")
    assert resp.data[:4] == b"\x89PNG"


def test_parse_formvars():
    """Parse query-string and URL-encoded POST parameters."""
    environ = {
        "QUERY_STRING": "type=google&blank=",
        "REQUEST_METHOD": "POST",
        "CONTENT_TYPE": "application/x-www-form-urlencoded; charset=UTF-8",
        "CONTENT_LENGTH": "9",
        "wsgi.input": BytesIO(b"force=1&x"),
    }

    assert _parse_formvars(environ) == {
        "type": "google",
        "blank": "",
        "force": "1",
        "x": "",
    }
