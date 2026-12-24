"""Streams a generator to the browser and guarantees that it is closed when the reader leaves.

A plain StreamingResponse only stops asking for more: the generator stays suspended, holding the model and its place in
the queue. Here one thread runs the generator from start to end, and closes it as soon as nobody is listening.
"""
import asyncio
import threading
from typing import Iterator

from fastapi.responses import StreamingResponse

_END = object()


class GuardedStream(StreamingResponse):
    def __init__(self, events: Iterator[str], **options):
        self._events, self._left = events, threading.Event()
        super().__init__(self._read(), **options)

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:                              # finished, failed or disconnected
            self._left.set()

    async def _read(self):
        loop, queue = asyncio.get_running_loop(), asyncio.Queue()

        def put(item) -> None:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, item)
            except RuntimeError:              # the server is shutting down
                self._left.set()

        def work() -> None:
            try:
                for item in self._events:
                    if self._left.is_set():
                        break
                    put(item)
            finally:
                self._events.close()
                put(_END)

        threading.Thread(target=work, name="chat", daemon=True).start()
        while (item := await queue.get()) is not _END:
            yield item
