"""What the two model seams share about the wire: the HTTP library under an SDK, the
timeouts, closing a stream when the question stops, and which failures mean the endpoint
sent something that is not the API's shape.

Neither SDK is imported here: each seam passes its own module in.
"""

from __future__ import annotations

import importlib
import socket
import threading
from contextlib import contextmanager
from typing import Callable

# seconds without a byte before a streamed turn gives up (the SDKs wait 600); a question's
# own cap and its stop button end a turn sooner, see ``close_on_stop``
READ_TIMEOUT = 300.0
CONNECT_TIMEOUT = 15.0
STOP_POLL_SECONDS = 0.25

# what an SDK raises while it builds the reply from events that are not the API's shape
# (a key left out, a value of the wrong type, a delta for a block never started, no
# message start at all); these are the endpoint's fault, not the service's
BAD_SHAPE = (AssertionError, AttributeError, IndexError, KeyError, TypeError, ValueError)


def sdk_http(sdk):
    """The HTTP library the SDK's client is built on (``httpx``, or ``httpx2`` in newer
    SDKs), found from the SDK's own ``DefaultHttpxClient``."""
    return importlib.import_module(sdk.DefaultHttpxClient.__mro__[1].__module__.split(".")[0])


def timeout(sdk):
    """The SDK's ``Timeout`` with this service's read and connect limits."""
    return sdk.Timeout(READ_TIMEOUT, connect=CONNECT_TIMEOUT)


def transport_errors(sdk) -> tuple:
    """What the SDK's HTTP library raises when a stream breaks while it is being read (the
    SDKs do not always wrap it), plus ``OSError``."""
    try:
        return (sdk_http(sdk).HTTPError, OSError)
    except (AttributeError, ImportError, IndexError):
        return (OSError,)


@contextmanager
def close_on_stop(stream, should_stop: Callable[[], bool]):
    """While the block runs, a watcher breaks ``stream`` off as soon as ``should_stop()`` turns
    true, so a turn waiting on the network (an endpoint that buffers, stalls, or swallows
    keep-alives) ends at the stop button or the question's cap instead of a read timeout.
    The caller checks ``should_stop()`` when the stream then ends or raises."""
    done = threading.Event()

    def watch() -> None:
        while not done.wait(STOP_POLL_SECONDS):
            if should_stop():
                _shut(stream)
                return

    watcher = threading.Thread(target=watch, daemon=True, name="ask-stop-watch")
    watcher.start()
    try:
        yield stream
    finally:
        done.set()


def _shut(stream) -> None:
    """Wake a read blocked on ``stream``'s socket by shutting the socket down. The reading
    thread then closes the stream itself: a close from here right after the shutdown can
    take the socket away before that thread has woken, and it sleeps on until the read
    timeout. Only a stream that gives no socket is closed from here."""
    try:
        network = stream.response.extensions.get("network_stream")
        sock = network.get_extra_info("socket") if network is not None else None
    except Exception:  # noqa: BLE001 -- an SDK or transport without these
        sock = None
    try:
        if sock is not None:
            sock.shutdown(socket.SHUT_RDWR)
        else:
            stream.close()
    except Exception:  # noqa: BLE001 -- best effort: a socket already gone blocks no read
        pass
