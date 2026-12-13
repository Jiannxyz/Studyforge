"""Exercise the documented PowerShell publication block with disposable ZIPs."""

import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path
from zipfile import ZipFile

import pytest

RUNBOOK = Path(__file__).resolve().parents[1] / "docs/release/final-release-commands.md"
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")

HARNESS = r"""
Set-Location -LiteralPath $env:QA_RELEASE_DIRECTORY
$windowsZip = 'fictional Windows candidate.zip'
$verifiedHash = $env:QA_RELEASE_APPROVED_HASH
$approvedReleaseNotes = 'fictional release notes.md'

function git {
    if ($args[0] -cne 'push') { throw 'Unexpected git command in publication block.' }
    Write-Output 'tag push called'
    $global:LASTEXITCODE = 0
    switch ($env:QA_RELEASE_SCENARIO) {
        'zip-changed-after-push' { [IO.File]::AppendAllText($zipPath, 'changed') }
        'manifest-changed-after-push' { [IO.File]::WriteAllText($checksums, 'stale manifest') }
        'manifest-missing-after-push' { [IO.File]::Delete($checksums) }
        'tag-push-failed' { $global:LASTEXITCODE = 1 }
    }
}

function gh {
    if ($args[0] -cne 'release' -or $args[1] -cne 'create') {
        throw 'Unexpected gh command in publication block.'
    }
    if ($args[-2] -cne (Join-Path $env:QA_RELEASE_DIRECTORY $windowsZip) -or
        $args[-1] -cne (Join-Path $env:QA_RELEASE_DIRECTORY 'SHA256SUMS.txt')) {
        throw 'Release did not receive the checked ZIP and manifest paths.'
    }
    Write-Output 'release upload called'
    $global:LASTEXITCODE = 0
}
"""


@pytest.mark.skipif(POWERSHELL is None, reason="requires PowerShell to run the release procedure")
@pytest.mark.parametrize(
    ("scenario", "tag_push", "error"),
    [
        ("approved", True, None),
        ("zip-changed-before-push", False, "Windows ZIP checksum mismatch."),
        ("zip-missing", False, "Cannot find path"),
        ("manifest-unwritable", False, "WriteAllText"),
        ("zip-changed-after-push", True, "Windows ZIP checksum mismatch."),
        ("manifest-changed-after-push", True, "SHA256SUMS.txt does not match"),
        ("manifest-missing-after-push", True, "ReadAllText"),
        ("tag-push-failed", True, "Tag publication failed."),
    ],
)
def test_windows_release_publication_checks_approved_artifacts(tmp_path, scenario, tag_push, error):
    package = tmp_path / "fictional Windows candidate.zip"
    manifest = tmp_path / "SHA256SUMS.txt"
    with ZipFile(package, "w") as archive:
        archive.writestr("StudyForge/sample.txt", "Fictional package contents")
    approved_hash = hashlib.sha256(package.read_bytes()).hexdigest()
    manifest.write_text("earlier checksum\n", encoding="ascii")

    if scenario == "zip-changed-before-push":
        with ZipFile(package, "a") as archive:
            archive.writestr("StudyForge/extra.txt", "Fictional changed package contents")
    elif scenario == "zip-missing":
        package.unlink()
    elif scenario == "manifest-unwritable":
        manifest.unlink()
        manifest.mkdir()

    blocks = re.findall(
        r"^```powershell\n(.*?)^```$", RUNBOOK.read_text(encoding="utf-8"), re.M | re.S
    )
    (publication,) = (block for block in blocks if "gh release create" in block)
    script = tmp_path / "exercise-publication.ps1"
    script.write_text(f"{HARNESS}\n{publication}", encoding="utf-8")
    # Windows PowerShell can pick up incompatible PowerShell 7 modules through Python.
    environment = {
        name: value for name, value in os.environ.items() if name.upper() != "PSMODULEPATH"
    }
    environment.update(
        QA_RELEASE_DIRECTORY=str(tmp_path),
        QA_RELEASE_SCRIPT=str(script),
        QA_RELEASE_APPROVED_HASH=approved_hash.upper(),
        QA_RELEASE_SCENARIO=scenario,
    )
    result = subprocess.run(
        [
            POWERSHELL,
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "& ([scriptblock]::Create([IO.File]::ReadAllText($env:QA_RELEASE_SCRIPT)))",
        ],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
    )

    output = result.stdout.splitlines()
    assert ("tag push called" in output) == tag_push, result.stderr
    if error is None:
        assert result.returncode == 0, result.stderr
        assert output == ["tag push called", "release upload called"]
        actual_hash = hashlib.sha256(package.read_bytes()).hexdigest()
        assert actual_hash == approved_hash
        assert manifest.read_bytes() == f"{actual_hash}  {package.name}\n".encode("ascii")
    else:
        assert result.returncode != 0
        assert error in result.stderr
        assert "release upload called" not in output
