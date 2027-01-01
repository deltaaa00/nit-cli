# SPDX-License-Identifier: Apache-2.0
from datetime import date, timedelta
from unittest.mock import patch
import zipfile
import pytest
from textual.widgets import DataTable, Input, Static
from nit_tui.app import DiaryApp
from nit_tui.data import DemoSource, school_start, period


def test_school_year_and_validation():
    assert school_start(date(2026, 1, 1)) == date(2025, 9, 1)
    assert school_start(date(2026, 9, 1)) == date(2026, 9, 1)
    with pytest.raises(ValueError):
        period('2026-12-01', '2026-01-01')


async def test_demo_navigation_and_details():
    with patch('nit_tui.data.LiveSource.connect', side_effect=AssertionError('No API in demo')):
        app = DiaryApp()
        async with app.run_test(size=(130, 42)) as pilot:
            await pilot.pause(.3)
            app.show_view('Grades')
            await pilot.pause(.1)
            table = app.query_one('#table', DataTable)
            assert table.row_count == 5
            assert table.fixed_columns == 1
            table.focus()
            # The rolling seven-day window can start on a weekend.
            start, _ = app.dates()
            offset = 7 - start.weekday() if start.weekday() >= 5 else 0
            await pilot.press(*(['right'] * (1 + offset)), 'enter')
            await pilot.pause()
            assert 'Topic:' in str(app.query_one('#details', Static).render())
            app.show_view('Homework')
            assert table.row_count > 0
            app.query_one('#search', Input).value = 'nonexistent'
            await pilot.pause()
            assert table.row_count == 0
            app.show_view('Reports')
            assert app.query_one('#start', Input).value == school_start().isoformat()
            app.show_view('Login')
            assert app.query_one('#password', Input).password


@pytest.mark.parametrize('kind', ['summary', 'detailed', 'combo'])
@pytest.mark.parametrize('style', ['simple', 'styled'])
async def test_demo_exports(tmp_path, kind, style):
    path = tmp_path / f'{kind}-{style}.xlsx'
    await DemoSource().export(date(2026, 11, 30), date(2026, 12, 4), path, kind, style)
    assert zipfile.is_zipfile(path)
    with zipfile.ZipFile(path) as workbook:
        xml = workbook.read('xl/sharedStrings.xml').decode()
        assert 'Mathematics' in xml
        if kind == 'combo':
            assert 'xl/worksheets/sheet3.xml' in workbook.namelist()


async def test_switching_views_reuses_requests_and_restores_diary_period():
    from unittest.mock import AsyncMock
    from nit_tui.cache import CachedSource
    demo = DemoSource()
    demo.days = AsyncMock(wraps=demo.days)
    demo.people = AsyncMock(wraps=demo.people)
    app = DiaryApp()
    app.source = CachedSource(demo)
    async with app.run_test(size=(130, 42)) as pilot:
        await pilot.pause(.25)
        from nit_tui.diary import monday
        week_start = monday(app.selected_day)
        app.query_one('#start', Input).value = week_start.isoformat()
        app.query_one('#end', Input).value = (week_start + timedelta(days=5)).isoformat()
        start = app.query_one('#start', Input).value
        for name in ('Grades', 'Homework', 'Schedule', 'Diary'):
            app.show_view(name)
            await pilot.pause(.1)
        assert demo.days.await_count == 1
        for name in ('My Class', 'Teachers', 'My Class', 'Teachers'):
            app.show_view(name)
            await pilot.pause(.2)
        assert demo.people.await_count == 2
        assert app.query_one('#table', DataTable).row_count == 3
        app.show_view('Reports')
        assert app.query_one('#start', Input).value == school_start().isoformat()
        app.show_view('Diary')
        await pilot.pause(.1)
        assert app.query_one('#start', Input).value == start
        assert demo.days.await_count == 1
