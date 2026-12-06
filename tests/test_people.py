# SPDX-License-Identifier: Apache-2.0
from unittest.mock import AsyncMock
from textual.widgets import DataTable, Input, Static
from nit_tui.app import DiaryApp
from nit_tui.cache import CachedSource
from nit_tui.data import DemoSource
from nit_tui.people import address_text


async def test_people_hide_dates_and_show_selected_contacts_without_refetch():
    demo = DemoSource()
    demo.profile = AsyncMock(wraps=demo.profile)
    app = DiaryApp()
    app.source = CachedSource(demo)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause(.2)
        # People lists do not validate or use the hidden diary period.
        app.query_one('#start', Input).value = 'invalid'
        app.show_view('My Class')
        await pilot.pause(.25)
        assert not app.query_one('#period').display
        assert not app.query_one('#previous-month').display
        table = app.query_one('#table', DataTable)
        assert table.row_count == 12
        assert table.cursor_type == 'row'
        details = str(app.query_one('#details', Static).render())
        assert 'Demo Student 01' in details
        assert 'student1@example.test' in details
        assert 'Example City' in details
        assert 'Phone: Not provided' in details
        table.focus()
        await pilot.press('down', 'enter')
        await pilot.pause(.2)
        assert 'Demo Student 02' in str(app.query_one('#details', Static).render())
        assert demo.profile.await_count == 1
        await pilot.press('enter')
        await pilot.pause(.1)
        assert demo.profile.await_count == 1
        app.show_view('Teachers')
        await pilot.pause(.2)
        assert not app.query_one('#period').display
        assert table.row_count == 3
        details = str(app.query_one('#details', Static).render())
        assert 'Alex Morgan' in details
        assert 'teacher1@example.test' in details
        assert 'School Lane' in details
        # A mouse selection updates the same lower pane and loads that profile once.
        await pilot.click('#table', offset=(5, 2))
        await pilot.pause(.2)
        assert 'Jamie Taylor' in str(app.query_one('#details', Static).render())
        assert demo.profile.await_count == 2
        app.show_view('Reports')
        assert app.query_one('#period').display


def test_address_format_uses_only_address_fields():
    assert address_text({'city': 'Example City', 'street': 'Main', 'building': '2',
                         'private_extra': 'not shown'}) == 'Example City, Main, 2'
    assert address_text(None) == ''
    assert address_text('  Example address  ') == 'Example address'
