"""Operate StudyForge backup and offline recovery from a local terminal."""

import argparse
import sys
import warnings
from getpass import GetPassWarning, getpass
from pathlib import Path

from desktop_lifecycle import DesktopLifecycle, DesktopPhase
from security.accounts import build_accounts
from security.keys import load_recovery_keys
from security.recovery import DATABASE_FILENAME, restore_archive
from services.account_port import AuditVerificationStatus, DesktopAccounts
from services.application_errors import ApplicationError, PersistenceError


def main() -> int:
    """Run the requested recovery command and return its exit status."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup", help="Back up an existing installation")
    backup.add_argument("--data-dir", type=Path, required=True)
    backup.add_argument("--output", type=Path, required=True)
    restore = commands.add_parser("restore", help="Restore to a new data directory")
    restore.add_argument("--archive", type=Path, required=True)
    restore.add_argument("--target", type=Path, required=True)
    restore.add_argument("--key-file", type=Path)
    audit = commands.add_parser("verify-audit", help="Verify an installation as an Auditor")
    audit.add_argument("--data-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "backup":
            accounts, password = _sign_in(args.data_dir / DATABASE_FILENAME, "Administrator")
            try:
                result = accounts.create_backup(args.output, confirmation=password)
            finally:
                accounts.sign_out()
        elif args.command == "restore":
            result = restore_archive(args.archive, args.target, load_recovery_keys(args.key_file))
        else:
            accounts, _ = _sign_in(args.data_dir / DATABASE_FILENAME, "Auditor")
            report = None
            try:
                report = accounts.verify_audit_detailed()
            finally:
                try:
                    accounts.sign_out()
                except ApplicationError:
                    if report is None or report.status is AuditVerificationStatus.VERIFIED:
                        raise
                    print("StudyForge could not finish closing the audit session.", file=sys.stderr)
            if report.status is not AuditVerificationStatus.VERIFIED:
                raise PersistenceError(report.message)
            result = "Audit chain and checkpoint verified."
    except (ApplicationError, EOFError, KeyboardInterrupt) as error:
        print(str(error) or "Recovery command cancelled.", file=sys.stderr)
        return 1
    print(result)
    return 0


def _sign_in(database: Path, role: str) -> tuple[DesktopAccounts, str]:
    if not database.is_file():
        raise PersistenceError("Choose an existing StudyForge data directory.")
    lifecycle = DesktopLifecycle(build_accounts, database=database)
    if lifecycle.start() is not DesktopPhase.SIGN_IN_REQUIRED or lifecycle.accounts is None:
        raise PersistenceError(lifecycle.error or "Set up StudyForge before running this command.")
    accounts = lifecycle.accounts
    username = input(f"{role} username: ").strip()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = getpass(f"{role} password (input hidden): ")
    except GetPassWarning as error:
        raise PersistenceError(
            "Open an interactive terminal with hidden password input."
        ) from error
    accounts.sign_in(username=username, password=password)
    return accounts, password


if __name__ == "__main__":
    sys.exit(main())
