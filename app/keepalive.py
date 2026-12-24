"""Keep a free Render instance awake by requesting our own /healthz now and then.

Render's free plan stops a service after ~15 minutes without inbound requests, and the next visitor waits
a minute (or sees a 502) while it wakes. A request we send to our own PUBLIC address comes back in through
Render's front door, so it counts as traffic. Switched off unless KEEP_AWAKE_MINUTES is set.
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

logger = logging.getLogger("uvicorn.error")  # shows up in Render's log


async def keep_awake(url: str, interval_seconds: float, client: httpx.AsyncClient) -> None:
    """Request `url` every `interval_seconds`, forever. A failed ping is logged and never stops the loop."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            (await client.get(url)).raise_for_status()
            logger.debug("keep-awake ping ok: %s", url)
        except httpx.HTTPError as exc:
            logger.warning("keep-awake ping to %s failed: %r", url, exc)


def keep_awake_lifespan(url: str, interval_seconds: float):
    """A FastAPI `lifespan` that runs the pinger while the app is up and stops it cleanly on shutdown."""

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(timeout=10) as client:
            pinger = asyncio.create_task(keep_awake(url, interval_seconds, client))
            logger.info("Keep-awake: pinging %s every %g s", url, interval_seconds)
            try:
                yield
            finally:
                pinger.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await pinger

    return lifespan
