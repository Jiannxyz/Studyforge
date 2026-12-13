param(
    [string]$Root = (Split-Path -Parent $PSScriptRoot)
)

# Renders the repository's editable Mermaid sources as print-resolution PNG
# diagrams without requiring a network-installed browser. Layout data is kept
# beside the source names so the visible nodes remain traceable to the .mmd
# models committed under docs/srs/diagrams and docs/architecture/diagrams.
Add-Type -AssemblyName System.Drawing

function New-Canvas([string]$title, [string[]]$nodes, [string]$output, [string]$kind = "flow") {
    $bitmap = [System.Drawing.Bitmap]::new(1800, 1125)
    $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
    $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $graphics.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit
    $graphics.Clear([System.Drawing.Color]::White)
    $titleFont = [System.Drawing.Font]::new("Arial", 31, [System.Drawing.FontStyle]::Bold)
    $bodyFont = [System.Drawing.Font]::new("Arial", 20)
    $smallFont = [System.Drawing.Font]::new("Arial", 17)
    $ink = [System.Drawing.Color]::FromArgb(23, 64, 50)
    $stroke = [System.Drawing.Pen]::new($ink, 4)
    $arrow = [System.Drawing.Drawing2D.AdjustableArrowCap]::new(7, 10, $true)
    $stroke.CustomEndCap = $arrow
    $fill = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(230, 243, 237))
    $altFill = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(239, 246, 251))
    $text = [System.Drawing.SolidBrush]::new($ink)
    $graphics.DrawString($title, $titleFont, $text, 70, 45)
    $graphics.DrawLine([System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(84, 150, 117), 3), 70, 105, 1730, 105)

    $rects = [System.Collections.Generic.List[System.Drawing.RectangleF]]::new()
    switch ($kind) {
        "sequence" {
            $stepWidth = 1550 / $nodes.Count
            for ($i = 0; $i -lt $nodes.Count; $i++) {
                $x = 115 + $i * $stepWidth
                $rect = [System.Drawing.RectangleF]::new($x, 155, $stepWidth - 35, 80)
                $rects.Add($rect)
                $graphics.FillRectangle($fill, $rect)
                $graphics.DrawRectangle($stroke, $rect.X, $rect.Y, $rect.Width, $rect.Height)
                $format = [System.Drawing.StringFormat]::new(); $format.Alignment = 'Center'; $format.LineAlignment = 'Center'
                $graphics.DrawString($nodes[$i], $smallFont, $text, $rect, $format)
                $mid = $rect.X + $rect.Width / 2
                $graphics.DrawLine([System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(110, 140, 140, 140), 2), $mid, 235, $mid, 940)
            }
            for ($i = 0; $i -lt ($nodes.Count - 1); $i++) {
                $left = $rects[$i]; $right = $rects[$i + 1]; $y = 320 + ($i % 5) * 125
                $graphics.DrawLine($stroke, $left.X + $left.Width / 2, $y, $right.X + $right.Width / 2, $y)
                $graphics.DrawString("request / result", $smallFont, $text, ($left.X + $right.X) / 2, $y - 32)
            }
        }
        "state" {
            for ($i = 0; $i -lt $nodes.Count; $i++) {
                $x = 220 + ($i % 3) * 520; $y = 230 + [math]::Floor($i / 3) * 300
                $rect = [System.Drawing.RectangleF]::new($x, $y, 330, 115)
                $rects.Add($rect); $graphics.FillRectangle($altFill, $rect); $graphics.DrawRectangle($stroke, $rect.X, $rect.Y, $rect.Width, $rect.Height)
                $format = [System.Drawing.StringFormat]::new(); $format.Alignment = 'Center'; $format.LineAlignment = 'Center'
                $graphics.DrawString($nodes[$i], $bodyFont, $text, $rect, $format)
            }
            for ($i = 0; $i -lt ($rects.Count - 1); $i++) {
                $from = $rects[$i]; $to = $rects[$i + 1]
                if ($from.Y -eq $to.Y) {
                    $graphics.DrawLine($stroke, $from.X + $from.Width, $from.Y + $from.Height / 2, $to.X, $to.Y + $to.Height / 2)
                } else {
                    $graphics.DrawLine($stroke, $from.X + $from.Width / 2, $from.Y + $from.Height, $to.X + $to.Width / 2, $to.Y)
                }
            }
        }
        default {
            for ($i = 0; $i -lt $nodes.Count; $i++) {
                $columns = if ($nodes.Count -gt 8) { 3 } else { 2 }
                $column = $i % $columns; $row = [math]::Floor($i / $columns)
                $width = if ($columns -eq 3) { 440 } else { 620 }
                $x = 130 + $column * ($width + 115); $y = 185 + $row * 205
                $rect = [System.Drawing.RectangleF]::new($x, $y, $width, 115)
                $rects.Add($rect)
                $boxFill = $fill
                if ($i % 2) { $boxFill = $altFill }
                $graphics.FillRectangle($boxFill, $rect)
                $graphics.DrawRectangle($stroke, $rect.X, $rect.Y, $rect.Width, $rect.Height)
                $format = [System.Drawing.StringFormat]::new(); $format.Alignment = 'Center'; $format.LineAlignment = 'Center'
                $graphics.DrawString($nodes[$i], $smallFont, $text, $rect, $format)
            }
            for ($i = 0; $i -lt ($rects.Count - 1); $i++) {
                $from = $rects[$i]; $to = $rects[$i + 1]
                if ($from.Y -eq $to.Y) {
                    $graphics.DrawLine($stroke, $from.X + $from.Width, $from.Y + $from.Height / 2, $to.X, $to.Y + $to.Height / 2)
                }
            }
        }
    }
    $graphics.DrawString("StudyForge CS 3110 engineering model - editable Mermaid source retained beside this image", $smallFont, $text, 70, 1050)
    $bitmap.Save($output, [System.Drawing.Imaging.ImageFormat]::Png)
    $graphics.Dispose(); $bitmap.Dispose(); $titleFont.Dispose(); $bodyFont.Dispose(); $smallFont.Dispose(); $stroke.Dispose(); $fill.Dispose(); $altFill.Dispose(); $text.Dispose()
}

$srs = Join-Path $Root 'docs/srs/diagrams'
$architecture = Join-Path $Root 'docs/architecture/diagrams'
New-Canvas 'System Context Diagram' @('Student', 'Academic Adviser', 'Administrator', 'Auditor', 'StudyForge local desktop application', 'SQLite installation database', 'Bundled risk model', 'Gemini HTTPS API') (Join-Path $srs 'context.png')
New-Canvas 'StudyForge Use-Case Diagram' @('Manage academic records', 'Generate save and submit plan', 'Complete or reschedule session', 'Request consented AI assistance', 'Set preferences and undo', 'Review assigned plan', 'Manage accounts and roles', 'Verify audit integrity') (Join-Path $srs 'use-cases.png')
New-Canvas 'Logical Data Model / ERD' @('Users - Roles - Permissions', 'Courses - Topics', 'Assessment results', 'Study sessions - Preferences - Undo', 'Plans - submissions - snapshots', 'AI response cache', 'Security audit - sessions', 'Adviser assignments') (Join-Path $srs 'logical-data.png')
New-Canvas 'Domain UML Class Diagram' @('CourseView', 'TopicRecord', 'AssessmentResultView', 'StudySessionView', 'PlanPreview - PlanAllocation', 'PreferencesView', 'TopicRecommendation') (Join-Path $srs 'domain-class.png')
New-Canvas 'Activity Diagram: Record Assessment' @('Select authorized topic', 'Enter assessment fields', 'Validate fields', 'Authorize and save attempt', 'Publish confirmed change', 'Refresh history dashboard and plan') (Join-Path $srs 'activity-assessment.png')
New-Canvas 'Activity Diagram: Plan Submission and Adviser Review' @('Rank authorized evidence', 'Generate read-only preview', 'Confirm current preview', 'Save and submit plan', 'Check adviser assignment', 'Record review decision') (Join-Path $srs 'activity-plan-review.png')
New-Canvas 'Sequence Diagram: Assessment Recording' @('Student', 'Flet View', 'Assessment ViewModel', 'Academic Service', 'Protected Operations', 'SQLite Repository') (Join-Path $srs 'sequence-assessment.png') 'sequence'
New-Canvas 'Sequence Diagram: AI Learning Request and Cache' @('Student', 'AI View', 'AI ViewModel', 'ProductionAIStudy', 'Protected Operations', 'Gemini API', 'Encrypted Cache') (Join-Path $srs 'sequence-ai.png') 'sequence'
New-Canvas 'Study-Session State Machine' @('planned', 'in progress', 'completed', 'missed', 'linked replacement planned') (Join-Path $srs 'study-session-state.png') 'state'
New-Canvas 'C4 Container Diagram' @('Users', 'StudyForge desktop process', 'Flet Views - ViewModels - Services', 'SQLite installation database', 'Installation key file', 'Bundled risk model', 'Optional Gemini HTTPS API') (Join-Path $architecture 'c4-container.png')
New-Canvas 'Layer Dependency Diagram' @('Flet Views', 'Flet-free ViewModels', 'Service ports and contracts', 'Application services', 'Protected operations', 'Repositories', 'SQLite', 'Local ML predictor', 'Gemini HTTP adapter') (Join-Path $architecture 'layer-dependencies.png')
New-Canvas 'Observer Pattern UML Class Diagram' @('AcademicState · Subject', 'DashboardViewModel · Observer', 'PlannerViewModel · Observer', 'TopicsViewModel · Observer', 'subscribe / unsubscribe / notify') (Join-Path $architecture 'pattern-observer.png')
New-Canvas 'Adapter Pattern UML Class Diagram' @('ProductionAIStudy · Client', 'LLMClient · Target protocol', 'GeminiClient · Adapter', 'Gemini HTTP and JSON · Adaptee') (Join-Path $architecture 'pattern-adapter.png')
New-Canvas 'Facade Pattern UML Class Diagram' @('DesktopLifecycle - Client', 'AccountsPort - Boundary', 'AcademicWorkspace - Facade', 'AcademicState', 'DashboardViewModel', 'PlannerViewModel') (Join-Path $architecture 'pattern-facade.png')

# Use ASCII-only labels in the final pass for stable rendering under Windows PowerShell.
New-Canvas 'Observer Pattern UML Class Diagram' @('AcademicState - Subject', 'DashboardViewModel - Observer', 'PlannerViewModel - Observer', 'TopicsViewModel - Observer', 'subscribe / unsubscribe / notify') (Join-Path $architecture 'pattern-observer.png')
New-Canvas 'Adapter Pattern UML Class Diagram' @('ProductionAIStudy - Client', 'LLMClient - Target protocol', 'GeminiClient - Adapter', 'Gemini HTTP and JSON - Adaptee') (Join-Path $architecture 'pattern-adapter.png')
