# SPDX-License-Identifier: Apache-2.0
"""Encrypted credentials; random encryption key stays in the OS vault."""
import json
import os
from pathlib import Path
import hashlib
import keyring
from cryptography.fernet import Fernet


class CredentialVault:
    def __init__(self, root):
        self.path = Path(root) / ".sessions" / "credentials.enc"
        self.account = hashlib.sha256(str(Path(root).resolve()).encode()).hexdigest()

    def _key(self, create=False):
        # Reject plaintext/file and null backends; use only platform secure stores.
        backend = keyring.get_keyring()
        module = type(backend).__module__
        if not module.startswith(("keyring.backends.macOS", "keyring.backends.Windows", "keyring.backends.SecretService")):
            raise RuntimeError("Secure OS credential storage is unavailable")
        key = keyring.get_password("nit-tui", self.account)
        if key is None and create:
            key = Fernet.generate_key().decode()
            keyring.set_password("nit-tui", self.account, key)
        if key is None:
            raise RuntimeError("Encryption key not found")
        return key.encode()

    def load(self):
        if not self.path.exists():
            return None
        return json.loads(Fernet(self._key()).decrypt(self.path.read_bytes()))

    def save(self, email, password):
        encrypted = Fernet(self._key(create=True)).encrypt(json.dumps(
            {"email": email, "password": password}).encode())
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "wb") as output:
            output.write(encrypted)
        temporary.replace(self.path)

    def forget(self):
        self.path.unlink(missing_ok=True)
        try:
            keyring.delete_password("nit-tui", self.account)
        except keyring.errors.PasswordDeleteError:
            pass
