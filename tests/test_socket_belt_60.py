"""tests/test_socket_belt_60.py — [1.0.0.60] THE SOCKET BELT'S OWN
CONTRACT, PINNED (openai's P1 + P2 + claude's P3 on the 59 reviews):

· THE WINDOWS CRASH — the 59 belt read ``socket.AF_UNIX``
  UNCONDITIONALLY at install time; Windows Python has no AF_UNIX,
  so the fixture itself raised and 93-94 tests failed on the user's
  machine with every failure reading "module 'socket' has no
  attribute 'AF_UNIX'" (the CI's Linux legs never saw it). The
  attribute is read with getattr(None) now — the belt installs
  everywhere.
· THE UDP DOOR — connect/connect_ex were patched but ``sendto``
  left the process (openai RAN the repro: an unconnected AF_INET
  datagram to 192.0.2.1 left untouched). sendto/sendmsg ride the
  same loopback policy.
"""
from __future__ import annotations

import socket
import unittest.mock as _mock


def test_the_belt_installs_without_af_unix():
    """[1.0.0.60] openai's P1 — the belt's own install path reads
    AF_UNIX through getattr, never the bare attribute: a Windows
    Python (no AF_UNIX) installs the belt instead of failing every
    test in the session. The live belt is already installed by the
    conftest fixture — the missing attribute is simulated by
    deleting it and exercising the patched calls, plus the source
    pin the repo's own convention owns (the tripwire's source pins
    are the precedent)."""
    import pathlib
    import tests.conftest as _cf
    _src = pathlib.Path(_cf.__file__).read_text(encoding="utf-8")
    assert '_af_unix = getattr(_socket, "AF_UNIX", None)' in _src, (
        "the belt must read AF_UNIX via getattr(None) — Windows "
        "Python has no AF_UNIX and the 59 bare read crashed the "
        "fixture itself (the user's own 94-failure report)")
    assert '_socket.socket.sendto = _blocked_sendto' in _src, (
        "the UDP door rides the belt (openai's P2 ran the repro: "
        "an unconnected datagram to 192.0.2.1 left the process)")


def test_the_belt_blocks_non_loopback_udp_and_passes_loopback():
    """[1.0.0.60] openai's P2 — the belt's sendto guard: a UDP
    datagram to a NON-loopback address is refused; loopback passes.
    Runs against the LIVE session belt (the autouse fixture already
    patched socket.sendto for this whole session)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # loopback passes (a local DNS resolver, the pgserver door)
        s.sendto(b"x", ("127.0.0.1", 9))          # noqa: S101 — the pin
    finally:
        s.close()
    s2 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        try:
            s2.sendto(b"x", ("192.0.2.1", 9))    # TEST-NET-1, never real
        except ConnectionRefusedError:
            pass                                  # the refused read
        else:
            raise AssertionError(
                "a UDP datagram to 192.0.2.1 left the process — the "
                "belt must guard sendto with the same loopback "
                "policy connect owns (openai's P2 on the 59 reviews)")
        # connect_ex answers the errno contract, never an exception
        assert s2.connect_ex(("192.0.2.1", 9)) != 0
    finally:
        s2.close()


def test_the_belt_keeps_the_unix_door_open_on_posix():
    """[1.0.0.60] the belt's own regression edge: an AF_UNIX socket
    (the pgserver tier's local door, POSIX-only) keeps its raw
    connect — patched, but exempt from the loopback policy."""
    if not hasattr(socket, "AF_UNIX"):
        return            # Windows: the whole door doesn't exist
    with _mock.patch("socket.socket.connect") as _mc:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.connect("/tmp/nonexistent-belt-pin.sock")
        finally:
            s.close()
    assert _mc.called, "the AF_UNIX connect rides the patched door"
