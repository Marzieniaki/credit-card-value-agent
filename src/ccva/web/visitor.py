"""Which visitor a request comes from, for the per-visitor limit.

Render's proxy appends the address it received the request from to X-Forwarded-For and keeps
whatever the visitor sent before it. So only the last `hops` entries, the ones our own proxies
added, can be trusted; anything to their left may be forged.
"""


def visitor_key(client_host: str | None, forwarded_for: str | None, hops: int) -> str:
    """The visitor's IP: the entry `hops` places from the right, or the connection address."""
    if hops > 0 and forwarded_for:
        entries = [part.strip() for part in forwarded_for.split(",") if part.strip()]
        if len(entries) >= hops:
            return entries[-hops]
    return client_host or "unknown"
