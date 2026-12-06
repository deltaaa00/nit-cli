# SPDX-License-Identifier: Apache-2.0
from unittest.mock import patch
import pytest
from cryptography.fernet import Fernet, InvalidToken
from nit_tui.vault import CredentialVault


def test_encrypted_credentials_roundtrip_and_tamper(tmp_path):
    vault = CredentialVault(tmp_path)
    key = Fernet.generate_key()
    with patch.object(vault, '_key', return_value=key):
        vault.save('synthetic@example.test', 'synthetic-secret')
        encrypted = vault.path.read_bytes()
        assert b'synthetic' not in encrypted
        assert vault.path.stat().st_mode & 0o777 == 0o600
        assert vault.load() == {'email': 'synthetic@example.test', 'password': 'synthetic-secret'}
        vault.path.write_bytes(encrypted[:-5] + b'xxxxx')
        with pytest.raises(InvalidToken):
            vault.load()


def test_missing_vault_never_writes_plaintext(tmp_path):
    vault = CredentialVault(tmp_path)
    with patch.object(vault, '_key', side_effect=RuntimeError('No secure backend')):
        with pytest.raises(RuntimeError):
            vault.save('synthetic@example.test', 'secret')
    assert not vault.path.exists()
