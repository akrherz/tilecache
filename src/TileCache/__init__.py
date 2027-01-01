"""BSD Licensed, Copyright (c) 2006-2010 TileCache Contributors"""


class BackendWMSNonImageResponse(Exception):
    """Raised when the backend WMS returns a response that is not an image."""


class BackendWMSFailure(Exception):
    """Raised when the backend WMS fails."""


class BackendWMSTimeout(BackendWMSFailure):
    """Raised when the backend WMS request times out."""


class BackendWMSUnavailable(BackendWMSFailure):
    """Raised when the backend WMS reports temporary unavailability."""


class InvalidTMSRequest(Exception):
    """Raised when a TMS request is invalid."""


class OutOfBoundsZoomLevel(Exception):
    """Raised when the zoom level is out of bounds."""
