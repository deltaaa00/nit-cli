# SPDX-License-Identifier: Apache-2.0
from nit_tui.paths import data_root


def test_checkout_uses_repository_data_directory(tmp_path, monkeypatch):
    monkeypatch.delenv('NIT_TUI_HOME', raising=False)
    (tmp_path / 'pyproject.toml').write_text('[project]\nname = "nit-tui"\n')
    assert data_root(tmp_path) == tmp_path


def test_installed_package_uses_user_directory_without_writing(tmp_path, monkeypatch):
    monkeypatch.delenv('NIT_TUI_HOME', raising=False)
    destination = tmp_path / 'user-data'
    monkeypatch.setattr('nit_tui.paths.user_data_path', lambda *args, **kwargs: destination)
    assert data_root(tmp_path / 'site-packages') == destination
    assert not destination.exists()


def test_explicit_data_directory_overrides_checkout(tmp_path, monkeypatch):
    destination = tmp_path / 'chosen-data'
    monkeypatch.setenv('NIT_TUI_HOME', str(destination))
    assert data_root(tmp_path) == destination
    assert not destination.exists()
