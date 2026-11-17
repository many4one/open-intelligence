"""Outgoing HTTPS verifies against the operating system's trust store, never without verification."""
import ssl
import urllib.request

import truststore

from open_intelligence import tls
from open_intelligence.acquisition import http
from open_intelligence.ai import model


def test_context_verifies_certificates_and_host_names_with_the_system_store():
    context = tls.context()
    assert isinstance(context, truststore.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2


def _capture(monkeypatch, module):
    seen = []
    sentinel = urllib.request.HTTPSHandler(context=tls.context())
    monkeypatch.setattr(tls, "https_handler", lambda: sentinel)

    class Opener:
        def open(self, request, timeout):
            raise urllib.error.URLError("no network in tests")

    def build_opener(*handlers):
        seen.extend(handlers)
        return Opener()
    monkeypatch.setattr(module.urllib.request, "build_opener", build_opener)
    return seen, sentinel


def test_fetcher_transport_uses_the_system_trust_store(monkeypatch):
    seen, sentinel = _capture(monkeypatch, http)
    try:
        http.urllib_transport("https://example.org/", {}, 1.0)
    except urllib.error.URLError:
        pass
    assert sentinel in seen


def test_model_adapter_uses_the_system_trust_store(monkeypatch):
    seen, sentinel = _capture(monkeypatch, model)
    try:
        model._post("https://example.org/v1/chat/completions", b"{}", {}, 1.0)
    except urllib.error.URLError:
        pass
    assert sentinel in seen
