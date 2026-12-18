import tempfile
import unittest
from pathlib import Path

from core.memory.auth import OwnerAuthenticator
from core.security.vault import CredentialVault, CredentialVaultError


class CredentialVaultTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.auth = OwnerAuthenticator("owner_delta", self.root / "owner.auth")
        self.auth.initialize("correct horse battery staple 2026")
        self.session = self.auth.authenticate("correct horse battery staple 2026")
        self.path = self.root / "vault.enc"

    def tearDown(self):
        self.session.revoke()
        self.temp.cleanup()

    def test_secret_is_encrypted_and_survives_restart(self):
        vault = CredentialVault(self.path, owner_id="owner_delta",
                                sealer=self.session.sealer("vault"))
        vault.put("github", "ghp-very-secret-token", username="owner")
        self.assertNotIn(b"ghp-very-secret-token", self.path.read_bytes())
        reopened = CredentialVault(self.path, owner_id="owner_delta",
                                   sealer=self.session.sealer("vault"))
        self.assertEqual(reopened.get("github")["secret"], "ghp-very-secret-token")
        self.assertEqual(reopened.list_entries()[0]["name"], "github")
        self.assertNotIn("secret", reopened.list_entries()[0])

    def test_wrong_purpose_or_owner_cannot_open_vault(self):
        CredentialVault(self.path, owner_id="owner_delta",
                        sealer=self.session.sealer("vault"))
        with self.assertRaises(RuntimeError):
            CredentialVault(self.path, owner_id="owner_delta",
                            sealer=self.session.sealer("sync"))
        with self.assertRaises(RuntimeError):
            CredentialVault(self.path, owner_id="other",
                            sealer=self.session.sealer("vault"))

    def test_tampering_fails_closed(self):
        vault = CredentialVault(self.path, owner_id="owner_delta",
                                sealer=self.session.sealer("vault"))
        vault.put("mail", "mail-secret")
        raw = bytearray(self.path.read_bytes())
        raw[-1] ^= 1
        self.path.write_bytes(raw)
        with self.assertRaises(RuntimeError):
            CredentialVault(self.path, owner_id="owner_delta",
                            sealer=self.session.sealer("vault"))

    def test_invalid_names_and_oversized_secrets_are_rejected(self):
        vault = CredentialVault(self.path, owner_id="owner_delta",
                                sealer=self.session.sealer("vault"))
        for name in ("../token", "", "x" * 65):
            with self.assertRaises(CredentialVaultError):
                vault.put(name, "secret")
        with self.assertRaises(CredentialVaultError):
            vault.put("token", "x" * 8193)

    def test_delete_persists_without_leaking_secret(self):
        vault = CredentialVault(self.path, owner_id="owner_delta",
                                sealer=self.session.sealer("vault"))
        vault.put("service", "private-value")
        self.assertTrue(vault.delete("service"))
        self.assertFalse(vault.delete("service"))
        reopened = CredentialVault(self.path, owner_id="owner_delta",
                                   sealer=self.session.sealer("vault"))
        self.assertEqual(reopened.list_entries(), [])


if __name__ == "__main__":
    unittest.main()
