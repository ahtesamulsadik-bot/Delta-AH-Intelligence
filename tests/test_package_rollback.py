import tempfile
import unittest
from pathlib import Path

from scripts.package_rollback import DeploymentError, PackageDeployment
from scripts.release_manifest import write_manifest


class PackageDeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "deploy"
        self.root.mkdir()
        self.manager = PackageDeployment(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def package(self, slot, version, content):
        path = self.root / slot
        path.mkdir()
        (path / "Delta.exe").write_bytes(content)
        write_manifest(path, version=version, commit_sha="a" * 40)
        return path

    def test_activate_preserves_previous_verified_package_and_rollback_swaps_back(self):
        self.package("current", "1.0.0", b"old")
        self.package("previous", "0.9.0", b"older")
        self.package("candidate", "1.1.0", b"new")
        self.assertEqual(self.manager.activate()["activated"], True)
        self.assertEqual((self.root / "current" / "Delta.exe").read_bytes(), b"new")
        self.assertEqual((self.root / "previous" / "Delta.exe").read_bytes(), b"old")
        self.assertEqual(self.manager.rollback()["rolled_back"], True)
        self.assertEqual((self.root / "current" / "Delta.exe").read_bytes(), b"old")
        self.assertEqual((self.root / "previous" / "Delta.exe").read_bytes(), b"new")

    def test_activation_rejects_tampered_candidate_without_touching_current(self):
        self.package("current", "1.0.0", b"old")
        candidate = self.package("candidate", "1.1.0", b"new")
        (candidate / "Delta.exe").write_bytes(b"tampered")
        with self.assertRaises(DeploymentError):
            self.manager.activate()
        self.assertEqual((self.root / "current" / "Delta.exe").read_bytes(), b"old")

    def test_recovery_finishes_interrupted_rollback(self):
        self.package("current", "1.1.0", b"new")
        self.package("previous", "1.0.0", b"old")
        current = self.root / "current"
        previous = self.root / "previous"
        swap = self.root / ".delta-swap"
        current.rename(swap)
        previous.rename(current)
        self.manager._write_journal("rollback", "current_staged")
        self.assertTrue(self.manager.recover()["recovered"])
        self.assertEqual((current / "Delta.exe").read_bytes(), b"old")
        self.assertEqual((previous / "Delta.exe").read_bytes(), b"new")

    def test_rollback_requires_both_verified_slots(self):
        self.package("current", "1.0.0", b"old")
        with self.assertRaises(DeploymentError):
            self.manager.rollback()

    def test_recovery_restores_previous_after_interrupted_activation(self):
        self.package("current", "1.0.0", b"old")
        self.package("previous", "0.9.0", b"older")
        self.package("candidate", "1.1.0", b"new")
        previous = self.root / "previous"
        current = self.root / "current"
        retired = self.root / ".delta-retired"
        previous.rename(retired)
        current.rename(previous)
        self.manager._write_journal("activate", "current_backed_up")
        # Simulate the crash window after current was moved to previous.
        self.assertTrue(self.manager.recover()["recovered"])
        self.assertEqual((current / "Delta.exe").read_bytes(), b"old")
        self.assertEqual((previous / "Delta.exe").read_bytes(), b"older")


if __name__ == "__main__":
    unittest.main()
