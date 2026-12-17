"""The network guard and the time limit every test runs under (``tests/conftest.py``; #207, Paket 4)."""

import os
import socket
import subprocess
import sys
import textwrap

import pytest
from _pytest.outcomes import Failed

import conftest


def test_a_connection_to_another_machine_fails_the_test():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock, pytest.raises(Failed, match="network"):
        sock.connect(("192.0.2.1", 80))           # TEST-NET-1: never reached
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock, pytest.raises(Failed, match="network"):
        sock.connect_ex(("192.0.2.1", 80))


def test_a_name_lookup_of_another_machine_fails_the_test():
    with pytest.raises(Failed, match="network"):
        socket.getaddrinfo("example.org", 443)
    with pytest.raises(Failed, match="network"):
        socket.create_connection(("example.org", 443), timeout=1)


def test_a_datagram_to_another_machine_fails_the_test():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock, pytest.raises(Failed, match="network"):
        sock.sendto(b"x", ("192.0.2.1", 53))


def test_this_machine_stays_reachable():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(8)
        port = server.getsockname()[1]
        with socket.create_connection(("localhost", port), timeout=5):
            pass
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
            assert client.connect_ex(("127.0.0.1", port)) == 0
    assert socket.getaddrinfo("127.0.0.1", 80)
    assert conftest._local("::1") and conftest._local(b"localhost") and not conftest._local("10.0.0.1")


def test_a_test_that_runs_too_long_is_stopped(tmp_path):
    (tmp_path / "test_slow.py").write_text(textwrap.dedent("""
        import time

        def test_sleeps():
            time.sleep(30)
    """))
    (tmp_path / "conftest.py").write_text((conftest.ROOT / "tests" / "conftest.py").read_text())
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(tmp_path)],
                          capture_output=True, text=True, timeout=60,
                          env={**os.environ, "OI_TEST_SECONDS": "1"})
    assert done.returncode == 1 and "longer than 1 seconds" in done.stdout, done.stdout[-3000:]
