param(
    [string]$Root = (Split-Path -Parent $PSScriptRoot),
    [Parameter(Mandatory = $true)]
    [string]$MermaidCli,
    [Parameter(Mandatory = $true)]
    [string]$BrowserPath
)

$ErrorActionPreference = 'Stop'
$renderer = (Resolve-Path -LiteralPath $MermaidCli).Path
$browser = (Resolve-Path -LiteralPath $BrowserPath).Path
$work = Join-Path ([IO.Path]::GetTempPath()) ("studyforge-mermaid-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
$inputs = Get-ChildItem -LiteralPath @(
    (Join-Path $Root 'docs/srs/diagrams'),
    (Join-Path $Root 'docs/architecture/diagrams')
) -Filter '*.mmd' -File | Sort-Object FullName
if (-not $inputs) { throw 'No Mermaid source files are available.' }

$blocks = foreach ($inputFile in $inputs) {
    '```mermaid'
    Get-Content -LiteralPath $inputFile.FullName -Encoding UTF8
    '```'
    ''
}
$utf8 = [Text.UTF8Encoding]::new($false)
$inputPage = Join-Path $work 'source.md'
$outputPage = Join-Path $work 'render.md'
$profile = Join-Path $work 'browser.json'
[IO.File]::WriteAllLines($inputPage, [string[]]$blocks, $utf8)
[IO.File]::WriteAllText($profile, (@{
    executablePath = $browser
    args = @('--disable-gpu')
    protocolTimeout = 60000
} | ConvertTo-Json), $utf8)

& $renderer -i $inputPage -o $outputPage -e png -p $profile -j 1 -s 2 --size 1160 --backgroundColor white
if ($LASTEXITCODE -ne 0) { throw "Mermaid CLI failed. Intermediates are in $work." }
for ($index = 0; $index -lt $inputs.Count; $index++) {
    $png = Join-Path $work ("render-{0}.png" -f ($index + 1))
    if (-not (Test-Path -LiteralPath $png -PathType Leaf)) { throw "Missing rendered diagram $png." }
}
for ($index = 0; $index -lt $inputs.Count; $index++) {
    $png = Join-Path $work ("render-{0}.png" -f ($index + 1))
    Copy-Item -LiteralPath $png -Destination ([IO.Path]::ChangeExtension($inputs[$index].FullName, '.png'))
}
