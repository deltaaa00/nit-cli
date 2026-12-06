# SPDX-License-Identifier: Apache-2.0
import asyncio
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from nit_tui.cache import CachedSource

START = date(2026, 12, 1)
END = START + timedelta(days=6)


def backend():
    source = SimpleNamespace(demo=False, days=AsyncMock(return_value=[]),
                             people=AsyncMock(return_value=[]), close=AsyncMock())
    return source


async def test_periods_share_dates_including_empty_responses():
    source = backend()
    cache = CachedSource(source)
    await cache.days(START, END)
    await cache.days(START, END)
    await cache.days(START + timedelta(days=2), END)
    source.days.assert_awaited_once_with(START, END, refresh=False)
    await cache.days(START, END + timedelta(days=2))
    source.days.assert_awaited_with(END + timedelta(days=1), END + timedelta(days=2), refresh=False)
    assert source.days.await_count == 2


async def test_ttl_refresh_and_errors():
    source = backend()
    clock = [0]
    cache = CachedSource(source, ttl=10, clock=lambda: clock[0])
    source.days.side_effect = [RuntimeError('network'), [], [], []]
    with pytest.raises(RuntimeError):
        await cache.days(START, END)
    await cache.days(START, END)  # Failure was not cached.
    await cache.days(START, END)
    assert source.days.await_count == 2
    await cache.days(START, END, refresh=True)
    source.days.assert_awaited_with(START, END, refresh=True)
    clock[0] = 11
    await cache.days(START, END)
    assert source.days.await_count == 4


async def test_people_cached_separately_and_explicitly_refreshed():
    source = backend()
    source.people.side_effect = [['student'], ['teacher'], ['new student']]
    cache = CachedSource(source)
    assert await cache.people(False) == ['student']
    assert await cache.people(True) == ['teacher']
    assert await cache.people(False) == ['student']
    assert await cache.people(True) == ['teacher']
    assert source.people.await_count == 2
    assert await cache.people(False, refresh=True) == ['new student']


async def test_concurrent_requests_and_cancelled_navigation_share_work():
    source = backend()
    started, release = asyncio.Event(), asyncio.Event()

    async def fetch(*args, **kwargs):
        started.set()
        await release.wait()
        return [SimpleNamespace(date=START, lessons=['original'])]

    source.days.side_effect = fetch
    cache = CachedSource(source)
    first = asyncio.create_task(cache.days(START, END))
    await started.wait()
    second = asyncio.create_task(cache.days(START, END))
    first.cancel()
    with pytest.raises(asyncio.CancelledError):
        await first
    release.set()
    result = await second
    result[0].lessons.clear()
    assert (await cache.days(START, END))[0].lessons == ['original']
    assert source.days.await_count == 1
    await cache.close()
    assert cache._days == {}
    source.close.assert_awaited_once()


async def test_updated_time_changes_only_after_successful_fetches():
    source = backend()
    cache = CachedSource(source)
    assert cache.last_updated is None
    await cache.days(START, END)
    first = cache.last_updated
    assert first is not None
    await cache.days(START, END)
    assert cache.last_updated is first
    source.days.side_effect = RuntimeError('network')
    with pytest.raises(RuntimeError):
        await cache.days(START, END, refresh=True)
    assert cache.last_updated is first
    await cache.people()
    people_updated = cache.last_updated
    assert people_updated is not first
    await cache.people()
    assert cache.last_updated is people_updated
    await cache.close()
    assert cache.last_updated is None
