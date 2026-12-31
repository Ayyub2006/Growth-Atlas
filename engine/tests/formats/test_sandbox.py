import time

import pytest
import sandbox_helpers

from atlas_engine.formats.sandbox import SandboxError, SandboxTimeout, run_isolated


async def test_result_comes_back_from_an_isolated_process():
    assert await run_isolated(sandbox_helpers.add, 2, 3, timeout=20) == 5


async def test_a_hung_worker_is_killed_at_the_timeout():
    started = time.monotonic()
    with pytest.raises(SandboxTimeout):
        await run_isolated(sandbox_helpers.sleepy, 60, timeout=1.0)
    assert time.monotonic() - started < 10


async def test_a_crashing_worker_is_a_sandbox_error_not_a_crash():
    with pytest.raises(SandboxError):
        await run_isolated(sandbox_helpers.crash, timeout=20)


async def test_worker_exceptions_never_leak_their_message():
    with pytest.raises(SandboxError) as info:
        await run_isolated(sandbox_helpers.boom, timeout=20)
    assert "ValueError" in str(info.value) and "9825012345" not in str(info.value)


async def test_cancelling_the_caller_kills_the_worker_process():
    import asyncio
    import multiprocessing

    task = asyncio.create_task(run_isolated(sandbox_helpers.sleepy, 120, timeout=300))
    await asyncio.sleep(2.0)
    assert any(p.is_alive() for p in multiprocessing.active_children())
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    for _ in range(40):
        if not any(p.is_alive() for p in multiprocessing.active_children()):
            break
        await asyncio.sleep(0.1)
    assert not any(p.is_alive() for p in multiprocessing.active_children())
