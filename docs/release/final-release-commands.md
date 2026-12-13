# Prepared release commands

The technical lead confirmed AASA as the registered team name. Execute these commands after the team has committed and reviewed the required academic records, verified the final application and package, and explicitly authorized tagging and publication.

Use a clean release checkout in PowerShell. Set `$approvedCommit` to the actual full release SHA after merge, `$windowsZip` to the verified build artifact, `$verifiedHash` to its independently checked SHA-256 and `$approvedReleaseNotes` to the reviewed notes file. The current ZIP was built from `8d9d888`. Reuse it only if the approved commit has identical executable inputs and the independent run accepts that exact checksum.

```powershell
git switch main
git fetch --no-tags origin
git merge --ff-only origin/main
if ($LASTEXITCODE -ne 0) { throw 'Main did not fast-forward.' }
if ((git rev-parse HEAD) -ne $approvedCommit) { throw 'Unexpected release commit.' }
if (git status --porcelain) { throw 'The release working tree needs review.' }
$actualHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $windowsZip -ErrorAction Stop).Hash.ToLowerInvariant()
if ($actualHash -ne $verifiedHash.ToLowerInvariant()) { throw 'Windows ZIP checksum mismatch.' }

git tag -a v1.0.0 $approvedCommit -m 'StudyForge 1.0.0'
if ($LASTEXITCODE -ne 0) { throw 'Version tag failed.' }
git tag -a ias-final $approvedCommit -m 'StudyForge combined IAS submission'
if ($LASTEXITCODE -ne 0) { throw 'IAS tag failed.' }
if ((git rev-parse 'v1.0.0^{commit}') -ne (git rev-parse 'ias-final^{commit}')) {
    throw 'Both tags must resolve to the same commit.'
}
git archive --format=zip --output=combined_aasa_studyforge.zip v1.0.0
if ($LASTEXITCODE -ne 0) { throw 'Combined archive failed.' }
git archive --format=zip --output=CS3110_AASA_FP.zip v1.0.0
if ($LASTEXITCODE -ne 0) { throw 'CS 3110 archive failed.' }
```

Open each source ZIP from a fresh directory and confirm that it contains the approved source, manuscript, required academic records, scans and all four CS 3110 evidence files. Inspect the file list and actual contents for keys, credentials, databases, logs, caches, virtual environments, executable build output, recordings and private records. Verify the clean-machine acceptance record and the final commit's hosted CI before publication. The Windows ZIP is a separate release asset.

After manual acceptance, run the entire publication block together. Keep `$verifiedHash` set to the independently approved SHA-256. The block checks the ZIP before pushing tags and writes its checksum manifest. It checks both files again immediately before uploading them.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $zipPath = (Resolve-Path -LiteralPath $windowsZip).ProviderPath
    $checksums = Join-Path (Split-Path -Parent $zipPath) 'SHA256SUMS.txt'
    $checkWindowsZip = {
        $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $zipPath).Hash.ToLowerInvariant()
        if ($hash -ne $verifiedHash) { throw 'Windows ZIP checksum mismatch.' }
        "$hash  $(Split-Path -Leaf $zipPath)"
    }

    $checksumLine = & $checkWindowsZip
    [IO.File]::WriteAllText($checksums, "$checksumLine`n")

    git push --atomic origin refs/tags/v1.0.0 refs/tags/ias-final
    if ($LASTEXITCODE -ne 0) { throw 'Tag publication failed.' }

    $checksumLine = & $checkWindowsZip
    if ([IO.File]::ReadAllText($checksums) -cne "$checksumLine`n") {
        throw 'SHA256SUMS.txt does not match the verified Windows ZIP.'
    }
    gh release create v1.0.0 --verify-tag --title 'StudyForge 1.0.0' --notes-file $approvedReleaseNotes $zipPath $checksums
    if ($LASTEXITCODE -ne 0) { throw 'Release creation failed.' }
}
```

Record against the released revision, upload the actual videos as Unlisted, add the real links in the permitted README-only commit and retain the exact classroom archives.
