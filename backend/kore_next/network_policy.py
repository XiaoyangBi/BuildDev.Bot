"""Network destination checks shared by HTTP tools and remote MCP sessions."""
import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit


async def validate_public_url(url: str, allow_private=False) -> None:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Only public http(s) URLs are allowed")
    host = parsed.hostname.lower()
    if allow_private:
        return
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        raise PermissionError("Local network URLs are not allowed")
    try:
        addresses = await asyncio.to_thread(socket.getaddrinfo, host, parsed.port or (443 if parsed.scheme == "https" else 80))
    except OSError as exc:
        raise ValueError(f"Cannot resolve host: {host}") from exc
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise PermissionError("Private or reserved network addresses are not allowed")
