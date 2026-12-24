import asyncio
import socket

import httpx
import pytest

from app import net


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.0.0.1",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "fe80::1%eth0",
        "fd00::1",
        "::ffff:127.0.0.1",
        "2002:7f00:1::",
        "64:ff9b::a9fe:a9fe",
    ],
)
def test_internal_addresses_are_not_public(ip):
    assert not net.is_public_ip(ip)


@pytest.mark.parametrize("ip", ["8.8.8.8", "2606:4700:4700::1111"])
def test_internet_addresses_are_public(ip):
    assert net.is_public_ip(ip)


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://api.example.com/v1",
        "ftp://api.example.com",
        "https://",
        "https://localhost/v1",
        "https://127.0.0.1/v1",
        "https://[::1]/v1",
        "https://metadata.google.internal/v1",
        "https://user:pass@api.example.com/v1",
        "https://api.example.com/v1?x=1",
        "https://api.example.com:99999/v1",
    ],
)
def test_unsafe_urls_are_rejected(url):
    with pytest.raises(ValueError):
        net.validate_public_url(url)


def test_public_url_is_normalized():
    assert net.validate_public_url(" https://api.example.com/v1/ ") == "https://api.example.com/v1"


def resolve_to(monkeypatch, *ips):
    async def getaddrinfo(self, host, port, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in ips]

    monkeypatch.setattr(asyncio.BaseEventLoop, "getaddrinfo", getaddrinfo)


@pytest.mark.parametrize("ips", [["127.0.0.1"], ["8.8.8.8", "10.0.0.1"], []])
async def test_client_blocks_hosts_that_resolve_to_internal_addresses(monkeypatch, ips):
    resolve_to(monkeypatch, *ips)

    async with net.public_client(5) as client:
        with pytest.raises(httpx.ConnectError, match="public address"):
            await client.get("https://looks-harmless.example/")


async def test_client_connects_to_the_address_it_checked(monkeypatch):
    resolve_to(monkeypatch, "8.8.8.8")
    connected = []

    async def connect_tcp(self, host, port, *args):
        connected.append((host, port))
        raise net.httpcore.ConnectError("stop here")

    monkeypatch.setattr(net.httpcore.AnyIOBackend, "connect_tcp", connect_tcp)

    async with net.public_client(5) as client:
        with pytest.raises(httpx.ConnectError):
            await client.get("https://api.example.com/")

    assert connected == [("8.8.8.8", 443)]
