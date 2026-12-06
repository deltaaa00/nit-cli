# SPDX-License-Identifier: Apache-2.0
"""Non-secret startup preference. Credentials are kept in CredentialVault."""
import json
import os
from pathlib import Path


class LoginSettings:
    def __init__(self, root):
        self.path = Path(root) / '.sessions' / 'preferences.json'

    def reconnect_enabled(self):
        try:
            return json.loads(self.path.read_text()).get('reconnect') is True
        except (OSError, ValueError, AttributeError):
            return False

    def set_reconnect(self, enabled):
        if not enabled and not self.path.exists():
            return
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = self.path.with_suffix('.tmp')
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, 'w') as output:
            json.dump({'reconnect': bool(enabled)}, output)
        temporary.replace(self.path)
