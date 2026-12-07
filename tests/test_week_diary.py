# SPDX-License-Identifier: Apache-2.0
import asyncio
from datetime import date, timedelta
from unittest.mock import AsyncMock, Mock, patch
from textual.widgets import Input, Static
from nit_tui.app import DiaryApp
from nit_tui.cache import CachedSource
from nit_tui.data import DemoSource, LiveSource
from nit_tui.diary import LessonCard, LessonDetails, WeekDiary, monday


async def test_diary_selects_each_day_without_refetch_and_moves_by_week():
    demo = DemoSource()
    demo.days = AsyncMock(wraps=demo.days)
    app = DiaryApp()
    app.source = CachedSource(demo)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause(.3)
        assert app.query_one('#diary').display
        assert not app.query_one('#table').display
        start = monday(app.selected_day)
        assert not app.query('#weekday-6')
        for index in range(6):
            await pilot.click(f'#weekday-{index}')
            await pilot.pause(.04)
            assert app.selected_day == start + timedelta(days=index)
            assert len(app.query(LessonCard)) == (5 if index < 5 else 0)
        assert 'Homework updated:' in str(app.query_one('#diary-day-heading', Static).render())
        assert demo.days.await_count == 1
        # Move forward one week, then return: the already fetched week is reused.
        await pilot.click('#next-month')
        await pilot.pause(.2)
        assert demo.days.await_count == 2
        await pilot.click('#previous-month')
        await pilot.pause(.1)
        assert demo.days.await_count == 2
        await pilot.click('#weekday-0')
        await pilot.pause(.1)
        card = app.query(LessonCard).first()
        card.focus()
        await pilot.press('enter')
        assert isinstance(app.screen, LessonDetails)
        await pilot.press('escape')
        assert not isinstance(app.screen, LessonDetails)


async def test_date_picker_search_and_keyboard_navigation():
    app = DiaryApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause(.2)
        app.query_one('#week-date', Input).value = '2026-12-01'
        app.open_diary_date()
        await pilot.pause(.25)
        assert app.selected_day == date(2026, 12, 1)
        diary = app.query_one('#diary', WeekDiary)
        diary.focus()
        await pilot.press('right')
        await pilot.pause(.1)
        assert app.selected_day == date(2026, 12, 2)
        await pilot.press('slash', 'm', 'a', 't', 'h')
        await pilot.pause()
        assert len(app.query(LessonCard)) == 1
        await pilot.press('escape')
        await pilot.pause()
        assert len(app.query(LessonCard)) == 5
        app.query_one('#week-date', Input).value = 'invalid'
        app.open_diary_date()
        assert app.selected_day == date(2026, 12, 2)


async def test_headless_connect_configuration():
    client = AsyncMock()
    with patch('nit_tools.AsyncNITClient.connect', new=AsyncMock(return_value=client)) as connect:
        await LiveSource.connect('synthetic@example.test', 'synthetic-password')
        assert connect.await_args.kwargs['headless'] is True
        assert connect.await_args.kwargs['require_class_id'] is True


async def test_login_spinner_remains_active_until_authentication_completes():
    app = DiaryApp(login=True)
    app.vault = Mock()
    app.vault.load.return_value = None
    app.login_settings = Mock()
    started, release = asyncio.Event(), asyncio.Event()
    live = DemoSource()
    live.demo = False

    async def authenticate(*args, **kwargs):
        started.set()
        await release.wait()
        return live

    with patch('nit_tui.app.LiveSource.connect', new=authenticate):
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause(.2)
            app.query_one('#email', Input).value = 'synthetic@example.test'
            app.query_one('#password', Input).value = 'synthetic-password'
            app.login_action('sign-in')
            await asyncio.wait_for(started.wait(), 2)
            await pilot.pause(.1)
            assert app.query_one('#login-progress').display
            assert app.query_one('#sign-in').disabled
            assert 'headless' in str(app.query_one('#login-stage', Static).render())
            assert app.busy
            release.set()
            await pilot.pause(.4)
            assert not app.query_one('#login-progress').display
            assert app.view == 'Diary'
            assert not app.source.demo
