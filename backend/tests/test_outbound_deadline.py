"""O prazo de quem só quer saber se o outro lado recebeu vale para a chamada inteira."""

import socket
import ssl
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from app.services import outbound_http
from app.services.outbound_http import SafeOutboundHTTPClient
from app.services.safe_url import ResolvedOutboundTarget

LIMIT = 1.0


@pytest.fixture
def certificate(tmp_path: Path) -> Path:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(UTC)
    signed = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), False)
        .sign(key, hashes.SHA256())
    )
    path = tmp_path / "teste.pem"
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        + signed.public_bytes(serialization.Encoding.PEM)
    )
    return path


@pytest.fixture
def listener() -> Iterator[socket.socket]:
    with socket.create_server(("127.0.0.1", 0)) as server:
        yield server


def post(scheme: str, *ports: int) -> float:
    """Quanto levou até desistir. Cada porta é um endereço do mesmo destino."""
    target = ResolvedOutboundTarget(
        url=f"{scheme}://localhost:{ports[0]}/avisos", scheme=scheme, host="localhost",
        port=ports[0], path="/avisos", addresses=("127.0.0.1",) * len(ports),
    )  # fmt: skip
    started = time.monotonic()
    with pytest.raises(httpx.TimeoutException):
        SafeOutboundHTTPClient(environment="test", allowed_hosts=["localhost"])._send(
            "POST", target, headers={}, json_body=None, params={}, timeout=LIMIT,
            content=b"{}", status_only=True,
        )  # fmt: skip
    return time.monotonic() - started


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_the_deadline_holds_when_connecting_took_most_of_it(
    scheme: str, listener: socket.socket, certificate: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    trusted = ssl.create_default_context(cafile=certificate)
    monkeypatch.setattr(ssl, "create_default_context", lambda: trusted)
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(certificate)

    def drip() -> None:
        try:
            caller, _ = listener.accept()
            with caller if scheme == "http" else server.wrap_socket(caller, server_side=True) as it:
                it.recv(4096)
                for letter in b"HTTP/1.1 200 OK\r\n\r\n":
                    it.sendall(bytes([letter]))
                    time.sleep(0.3)
        except OSError:
            pass

    threading.Thread(target=drip, daemon=True).start()
    connect = socket.create_connection

    def slow(*args: object) -> socket.socket:
        time.sleep(LIMIT + 0.2)
        return connect(*args)  # type: ignore[arg-type]

    monkeypatch.setattr(outbound_http.socket, "create_connection", slow)
    assert post(scheme, listener.getsockname()[1]) < LIMIT * 2.5


def test_the_deadline_is_one_for_all_the_addresses(
    listener: socket.socket, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(*_: object) -> socket.socket:
        time.sleep(LIMIT * 0.6)
        raise ConnectionRefusedError

    monkeypatch.setattr(outbound_http.socket, "create_connection", refused)
    port = listener.getsockname()[1]
    assert post("http", port, port, port, port, port, port) < LIMIT * 2
