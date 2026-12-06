# SPDX-License-Identifier: Apache-2.0
"""Keep checkout data local and installed-package data in a writable user directory."""
import os
from pathlib import Path
import tomllib
from platformdirs import user_data_path


def data_root(source_root=None):
    override = os.environ.get('NIT_TUI_HOME')
    if override:
        return Path(override).expanduser().resolve()
    source_root = source_root or Path(__file__).resolve().parent.parent
    try:
        project = tomllib.loads((source_root / 'pyproject.toml').read_text())['project']
        if project.get('name') == 'nit-tui':
            return source_root
    except (OSError, ValueError, KeyError):
        pass
    return user_data_path('nit-tui', appauthor=False)
