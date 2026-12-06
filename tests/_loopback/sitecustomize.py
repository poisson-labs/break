"""The network guard for the child processes of the seam's tests: loopback only.

Those tests run a gateway on 127.0.0.1 in the child itself, so the guard lets a connection to the loopback address
through and refuses every other one, as `tests/_guard/sitecustomize.py` refuses all of them.
"""

from __future__ import annotations

import socket
from typing import Any

LOOPBACK = ("127.0.0.1", "localhost", "::1")


class NetworkGuard(RuntimeError):
    """Raised when something under test tries to reach past the loopback address."""


def _host(address: Any) -> Any:
    return address[0] if isinstance(address, tuple) and address else address


def _guarded(original: Any) -> Any:
    def guarded(self: Any, address: Any, *args: Any, **kwargs: Any) -> Any:
        if _host(address) not in LOOPBACK:
            raise NetworkGuard(f"the network guard: a connection to {address!r} was attempted")
        return original(self, address, *args, **kwargs)

    return guarded


_create = socket.create_connection
_getaddrinfo = socket.getaddrinfo


def _create_connection(address: Any, *args: Any, **kwargs: Any) -> Any:
    if _host(address) not in LOOPBACK:
        raise NetworkGuard(f"the network guard: a connection to {address!r} was attempted")
    return _create(address, *args, **kwargs)


def _lookup(host: Any, *args: Any, **kwargs: Any) -> Any:
    if host not in LOOPBACK and host is not None:
        raise NetworkGuard(f"the network guard: a lookup of {host!r} was attempted")
    return _getaddrinfo(host, *args, **kwargs)


socket.socket.connect = _guarded(socket.socket.connect)  # type: ignore[method-assign]
socket.socket.connect_ex = _guarded(socket.socket.connect_ex)  # type: ignore[method-assign]
socket.create_connection = _create_connection  # type: ignore[assignment]
socket.getaddrinfo = _lookup  # type: ignore[assignment]
