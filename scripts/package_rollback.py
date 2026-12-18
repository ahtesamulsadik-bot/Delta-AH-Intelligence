"""Verified, recoverable directory-slot activation and rollback for Delta packages.

The deployment root must contain only the fixed slots: candidate, current, previous.
Stop the Delta process before activation on Windows so open files cannot block renames.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import tempfile

from scripts.release_manifest import verify_manifest

JOURNAL = ".delta-deploy-journal.json"
RETIRED = ".delta-retired"
SWAP = ".delta-swap"


class DeploymentError(RuntimeError):
    pass


class PackageDeployment:
    def __init__(self, root):
        raw = Path(root).expanduser()
        if raw.is_symlink():
            raise DeploymentError("Deployment root cannot be a symlink.")
        raw.mkdir(parents=True, exist_ok=True)
        self.root = raw.resolve()
        if not self.root.is_dir():
            raise DeploymentError("Deployment root must be a directory.")

    def _slot(self, name):
        path = self.root / name
        if path.is_symlink():
            raise DeploymentError("Deployment slot cannot be a symlink.")
        try:
            path.resolve().relative_to(self.root)
        except ValueError as exc:
            raise DeploymentError("Deployment slot escapes its root.") from exc
        return path

    def _write_journal(self, operation, phase):
        target = self._slot(JOURNAL)
        fd, temporary = tempfile.mkstemp(prefix=".delta-journal-", dir=self.root)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump({"schema": 1, "operation": operation, "phase": phase}, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        except Exception:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise

    def _read_journal(self):
        path = self._slot(JOURNAL)
        if not path.exists():
            return None
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise DeploymentError("Deployment journal is corrupt; refusing changes.") from exc
        if not isinstance(value, dict) or value.get("schema") != 1:
            raise DeploymentError("Deployment journal is invalid; refusing changes.")
        allowed = {
            "activate": {"started", "previous_retired", "current_backed_up", "candidate_activated"},
            "rollback": {"started", "current_staged", "previous_activated"},
        }
        operation, phase = value.get("operation"), value.get("phase")
        if operation not in allowed or phase not in allowed[operation]:
            raise DeploymentError("Deployment journal is invalid; refusing changes.")
        return value

    def _verify_slot(self, name):
        path = self._slot(name)
        if path.is_symlink() or not path.is_dir():
            raise DeploymentError(f"Required package slot is missing or unsafe: {name}")
        try:
            verify_manifest(path)
        except Exception as exc:
            raise DeploymentError(f"Package verification failed for slot: {name}") from exc
        return path

    def activate(self):
        if self._read_journal() is not None:
            raise DeploymentError("An interrupted deployment must be recovered first.")
        candidate = self._verify_slot("candidate")
        current = self._slot("current")
        previous = self._slot("previous")
        retired = self._slot(RETIRED)
        if retired.exists() or self._slot(SWAP).exists():
            raise DeploymentError("A deployment recovery slot already exists.")
        if current.exists():
            self._verify_slot("current")
        if previous.exists():
            self._verify_slot("previous")
        self._write_journal("activate", "started")
        try:
            if previous.exists():
                os.replace(previous, retired)
            self._write_journal("activate", "previous_retired")
            if current.exists():
                os.replace(current, previous)
            self._write_journal("activate", "current_backed_up")
            os.replace(candidate, current)
            self._write_journal("activate", "candidate_activated")
            self._verify_slot("current")
            if retired.exists():
                shutil.rmtree(retired)
            self._slot(JOURNAL).unlink(missing_ok=True)
            return {"activated": True, "rollback_available": previous.is_dir()}
        except Exception:
            self.recover()
            raise

    def rollback(self):
        if self._read_journal() is not None:
            raise DeploymentError("An interrupted deployment must be recovered first.")
        current = self._verify_slot("current")
        previous = self._verify_slot("previous")
        swap = self._slot(SWAP)
        if swap.exists():
            raise DeploymentError("A rollback recovery slot already exists.")
        self._write_journal("rollback", "started")
        try:
            os.replace(current, swap)
            self._write_journal("rollback", "current_staged")
            os.replace(previous, current)
            self._write_journal("rollback", "previous_activated")
            os.replace(swap, previous)
            self._verify_slot("current")
            self._verify_slot("previous")
            self._slot(JOURNAL).unlink(missing_ok=True)
            return {"rolled_back": True}
        except Exception:
            self.recover()
            raise

    def recover(self):
        journal = self._read_journal()
        if journal is None:
            return {"recovered": False}
        operation, phase = journal["operation"], journal["phase"]
        current, previous = self._slot("current"), self._slot("previous")
        retired, swap = self._slot(RETIRED), self._slot(SWAP)
        candidate = self._slot("candidate")

        if operation == "activate":
            activated = (
                phase in {"current_backed_up", "candidate_activated"}
                and current.is_dir() and not candidate.exists()
            )
            if phase == "candidate_activated" and not current.is_dir():
                raise DeploymentError("Activated package is missing; refusing recovery.")
            if activated:
                self._verify_slot("current")
                if previous.is_dir():
                    self._verify_slot("previous")
                if retired.exists():
                    shutil.rmtree(retired)
            else:
                if not current.exists() and previous.is_dir():
                    os.replace(previous, current)
                if retired.is_dir() and not previous.exists():
                    os.replace(retired, previous)
                elif retired.exists():
                    shutil.rmtree(retired)
        else:
            if swap.is_dir():
                if current.is_dir() and not previous.exists():
                    self._verify_slot("current")
                    os.replace(swap, previous)
                elif not current.exists():
                    os.replace(swap, current)
                else:
                    raise DeploymentError("Rollback slots are ambiguous; refusing recovery.")
            elif not current.exists() and previous.is_dir():
                os.replace(previous, current)
            if current.is_dir():
                self._verify_slot("current")
            if previous.is_dir():
                self._verify_slot("previous")
        self._slot(JOURNAL).unlink(missing_ok=True)
        return {"recovered": True, "operation": operation, "phase": phase}


def main():
    parser = argparse.ArgumentParser(description="Verify and activate/rollback Delta package slots.")
    parser.add_argument("action", choices=("activate", "rollback", "recover"))
    parser.add_argument("--root", required=True, help="Deployment directory containing package slots.")
    args = parser.parse_args()
    manager = PackageDeployment(args.root)
    result = getattr(manager, args.action)()
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
