# SPDX-License-Identifier: Apache-2.0
from datetime import date
from unittest.mock import AsyncMock
from nit_tui.data import LiveSource


async def test_refresh_bypasses_both_library_caches():
    client = AsyncMock()
    source = LiveSource(client)
    start = end = date(2026, 12, 1)
    await source.days(start, end)
    client.clear_cache.assert_not_awaited()
    await source.days(start, end, refresh=True)
    client.clear_cache.assert_awaited_once()
    client.get_days_between.assert_awaited_with(start, end)
    await source.close()
    client.aclose.assert_awaited_once()


async def test_reentering_clears_account_disk_and_memory_cache():
    from unittest.mock import patch
    client = AsyncMock()
    with patch('nit_tools.AsyncNITClient.connect', new=AsyncMock(return_value=client)):
        source = await LiveSource.connect('synthetic@example.test', 'synthetic-password')
        client.clear_cache.assert_awaited_once()
        await source.close()
