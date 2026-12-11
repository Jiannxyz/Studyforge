[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^[0-9a-fA-F]{40}$')]
    [string]$SourceCommit,
    [string]$SourceDirectory = (Join-Path $PSScriptRoot '..'),
    [string]$PythonExecutable = '.venv/Scripts/python.exe',
    [string]$OutputDirectory = (Join-Path $PSScriptRoot '../dist')
)

$ErrorActionPreference = 'Stop'
if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
    throw 'Run this script on Windows.'
}

$source = (Resolve-Path -LiteralPath $SourceDirectory).Path
$outputRoot = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
Push-Location -LiteralPath $source
try {
    $head = git rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $head -ne $SourceCommit) {
        throw 'Check out the approved source commit first.'
    }
    $changes = git status --porcelain --untracked-files=all
    if ($LASTEXITCODE -ne 0 -or $changes) {
        throw 'Build from a clean source checkout.'
    }
    $python = (Resolve-Path -LiteralPath $PythonExecutable).Path
    $flet = Join-Path (Split-Path -Parent $python) 'flet.exe'
    $version = & $python -c "import runpy; print(runpy.run_path('src/app_info.py')['VERSION'])"
    if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+$') {
        throw 'Could not read the application version.'
    }
    $tools = & $python -c "from importlib.metadata import version; print(version('flet-cli'), version('PyInstaller'))"
    if ($LASTEXITCODE -ne 0 -or $tools -ne '0.86.5 6.22.3') {
        throw 'Install the pinned Flet CLI and PyInstaller 6.22.3 in the build environment.'
    }

    $files = @(
        'data/schema.sql'
        'data/identity_schema.sql'
        'assets/models/learning-risk-v1.json'
        'assets/brand/crest-navy.svg'
        'assets/brand/crest-white.svg'
        'assets/brand/wordmark-navy.svg'
        'assets/brand/wordmark-white.svg'
        'assets/fonts/inter.ttf'
        'assets/fonts/inter-OFL.txt'
        'assets/fonts/merriweather.ttf'
        'assets/fonts/merriweather-OFL.txt'
        'assets/fonts/montserrat.ttf'
        'assets/fonts/montserrat-OFL.txt'
    )
    $addData = foreach ($file in $files) {
        if (-not (Test-Path -LiteralPath "src/$file" -PathType Leaf)) {
            throw "Missing required source file $file."
        }
        "src/${file}:$(Split-Path -Parent $file)"
    }

    $shortCommit = $SourceCommit.Substring(0, 12)
    $output = Join-Path $outputRoot "windows-$shortCommit"
    if (Test-Path -LiteralPath $output) {
        throw "Build output path already exists at $output."
    }
    New-Item -ItemType Directory -Path $output | Out-Null
    & $flet pack src/main.py --yes --onedir --name StudyForge --product-name StudyForge `
        --file-description 'StudyForge desktop study planner' --product-version $version `
        --file-version "$version.0" --distpath $output --add-data @addData
    if ($LASTEXITCODE -ne 0) { throw "Flet pack failed with exit code $LASTEXITCODE." }

    $bundle = Join-Path $output 'StudyForge'
    $exe = Get-Item -LiteralPath (Join-Path $bundle 'StudyForge.exe')
    if ($exe.VersionInfo.ProductVersion -ne $version) {
        throw 'The executable product version differs from the source version.'
    }
    foreach ($file in $files) {
        $original = Get-FileHash -Algorithm SHA256 -LiteralPath "src/$file"
        $bundled = Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $bundle "_internal/$file")
        if ($original.Hash -ne $bundled.Hash) { throw "Bundled asset differs from source: $file" }
    }
    $localData = Get-ChildItem -LiteralPath $bundle -File -Recurse | Where-Object {
        $_.Name -match '^(\.env($|\.)|\.studyforge-)' -or
        $_.Name -match '\.(db(-.*)?|sqlite(3)?(-.*)?|key|pfx|p12|bak|log)$'
    }
    if ($localData) { throw 'The bundle contains an unexpected local data or key file.' }

    $zip = Join-Path $output "StudyForge-$version-windows-x64-$shortCommit.zip"
    Compress-Archive -LiteralPath $bundle -DestinationPath $zip
    $digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash.ToLowerInvariant()
    "$digest  $([IO.Path]::GetFileName($zip))" | Set-Content -LiteralPath "$zip.sha256" -Encoding ascii
    Write-Output "Source commit $head"
    Write-Output "Archive $zip"
    Write-Output "SHA-256 $digest"
}
finally {
    Pop-Location
}
