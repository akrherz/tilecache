"""Run some WSGI tests."""

import os
import re
from datetime import datetime, timedelta, timezone

import pytest
import requests
import responses
from urllib3.exceptions import ReadTimeoutError
from werkzeug.test import Client

from TileCache import InvalidTMSRequest
from TileCache.Service import Service, wsgiHandler


@pytest.fixture
def client() -> Client:
    """Return a service object."""

    def app(environ, start_response):
        # build a full path to the tilecache.cfg file found in this directory
        cfg_fn = os.path.join(os.path.dirname(__file__), "tilecache.cfg")
        return wsgiHandler(environ, start_response, Service.load(cfg_fn))

    return Client(app)


def test_future_ridge(client: Client):
    """Test for an invalid request generated for a request from the future."""
    futuredt = datetime.now(timezone.utc) + timedelta(days=1)
    futuredtstr = futuredt.strftime("%Y%m%d%H%M")
    resp = client.get(f"/1.0.0/ridge::KDVN-N0Q-{futuredtstr}/11/384/821.png")
    assert resp.status_code == 422


def test_rectifying_ridge_date(client: Client):
    """Test that a non modulo-5 timestamp gets rectified."""
    res = client.get("/1.0.0/ridge::USCOMP-N0R-202502232331/5/7/11.png")
    assert res.status_code == 200


def test_realtime_ridge_request(client: Client):
    """Test allowing for a 0 with the composite request."""
    res = client.get("/1.0.0/ridge::USCOMP-N0R-0/5/7/11.png")
    assert res.status_code == 200


def test_bad_ridge(client: Client):
    """Test something in the wild."""
    resp = client.get("/1.0.0/ridge-single/6/14/25.png")
    assert resp.status_code == 404


def test_permitted_four_char(client: Client):
    """Test that we allow this situation."""
    resp = client.get("/1.0.0/ridge::KDVN-N0Q-0/11/384/821.png")
    assert resp.status_code == 200


def test_invalid_prod(client: Client):
    """Test that we give the user an error in this situation."""
    with pytest.raises(InvalidTMSRequest):
        client.get("/1.0.0/ridge::DVN-NQ-0/11/384/821.png")


def test_non_ascii_key(client: Client):
    """Test how we handle these naughty requests."""
    with pytest.raises(InvalidTMSRequest):
        client.get(
            "/1.0.0/ridge::USCOMP-N0R-20251130740%E2%80%AFPM/11/384/821.png"
        )


def test_index_error_invalid_zoom(client):
    """Test the error when we request too high a zoom value."""
    res = client.get("/1.0.0/profit2015/109/279/429.png")
    assert res.status_code == 422


@responses.activate
def test_wms_500s(client):
    """Test what happens when two WMS requests fail."""
    # Mock two WMS backend requests to return 404
    responses.add(
        responses.GET, re.compile(r"https://iem\.weather\.im.*"), status=404
    )
    res = client.get("/1.0.0/profit2015/10/279/429.png")
    assert res.status_code == 502, res.data


@responses.activate
def test_wms_unavailable(client):
    """Preserve a temporary unavailability response from the backend."""
    responses.add(
        responses.GET, re.compile(r"https://iem\.weather\.im.*"), status=503
    )
    res = client.get("/1.0.0/profit2015/10/279/429.png")
    assert res.status_code == 503, res.data


@responses.activate
def test_wms_failure(client):
    """Test a backend WMS that returns non image response."""
    # Mock two WMS backend requests to return a specific content
    responses.add(
        responses.GET,
        re.compile(r"https://iem\.weather\.im.*"),
        status=200,
        body=b"..IReadBlock failed at",
    )
    res = client.get("/1.0.0/profit2015/10/279/429.png")
    assert res.status_code == 422, res.data


def test_wms_timeout(client, monkeypatch):
    """Return a gateway timeout when the backend request times out."""
    attempts = 0

    def timeout(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        raise requests.Timeout("backend timed out")

    monkeypatch.setattr(requests, "get", timeout)
    res = client.get("/1.0.0/profit2015/10/279/429.png")
    assert res.status_code == 504, res.data
    assert attempts == 2


def test_wms_wrapped_read_timeout(client, monkeypatch):
    """Treat a wrapped urllib3 read timeout as a gateway timeout."""
    attempts = 0

    def timeout(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        error = ReadTimeoutError(None, "backend", "read timed out")
        raise requests.ConnectionError(error)

    monkeypatch.setattr(requests, "get", timeout)
    res = client.get("/1.0.0/profit2015/10/279/429.png")
    assert res.status_code == 504, res.data
    assert attempts == 2


def test_wms_connection_failure(client, monkeypatch):
    """Return a bad gateway when the backend cannot be reached."""
    attempts = 0

    def fail_connection(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        raise requests.ConnectionError("backend unavailable")

    monkeypatch.setattr(requests, "get", fail_connection)
    res = client.get("/1.0.0/profit2015/10/279/429.png")
    assert res.status_code == 502, res.data
    assert attempts == 2


def test_unsupported_method(client: Client):
    """Reject methods not supported by the tile endpoint."""
    resp = client.open("/1.0.0/", method="PUT")
    assert resp.status_code == 405
    assert resp.headers["Allow"] == "GET, HEAD, POST"


@pytest.mark.parametrize("path", ["/1.0.0/", "/1.0.0/unknown/"])
def test_head_matches_get_without_body(client: Client, path: str):
    """Return the GET status and headers for HEAD, without a response body."""
    get_response = client.get(path)
    head_response = client.open(path, method="HEAD")

    assert head_response.status_code == get_response.status_code
    assert head_response.headers == get_response.headers
    assert head_response.data == b""


def test_invalid_goes(client):
    """Test an invalid goes_ request."""
    with pytest.raises(InvalidTMSRequest):
        client.get("/1.0.0/goes_a_b/4/4/8.png")


def test_250325_bad_ridge(client):
    """Test an incomplete ridge request."""
    with pytest.raises(InvalidTMSRequest):
        client.get("/1.0.0/ridge::N0Q/4/4/8.png")


def test_250320_hrrr(client):
    """Test a HRRR request that has no backend layer defined."""
    res = client.get("/1.0.0/hrrr::REFD-F0720-2025032000/4/4/8.png")
    assert res.status_code == 404


def test_bad_hrrr(client: Client):
    """Test a HRRR request that has no backend layer defined."""
    with pytest.raises(InvalidTMSRequest):
        client.get("/1.0.0/hrrr::REFD-2025032000/4/4/8.png")


def test_250326_space_in_request(client):
    """Test that a space in the request is handled correctly."""
    with pytest.raises(InvalidTMSRequest):
        client.get("/1.0.0/ridge::USCOMP-N0R-202502234:0%20/5/7/11.png")


def test_valid_ridge_t_request(client):
    """Test something that should work."""
    res = client.get("/1.0.0/ridge::USCOMP-N0R-202502232330/5/7/11.png")
    assert res.status_code == 200


def test_valid_goes(client):
    """Test a valid request."""
    resp = client.get("/1.0.0/goes_east_conus_ch01/5/15/17.png")
    assert resp.status_code == 404


def test_250319_float_zoom(client):
    """Unsure if this is valid or not, but alas."""
    res = client.get("/1.0.0/c-900913/4.9/4/8.png")
    assert res.status_code == 200


def test_250319_badint(client):
    """Test the handling of a bad integer."""
    with pytest.raises(InvalidTMSRequest):
        client.get("/1.0.0/profit2015/10/a/429.png")
    with pytest.raises(InvalidTMSRequest):
        client.get("/1.0.0/profit2015/10/10/a.png")


def test_250529_malformed_mrms_v2(client):
    """Test the processing of a malformed mrms request."""
    res = client.get("mrms::CAPE/8/62/101.png")
    assert res.status_code == 404


def test_250314_malformed_mrms(client):
    """Test the processing of mrms request without details."""
    res = client.get("/1.0.0/mrms/4/4/8.png")
    assert res.status_code == 404


def test_250314_malformed(client):
    """Test handling of another malformed request."""
    with pytest.raises(InvalidTMSRequest):
        client.get("/1.0.0/profit2015/10/279/429.png/tile/10/429/279")
