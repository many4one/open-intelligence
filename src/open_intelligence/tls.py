"""TLS for every outgoing HTTPS connection: the operating system's certificate store.

Python's bundled OpenSSL reads a CA file that is not the system's trust store and can be
out of date (on macOS ``/etc/ssl/cert.pem`` may lack newer roots such as ISRG Root X2, so
servers with a current Let's Encrypt chain fail with ``CERTIFICATE_VERIFY_FAILED`` while
curl and browsers succeed). ``truststore`` makes Python verify certificates with the
operating system instead: the macOS keychain, the Windows certificate store, or the
distribution's CA bundle on Linux (including the Docker image). Certificate and host name
verification stay on; nothing here turns them off, and TLS 1.2 is the minimum.
"""

import ssl
import urllib.request

import truststore


def context() -> ssl.SSLContext:
    """A client context that verifies certificates and host names against the system store."""
    result = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    result.minimum_version = ssl.TLSVersion.TLSv1_2
    return result


def https_handler() -> urllib.request.HTTPSHandler:
    return urllib.request.HTTPSHandler(context=context())
