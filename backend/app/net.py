"""Outgoing HTTP: a shared TLS context, and a client for user-supplied URLs that refuses
to connect to non-public addresses."""

import asyncio
import ipaddress
import socket
import ssl
from functools import lru_cache
from urllib.parse import urlsplit

import httpcore
import httpx

NAT64 = ipaddress.ip_network("64:ff9b::/96")


@lru_cache
def tls_context() -> ssl.SSLContext:
    """Shared by all clients. Loading the CA certificates takes long enough to notice per request."""
    return httpx.create_ssl_context()


class BlockedAddressError(httpcore.ConnectError):
    pass


def is_public_ip(value: str) -> bool:
    ip = ipaddress.ip_address(value.split("%")[0])
    if ip.version == 6:
        # These forms carry an IPv4 address that the network may route to.
        if ip in NAT64:
            ip = ipaddress.ip_address(int(ip) & 0xFFFFFFFF)
        else:
            ip = ip.ipv4_mapped or ip.sixtofour or ip
    return ip.is_global and not ip.is_multicast


def validate_public_url(url: str) -> str:
    """Check a user-supplied base URL and return it without a trailing slash.

    Hostnames are checked again on every connection, because DNS can change."""
    parts = urlsplit(url.strip())
    try:
        parts.port
    except ValueError as exc:
        raise ValueError("URL has an invalid port") from exc
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("URL must start with https://")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("URL must not contain credentials, a query or a fragment")
    try:
        public = is_public_ip(parts.hostname)
    except ValueError:
        public = parts.hostname != "localhost" and not parts.hostname.endswith((".localhost", ".local", ".internal"))
    if not public:
        raise ValueError("URL must point to a public address")
    return url.strip().rstrip("/")


class PublicOnlyBackend(httpcore.AsyncNetworkBackend):
    """Resolves the host itself and connects to the checked IP, so DNS cannot change in between."""

    def __init__(self) -> None:
        self._backend = httpcore.AnyIOBackend()

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise httpcore.ConnectError(f"Could not resolve {host}") from exc
        addresses = list(dict.fromkeys(info[4][0] for info in infos))
        if not addresses or not all(is_public_ip(address) for address in addresses):
            raise BlockedAddressError(f"{host} does not resolve to a public address")

        for index, address in enumerate(addresses):
            try:
                return await self._backend.connect_tcp(address, port, timeout, local_address, socket_options)
            except (httpcore.ConnectError, httpcore.ConnectTimeout):
                if index == len(addresses) - 1:
                    raise

    async def connect_unix_socket(self, path, timeout=None, socket_options=None):
        raise BlockedAddressError("Unix sockets are not allowed")

    async def sleep(self, seconds: float) -> None:
        await self._backend.sleep(seconds)


def public_client(timeout: float) -> httpx.AsyncClient:
    transport = httpx.AsyncHTTPTransport(verify=tls_context())
    # httpx has no public option for the network backend.
    transport._pool = httpcore.AsyncConnectionPool(
        ssl_context=tls_context(), network_backend=PublicOnlyBackend()
    )
    # Redirects stay off (the httpx default) and proxies from the environment are ignored,
    # since a proxy would resolve the host out of our control.
    return httpx.AsyncClient(transport=transport, timeout=timeout, trust_env=False, verify=tls_context())
