"""Diffuseur temps réel (Server-Sent Events) pour LostinSchools."""

from __future__ import annotations

import asyncio
import json
import threading
from typing import Any


class EventBroker:
    """Pub/sub léger pour notifier les navigateurs connectés en temps réel."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]] = []

    def subscribe(self) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=32)
        with self._lock:
            self._subscribers.append((loop, queue))
        return loop, queue

    def unsubscribe(self, entry: tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]) -> None:
        with self._lock:
            if entry in self._subscribers:
                self._subscribers.remove(entry)

    def publish(self, event_type: str, payload: dict[str, Any] | None = None) -> None:
        message = json.dumps({"type": event_type, **(payload or {})})
        with self._lock:
            subs = list(self._subscribers)

        for loop, queue in subs:
            if loop.is_closed():
                continue

            def _put(q: asyncio.Queue[str] = queue, msg: str = message) -> None:
                if q.full():
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                q.put_nowait(msg)

            try:
                loop.call_soon_threadsafe(_put)
            except RuntimeError:
                pass


broker = EventBroker()
