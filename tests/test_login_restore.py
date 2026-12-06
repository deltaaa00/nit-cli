# SPDX-License-Identifier: Apache-2.0
from unittest.mock import AsyncMock, Mock, patch
import pytest
from textual.widgets import Checkbox, Input
from nit_tui.app import DiaryApp
from nit_tui.data import DemoSource
from nit_tui.settings import LoginSettings

CREDENTIALS = {'email': 'synthetic@example.test', 'password': 'synthetic-password'}


def configured_app(auto_connect=True):
    app = DiaryApp(login=True, auto_connect=auto_connect)
    app.vault = Mock()
    app.vault.load.return_value = CREDENTIALS.copy()
    app.login_settings = Mock()
    app.login_settings.reconnect_enabled.return_value = True
    return app


async def test_restart_restores_remembered_login_and_opens_real_mode():
    app = configured_app()
    live = DemoSource()  # Synthetic backend standing in for an authenticated client.
    live.demo = False
    with patch('nit_tui.app.LiveSource.connect', new=AsyncMock(return_value=live)) as connect:
        async with app.run_test() as pilot:
            await pilot.pause(.5)
            connect.assert_awaited_once_with(CREDENTIALS['email'], CREDENTIALS['password'], force=False)
            assert not app.source.demo
            assert app.view == 'Diary'
            assert app.days
            assert app.query_one('#password', Input).value == ''
            app.vault.save.assert_called_once_with(CREDENTIALS['email'], CREDENTIALS['password'])
            app.login_settings.set_reconnect.assert_called_with(True)


async def test_explicit_login_prefills_without_connecting():
    app = configured_app(auto_connect=False)
    with patch('nit_tui.app.LiveSource.connect', new=AsyncMock()) as connect:
        async with app.run_test() as pilot:
            await pilot.pause(.2)
            connect.assert_not_awaited()
            assert app.query_one('#email', Input).value == CREDENTIALS['email']
            assert app.query_one('#remember', Checkbox).value
            app.show_view('Diary')
            await pilot.pause()
            assert app.days == []  # Never substitute demo records for real data.


async def test_failed_restore_stays_on_login_without_demo_fallback():
    app = configured_app()
    with patch('nit_tui.app.LiveSource.connect', new=AsyncMock(side_effect=RuntimeError('failure'))):
        async with app.run_test() as pilot:
            await pilot.pause(.3)
            assert app.view == 'Login'
            assert app.days == []
            app.vault.save.assert_not_called()


async def test_demo_never_reads_credentials_or_connects():
    app = DiaryApp()
    app.vault = Mock()
    with patch('nit_tui.app.LiveSource.connect', new=AsyncMock()) as connect:
        async with app.run_test() as pilot:
            await pilot.pause(.2)
            assert app.days
            app.vault.load.assert_not_called()
            connect.assert_not_awaited()


def test_startup_preference_contains_no_secrets(tmp_path):
    settings = LoginSettings(tmp_path)
    assert not settings.reconnect_enabled()
    settings.set_reconnect(True)
    assert settings.reconnect_enabled()
    assert settings.path.read_text() == '{"reconnect": true}'
    assert settings.path.stat().st_mode & 0o777 == 0o600
    settings.set_reconnect(False)
    assert not settings.reconnect_enabled()
    settings.path.write_text('invalid')
    assert not settings.reconnect_enabled()


@pytest.mark.parametrize('args, expected', [([], (True, True)), (['--login'], (True, False)), (['--demo'], (False, False))])
def test_launch_mode(args, expected):
    from nit_tui.__main__ import main
    with patch('sys.argv', ['nit-tui', *args]), patch('nit_tui.__main__.DiaryApp') as app:
        main()
        app.assert_called_once_with(login=expected[0], auto_connect=expected[1])
        app.return_value.run.assert_called_once()


async def test_new_account_forces_login_and_unchecking_remember_disables_restore():
    app = configured_app(auto_connect=False)
    live = DemoSource()
    live.demo = False
    with patch('nit_tui.app.LiveSource.connect', new=AsyncMock(return_value=live)) as connect:
        async with app.run_test() as pilot:
            await pilot.pause(.2)
            app.query_one('#email', Input).value = 'other-synthetic@example.test'
            app.query_one('#remember', Checkbox).value = False
            app.login_action('sign-in')
            await pilot.pause(.4)
            connect.assert_awaited_once_with('other-synthetic@example.test', CREDENTIALS['password'], force=True)
            app.vault.forget.assert_called_once()
            app.vault.save.assert_not_called()
            app.login_settings.set_reconnect.assert_called_with(False)
            assert app.view == 'Diary'
            assert not app.source.demo


async def test_unavailable_keychain_does_not_enable_automatic_login():
    app = configured_app(auto_connect=False)
    app.vault.save.side_effect = RuntimeError('secure store unavailable')
    live = DemoSource()
    live.demo = False
    with patch('nit_tui.app.LiveSource.connect', new=AsyncMock(return_value=live)):
        async with app.run_test() as pilot:
            await pilot.pause(.2)
            app.login_action('sign-in')
            await pilot.pause(.4)
            app.login_settings.set_reconnect.assert_called_once_with(False)
            assert not app.source.demo
            assert app.query_one('#password', Input).value == ''
