"""Coordinate foreground steering and preserve the receipts of detached tools."""
import asyncio
from contextlib import suppress


BACKGROUND_RESULT_TOOL = {
    "type": "function",
    "function": {
        "name": "background_result",
        "description": "Wait for an existing background job in this chat and read its result.",
        "parameters": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]},
    },
}


class Steering:
    def __init__(self, conversation_id):
        self.conversation_id = conversation_id
        self.changed = asyncio.Event()
        self.lock = asyncio.Lock()
        self.accepting = True


async def wait_for_change(worker, changed):
    """The caller owns the worker, including transfer to a background monitor."""
    signal = asyncio.create_task(changed.wait())
    try:
        await asyncio.wait((worker, signal), return_when=asyncio.FIRST_COMPLETED)
    finally:
        signal.cancel()
        with suppress(asyncio.CancelledError):
            await signal


async def cancel_worker(worker):
    worker.cancel()
    await asyncio.gather(worker, return_exceptions=True)
