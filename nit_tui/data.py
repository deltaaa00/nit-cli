# SPDX-License-Identifier: Apache-2.0
"""Data adapters. Demo never connects to NIT."""
import asyncio
from datetime import date, timedelta
from types import SimpleNamespace

from .paths import data_root

ROOT = data_root()


def school_start(today=None):
    today = today or date.today()
    return date(today.year if today.month >= 9 else today.year - 1, 9, 1)


def period(start, end):
    start, end = date.fromisoformat(start), date.fromisoformat(end)
    if start > end:
        raise ValueError("Start date must be on or before end date.")
    if (end - start).days > 366:
        raise ValueError("Choose a period of at most 367 days.")
    return start, end


def demo_days(start, end):
    from nit_tools.models import DiaryDay
    result = []
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        lessons = []
        if day.weekday() < 5:
            for n, subject in enumerate(("Mathematics", "English", "History", "Physics", "Literature"), 1):
                grades = [str(7 + (day.toordinal() + n) % 6)]
                if (day.toordinal() + n) % 3 == 0:
                    grades.append("12")
                lessons.append(dict(number=n, subject=subject,
                    homework=f"Complete exercise {day.day + n}. Read the next chapter.",
                    lessonContent=f"Unit {n}: practice and discussion",
                    marks=[dict(point=p, id=f"{day}-{n}-{i}") for i, p in enumerate(grades)],
                    homeworkAttachments=[], isChecked=False, isRequiredToSubmit=False))
        result.append(DiaryDay.from_dict(dict(date=day.isoformat(), subjects=lessons, isDayOff=not lessons)))
    return result


class DemoSource:
    demo = True

    async def days(self, start, end, refresh=False):
        await asyncio.sleep(0.08)
        return demo_days(start, end)

    async def people(self, teachers=False):
        await asyncio.sleep(0.08)
        if teachers:
            return [SimpleNamespace(id=f'teacher-{i}', full_name=name, subjects=[subject],
                email=f'teacher{i}@example.test', phone='+1 202-555-01' + f'{i:02}',
                school_name='Demo School', address={'city': 'Example City', 'street': 'School Lane', 'building': str(i)},
                roles=['Teacher']) for i, (name, subject) in enumerate(
                    (("Alex Morgan", "Mathematics"), ("Jamie Taylor", "English"), ("Sam Reed", "History")), 1)]
        return [SimpleNamespace(id=f'student-{i}', full_name=f'Demo Student {i:02}',
                class_name='8A (synthetic)', email=f'student{i}@example.test', phone=None,
                school_name='Demo School', address={'city': 'Example City'}, roles=['Student'])
                for i in range(1, 13)]

    async def profile(self, person_id):
        return next(person for person in await self.people(person_id.startswith('teacher-')) if person.id == person_id)

    async def export(self, start, end, path, report_type, style):
        from nit_tools.reports import write_marks_report
        records = [record for day in demo_days(start, end) for record in day.marks]
        return await asyncio.to_thread(write_marks_report, records, start, end, path,
                                       report_type=report_type, style=style)

    async def close(self):
        pass


class LiveSource:
    demo = False

    def __init__(self, client):
        self.client = client

    @classmethod
    async def connect(cls, email, password, *, force=False):
        from nit_tools import AsyncNITClient
        client = await AsyncNITClient.connect(email=email, password=password,
            require_class_id=True, headless=True, force=force, auth_file=str(ROOT / ".nit-auth.json"),
            cache_dir=str(ROOT / ".nit-cache"), cache_ttl=86400, timeout=30)
        try:
            # A new sign-in starts a fresh data session, including disk cache.
            await client.clear_cache()
        except BaseException:
            await client.aclose()
            raise
        return cls(client)

    async def days(self, start, end, refresh=False):
        if refresh:
            # Period helper has no refresh argument. clear_cache also clears disk cache.
            await self.client.clear_cache()
        return await self.client.get_days_between(start, end)

    async def people(self, teachers=False):
        group = self.client.my_class()
        return await (group.get_teachers() if teachers else group.get_students())

    async def profile(self, person_id):
        return await self.client.get_user(person_id)

    async def export(self, start, end, path, report_type, style):
        return await self.client.export_marks(start, end, path, report_type=report_type, style=style)

    async def close(self):
        await self.client.aclose()


def friendly_error(error):
    # Never interpolate exception messages: upstream exceptions may contain personal data.
    name = type(error).__name__
    return {
        "AuthenticationError": "Sign-in expired or failed. Restart and sign in again.",
        "LoginError": "Headless sign-in failed. Check credentials, student selection, and Chromium installation.",
        "AccessDeniedError": "Access denied for this account.",
        "RateLimitError": "Too many requests. Wait before refreshing.",
        "NetworkError": "Network unavailable or request timed out. Press r to retry.",
        "ServerError": "NIT is unavailable. Try again later.",
        "OSError": "Could not write the report. Check directory permissions.",
    }.get(name, "Operation failed. Check connection, dates, and account access; then retry.")
