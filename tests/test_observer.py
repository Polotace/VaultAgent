import asyncio
import tempfile
import os
import pytest
from vaultagent.watcher.observer import start_watcher, stop_watcher


@pytest.mark.asyncio
async def test_watcher_detects_new_md_file():
    vault_dir = tempfile.mkdtemp()
    queue = asyncio.Queue()
    observer = start_watcher(vault_dir, queue)
    try:
        await asyncio.sleep(0.5)
        filepath = os.path.join(vault_dir, "test.md")
        with open(filepath, "w") as f:
            f.write("# Hello")
        try:
            event = await asyncio.wait_for(queue.get(), timeout=5)
            assert event["action"] == "created"
            assert event["path"].endswith("test.md")
        except asyncio.TimeoutError:
            pytest.fail("No event received within 5s")
    finally:
        stop_watcher(observer)


@pytest.mark.asyncio
async def test_ignores_non_md_files():
    vault_dir = tempfile.mkdtemp()
    queue = asyncio.Queue()
    observer = start_watcher(vault_dir, queue)
    try:
        await asyncio.sleep(0.5)
        with open(os.path.join(vault_dir, "test.txt"), "w") as f:
            f.write("hello")
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(queue.get(), timeout=2)
    finally:
        stop_watcher(observer)
