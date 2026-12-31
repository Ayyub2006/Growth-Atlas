"""Run risky parsers in a throwaway process: hard timeout, killed on hang, no data in errors.

Threads cannot be cancelled, so a pathological PDF or spreadsheet would pin memory for the life
of the engine. A fresh spawned process per call can be killed.
"""

from __future__ import annotations

import asyncio
import multiprocessing
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from typing import Any

DEFAULT_TIMEOUT = 30.0
DEFAULT_MEMORY_BYTES = 1 << 30


class SandboxError(Exception):
    """The worker failed. The message never contains worker data."""


class SandboxTimeout(SandboxError):
    """The worker did not finish in time and was killed."""


def _limit_memory(memory_bytes: int) -> None:
    if sys.platform == "linux":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))


def _kill(executor: ProcessPoolExecutor) -> None:
    for process in list(getattr(executor, "_processes", {}).values()):
        process.kill()


async def run_isolated(
    fn: Callable[..., Any],
    *args: Any,
    timeout: float = DEFAULT_TIMEOUT,
    memory_bytes: int = DEFAULT_MEMORY_BYTES,
) -> Any:
    executor = ProcessPoolExecutor(
        max_workers=1,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=_limit_memory,
        initargs=(memory_bytes,),
    )
    future = asyncio.get_running_loop().run_in_executor(executor, fn, *args)
    try:
        return await asyncio.wait_for(future, timeout)
    except TimeoutError:
        _kill(executor)
        raise SandboxTimeout(f"worker exceeded {timeout:.0f}s and was killed") from None
    except BrokenProcessPool:
        raise SandboxError("worker process died") from None
    except Exception as exc:  # noqa: BLE001 - the worker is untrusted; report only the type
        raise SandboxError(f"worker raised {type(exc).__name__}") from None
    except BaseException:
        _kill(executor)  # cancellation or interrupt: never orphan a live worker process
        raise
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
