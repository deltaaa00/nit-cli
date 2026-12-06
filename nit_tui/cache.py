# SPDX-License-Identifier: Apache-2.0
"""Session-scoped request cache shared by all views of one account."""
import asyncio
from copy import deepcopy
from datetime import datetime, timedelta
from time import monotonic


class CachedSource:
    def __init__(self, source, ttl=86400, clock=monotonic):
        self.source = source
        self.ttl = ttl
        self.clock = clock
        self.last_updated = None
        self._days = {}
        self._people = {}
        self._profiles = {}
        self._pending = {}
        self._diary_lock = asyncio.Lock()

    @property
    def demo(self):
        return self.source.demo

    def _fresh(self, entry):
        return entry is not None and self.clock() - entry[0] < self.ttl

    async def _shared(self, key, loader):
        task = self._pending.get(key)
        if task is None:
            task = asyncio.create_task(loader())
            self._pending[key] = task

            def finished(done):
                self._pending.pop(key, None)
                if not done.cancelled():
                    done.exception()  # A cancelled UI waiter must not orphan errors.

            task.add_done_callback(finished)
        # Navigation cancellation must not discard a completed HTTP response.
        return deepcopy(await asyncio.shield(task))

    async def days(self, start, end, refresh=False):
        async def load():
            async with self._diary_lock:
                dates = [start + timedelta(days=i) for i in range((end - start).days + 1)]
                missing = [day for day in dates if refresh or not self._fresh(self._days.get(day))]
                ranges = []
                for day in missing:
                    if ranges and ranges[-1][1] + timedelta(days=1) == day:
                        ranges[-1] = (ranges[-1][0], day)
                    else:
                        ranges.append((day, day))
                for first, last in ranges:
                    fetched = await self.source.days(first, last, refresh=refresh)
                    by_date = {day.date: day for day in fetched}
                    timestamp = self.clock()
                    day = first
                    while day <= last:
                        # Remember successful omissions too, without inventing school days.
                        self._days[day] = (timestamp, by_date.get(day))
                        day += timedelta(days=1)
                if ranges:
                    self.last_updated = datetime.now().astimezone()
                return [self._days[day][1] for day in dates if self._days[day][1] is not None]
        return await self._shared(('days', start, end, refresh), load)

    async def people(self, teachers=False, refresh=False):
        async def load():
            entry = self._people.get(teachers)
            if refresh or not self._fresh(entry):
                people = await self.source.people(teachers)
                entry = (self.clock(), people)
                self._people[teachers] = entry
                if refresh:
                    self._profiles.clear()
                self.last_updated = datetime.now().astimezone()
            return entry[1]
        return await self._shared(('people', teachers), load)

    async def profile(self, person_id):
        async def load():
            entry = self._profiles.get(person_id)
            if not self._fresh(entry):
                profile = await self.source.profile(person_id)
                entry = (self.clock(), profile)
                self._profiles[person_id] = entry
                self.last_updated = datetime.now().astimezone()
            return entry[1]
        return await self._shared(('profile', person_id), load)

    async def export(self, *args, **kwargs):
        return await self.source.export(*args, **kwargs)

    async def close(self):
        if self._pending:
            await asyncio.gather(*list(self._pending.values()), return_exceptions=True)
        self._days.clear()
        self._people.clear()
        self._profiles.clear()
        self.last_updated = None
        await self.source.close()
