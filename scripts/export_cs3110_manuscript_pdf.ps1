param(
    [string]$Root = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = 'Stop'
$docs = Join-Path $Root 'docs'
$docx = Join-Path $docs 'CS3110_AASA_Capstone_Manuscript.docx'
$pdf = Join-Path $docs 'CS3110_AASA_Capstone_Manuscript.pdf'

if (-not (Test-Path -LiteralPath $docx)) {
    throw "Manuscript DOCX is unavailable: $docx"
}
if (Test-Path -LiteralPath $pdf) {
    throw "PDF already exists. Inspect or archive it before exporting again."
}

$word = $null
$document = $null
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($docx, $false, $true)
    # SaveAs2 uses Word's reliable fixed-format save path for this table-rich
    # manuscript. It preserves the DOCX because the source is opened read-only.
    $document.SaveAs2($pdf, 17)
}
finally {
    if ($null -ne $document) {
        $document.Close(0)
    }
    if ($null -ne $word) {
        $word.Quit()
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
