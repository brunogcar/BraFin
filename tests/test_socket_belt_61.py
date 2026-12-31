"""tests/test_socket_belt_61.py — [1.0.0.61] THE BELT'S STANDARD
CALL SHAPES (z.ai P3-4 + openai P3 on the 60 reviews, both RAN
their repros).

The .60 belt guarded the outbound doors but misfired on the
connected-socket shapes:

  · ``sendto(data)`` on a CONNECTED socket (the peer already vetted
    by the patched connect) read ``address=None`` and refused with
    the belt's own "a datagram to None" (z.ai's repro);
  · ``sendmsg([b"x"])`` — ancdata/flags/address are all OPTIONAL in
    the real API — raised TypeError inside the belt before the
    policy ever ran (openai's repro);
  · an AF_UNIX datagram's ``sendto(data, "/path")`` never owned the
    connect exemption's family policy (z.ai's third shape).

The belt is session-autouse — these pins exercise the PATCHED
methods directly (the escape hatch never rides the CI).
"""
from __future__ import annotations

import os
import socket

import pytest


def _belt_active() -> bool:
    return os.environ.get("BRAFIN_TESTS_ALLOW_NET") != "1"


def test_a_connected_socket_sendto_without_address_answers_the_real_error():
    """z.ai's repro, corrected by the API's own truth: CPython's
    sendto REQUIRES an address (a connected socket's no-address
    datagram is send(), never sendto) — the real call raises
    TypeError. The .60 belt costumed that as its own
    ConnectionRefusedError("a datagram to None"); the real error
    surfaces now (a developer's bug must read as the bug it is,
    never as the belt's policy)."""
    if not _belt_active():
        pytest.skip("escape-hatch run — the belt is off")
    srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        srv.bind(("127.0.0.1", 0))
        port = srv.getsockname()[1]
        c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            c.connect(("127.0.0.1", port))   # the patched connect vets it
            with pytest.raises(TypeError):
                c.sendto(b"x")
            # the CONNECTED no-address datagram door is send() — and
            # it works through the belt (the peer is loopback)
            assert c.send(b"x") == 1
            assert srv.recv(1) == b"x"
        finally:
            c.close()
    finally:
        srv.close()


def test_sendmsg_without_optional_args_answers_its_real_shape():
    """openai's repro — sendmsg(buffers) alone used to TypeError
    inside the belt (ancdata/flags/address were required)."""
    if not _belt_active():
        pytest.skip("escape-hatch run — the belt is off")
    srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        srv.bind(("127.0.0.1", 0))
        port = srv.getsockname()[1]
        c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            c.connect(("127.0.0.1", port))
            # the .60 belt raised TypeError('missing 3 required
            # positional arguments') before the policy ever ran
            assert c.sendmsg([b"y"]) == 1
            assert srv.recv(1) == b"y"
            # the full shape keeps working too
            assert c.sendmsg([b"z"], [], 0, ("127.0.0.1", port)) == 1
        finally:
            c.close()
    finally:
        srv.close()


def test_an_unconnected_sendto_still_refuses_the_internet():
    """The widened shapes did not open the door the belt owns: an
    unconnected datagram to a non-loopback address still refuses."""
    if not _belt_active():
        pytest.skip("escape-hatch run — the belt is off")
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        with pytest.raises(ConnectionRefusedError) as ei:
            s.sendto(b"x", ("192.0.2.1", 9))
        assert "192.0.2.1" in str(ei.value)
        with pytest.raises(ConnectionRefusedError):
            s.sendto(b"x", 0, ("192.0.2.1", 9))
    finally:
        s.close()


def test_an_af_unix_datagram_owns_the_family_exemption(tmp_path):
    """z.ai's third shape — an AF_UNIX datagram's path-shaped
    sendto rides the family policy (the connect exemption's own
    twin), never the loopback host read."""
    if not _belt_active():
        pytest.skip("escape-hatch run — the belt is off")
    if not hasattr(socket, "AF_UNIX"):
        pytest.skip("AF_UNIX absent on this platform")
    path = str(tmp_path / "belt.sock")
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        srv.bind(path)
        c = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            # a path-shaped address is not a loopback HOST — the
            # .60 belt's sendto would have refused it
            assert c.sendto(b"u", path) == 1
            assert srv.recv(1) == b"u"
        finally:
            c.close()
    finally:
        srv.close()
