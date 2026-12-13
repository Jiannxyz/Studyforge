param(
    [Parameter(Mandatory = $true)]
    [string]$TemplatePath,
    [string]$Root = (Split-Path -Parent $PSScriptRoot),
    [string]$OutputDirectory = (Join-Path $Root 'docs')
)

$ErrorActionPreference = 'Stop'
$template = (Resolve-Path -LiteralPath $TemplatePath).Path
$output = Join-Path $OutputDirectory 'CS3110_AASA_Capstone_Manuscript.docx'
$pdf = Join-Path $OutputDirectory 'CS3110_AASA_Capstone_Manuscript.pdf'

New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
if ((Test-Path $output) -or (Test-Path $pdf)) {
    throw 'Final manuscript output already exists. Inspect or archive it before rebuilding.'
}

function New-WordParagraph {
    param(
        [object]$Document,
        [string]$Text,
        [string]$Style = 'Body Text',
        [int]$Alignment = -1,
        [switch]$Bold,
        [switch]$NewPage,
        [switch]$KeepWithNext
    )
    $end = $Document.Content.End - 1
    $range = $Document.Range($end, $end)
    $range.Text = $Text
    $range.Style = $Style
    $range.ParagraphFormat.PageBreakBefore = -[int]$NewPage.IsPresent
    $range.ParagraphFormat.KeepWithNext = -[int]($KeepWithNext.IsPresent -or $Style -like 'Heading *')
    if ($Alignment -ge 0) {
        $range.ParagraphFormat.Alignment = $Alignment
    }
    if ($Bold) {
        $range.Font.Bold = 1
    }
    $range.InsertParagraphAfter()
}

function Add-Heading {
    param([object]$Document, [string]$Text, [int]$Level, [switch]$NewPage)
    New-WordParagraph -Document $Document -Text $Text -Style "Heading $Level" -NewPage:$NewPage
}

function Add-Table {
    param(
        [object]$Document,
        [string[]]$Headers,
        [object[]]$Rows,
        [double[]]$Widths = @()
    )
    # PowerShell enumerates nested arrays supplied to an object[] parameter.
    # Restore each row from the flat cell sequence before creating Word cells.
    $normalizedRows = @()
    if ($Rows.Count -gt 0 -and $Rows[0] -is [System.Array]) {
        $normalizedRows = $Rows
    } else {
        for ($start = 0; $start -lt $Rows.Count; $start += $Headers.Count) {
            if (($start + $Headers.Count) -gt $Rows.Count) {
                throw 'A table row did not contain the expected number of cells.'
            }
            $parts = @($Rows[$start..($start + $Headers.Count - 1)])
            $normalizedRows += ,$parts
        }
    }
    $end = $Document.Content.End - 1
    $range = $Document.Range($end, $end)
    $table = $Document.Tables.Add($range, $normalizedRows.Count + 1, $Headers.Count)
    $table.Style = 'Table Grid'
    $table.AllowAutoFit = $false
    $table.Rows.HeightRule = 0
    $table.Rows.AllowBreakAcrossPages = $false
    $table.Rows.Item(1).HeadingFormat = -1
    $widthScale = 450 / [math]::Max(450, ($Widths | Measure-Object -Sum).Sum)
    for ($column = 1; $column -le $Headers.Count; $column++) {
        $cell = $table.Cell(1, $column).Range
        $cell.Text = [string]$Headers[$column - 1]
        $cell.Font.Bold = 1
        $cell.Font.Size = 8.5
        if ($Widths.Count -eq $Headers.Count) {
            $table.Columns.Item($column).Width = $Widths[$column - 1] * $widthScale
        }
    }
    for ($row = 0; $row -lt $normalizedRows.Count; $row++) {
        for ($column = 0; $column -lt $Headers.Count; $column++) {
            $value = if ($null -eq $normalizedRows[$row][$column]) { '' } else { [string]$normalizedRows[$row][$column] }
            $cell = $table.Cell($row + 2, $column + 1).Range
            $cell.Text = $value
            $cell.Font.Size = 8
        }
    }
    $end = $Document.Content.End - 1
    $Document.Range($end, $end).InsertParagraphAfter()
}

function Add-Caption {
    param([object]$Document, [string]$Kind, [string]$Number, [string]$Text)
    New-WordParagraph -Document $Document -Text "$Kind $Number. $Text" -Style 'Caption' -Alignment 1
}

function Add-Figure {
    param(
        [object]$Document,
        [string]$Path,
        [string]$Caption,
        [string]$Number,
        [int]$Width = 438
    )
    if (-not (Test-Path $Path)) {
        throw "Expected figure is unavailable: $Path"
    }
    $end = $Document.Content.End - 1
    $Document.Range($end, $end).Text = "`r"
    $range = $Document.Range($end, $end)
    $shape = $range.InlineShapes.AddPicture($Path, $false, $true)
    $shape.LockAspectRatio = $true
    $shape.Width = $Width
    if ($shape.Height -gt 465) {
        $shape.Height = 465
    }
    $shape.Range.ParagraphFormat.Alignment = 1
    $shape.Range.ParagraphFormat.PageBreakBefore = 0
    $shape.Range.ParagraphFormat.KeepWithNext = -1
    Add-Caption -Document $Document -Kind 'Figure' -Number $Number -Text $Caption
}

function Add-TableCaption {
    param([object]$Document, [int]$Number, [string]$Text)
    New-WordParagraph -Document $Document -Text "Table $Number. $Text" -Style 'Caption' -Alignment 1 -KeepWithNext
}

function Add-Bullet {
    param([object]$Document, [string]$Text)
    $end = $Document.Content.End - 1
    $range = $Document.Range($end, $end)
    $range.Text = $Text
    $range.Style = 'Body Text'
    $range.ListFormat.ApplyBulletDefault()
    $range.InsertParagraphAfter()
}

$word = $null
$document = $null
try {
    Copy-Item -LiteralPath $template -Destination $output
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($output, $false, $false)

    # Keep the source document's styles/page setup but remove sample prose and
    # tables from the output copy. The final paragraph retains a valid document.
    $body = $document.Range(0, $document.Content.End - 1)
    $body.Delete()

    foreach ($section in $document.Sections) {
        $header = $section.Headers.Item(1).Range
        $header.Text = 'StudyForge Capstone Manuscript, Version 1.0.0'
        $header.ParagraphFormat.Alignment = 1
        $header.Font.Size = 9
        $footer = $section.Footers.Item(1).Range
        $footer.Text = 'StudyForge CS 3110 Capstone Manuscript | Page '
        [void]$footer.Fields.Add($footer, 33)
        $footer.Collapse(0)
        $footer.InsertAfter(' of ')
        $footer.Collapse(0)
        [void]$footer.Fields.Add($footer, 26)
        $footer.ParagraphFormat.Alignment = 1
        $footer.Font.Size = 9
    }

    # Cover page
    New-WordParagraph $document 'CAMARINES SUR POLYTECHNIC COLLEGES' 'Body Text' 1 -Bold
    New-WordParagraph $document 'College of Computer Studies' 'Body Text' 1
    New-WordParagraph $document 'Bachelor of Science in Computer Science' 'Body Text' 1
    New-WordParagraph $document 'StudyForge' 'Title' 1
    New-WordParagraph $document 'A Secure AI-Assisted Adaptive Learning and Study Optimization Platform for Higher Education' 'Subtitle' 1
    New-WordParagraph $document '' 'Body Text' 1
    New-WordParagraph $document 'CS 3110 Final Capstone Manuscript and Complete Engineering Package' 'Heading 2' 1
    New-WordParagraph $document 'Version 1.0.0 candidate | Release tag pending | 13 December 2026' 'Body Text' 1
    New-WordParagraph $document 'First Semester, AY 2026-2027' 'Body Text' 1
    New-WordParagraph $document '' 'Body Text' 1
    New-WordParagraph $document 'Team AASA' 'Body Text' 1 -Bold
    New-WordParagraph $document 'Christian Enzo Sta. Cruz | Academic frontend' 'Body Text' 1
    New-WordParagraph $document 'Jian Alvarez | Technical lead and backend' 'Body Text' 1
    New-WordParagraph $document 'Victoria Casey Alano | QA and release engineering' 'Body Text' 1
    New-WordParagraph $document 'Arvin Opiana | Planner and account frontend' 'Body Text' 1
    New-WordParagraph $document '' 'Body Text' 1
    New-WordParagraph $document 'Course Instructor Tiffany Lyn O. Pandes, MSc.' 'Body Text' 1
    Add-Heading $document 'Document control and integrity note' 1 -NewPage
    New-WordParagraph $document 'This package uses the official 10 December 2026 CS 3110 manuscript template and the revised brief dated 13 December 2026. The brief lists 13 December 2026 at 11:59 PM for CS 3110. The reference template checksum and layout notes are in docs/evidence/cs3110-template-distillation.md.' 'Body Text'
    New-WordParagraph $document 'The team still needs the original elicitation notes, actual UAT records, keyboard-only validation, independent Windows acceptance and outstanding course approvals. GitHub recorded Christian''s approval on PR #11. The later UI and profile changes in PR #12 have no submitted review.' 'Body Text'
    Add-Heading $document 'Abstract' 1
    New-WordParagraph $document 'Students may have difficulty deciding what to study next when course records, deadlines and assessment results live in separate places. StudyForge is a local-first Flet desktop application for higher-education study planning. Authorized users manage courses, topics, assessment attempts, study sessions, preferences and personalized schedules. Advisers review plans submitted by assigned learners, and Auditors inspect audit integrity. The architecture separates Flet views, Flet-free ViewModels, protected services and SQLite repositories. A bundled risk predictor informs the planner, and the consent-based Gemini adapter supports four optional learning activities. Core planning works offline and supports explicit plan saving and persistent Undo. The updated workspace preserves the computed dashboard DataTable and supports local profile picture management. The suite at 905716c passed 380 regressions on Python 3.12 and 3.14. The local evidence records measured branch coverage for services and ViewModels, zero layer violations and two manual traceability checks awaiting execution. The integrated PT09 diagnostic identifies the first supported integrity failure through authorized interfaces. The extracted Windows package initialized clean storage on the development host. Official IAS verification, representative user acceptance testing, keyboard-only validation and independent Windows acceptance remain pending.' 'Body Text'
    Add-Heading $document 'Keywords' 2
    New-WordParagraph $document 'adaptive study planning; MVVM; SQLite; Flet; traceability; optional generative AI; local-first desktop application' 'Body Text'
    Add-Heading $document 'Document revision history' 1
    Add-Table $document @('Version', 'Date', 'Summary') @(
        @('1.0.0 manuscript candidate', '13 December 2026', 'PR #11 integrated engineering evidence and the PT09 baseline.'),
        @('1.0.0 academic freeze draft', '13 December 2026', 'Updated the 8d9d888 evidence, profile diagrams and consent criteria.')
    ) @(105, 100, 245)
    New-WordParagraph $document 'Table of contents' 'Title' -NewPage
    $tocMarker = 'STUDYFORGE_TABLE_OF_CONTENTS'
    New-WordParagraph $document $tocMarker 'Normal'
    Add-Heading $document 'AI use disclosure' 1
    New-WordParagraph $document 'The technical lead used Codex for repository-based documentation, diagram rendering, manuscript editing and automated verification. The application and evidence have their own Git history. The team remains responsible for checking the manuscript, supplying actual contributions and completing required classroom records. Representative UAT, actual effort, course approvals and official IAS results require team evidence.' 'Body Text'
    Add-Heading $document 'List of figures' 1
    $figureRows = @(
        @('1', 'System context diagram'), @('2', 'StudyForge use-case diagram'), @('3', 'Logical data model / ERD'),
        @('4', 'Domain classes and profile sequence'), @('5', 'Record-assessment activity'), @('6', 'Plan submission and adviser-review activity'),
        @('7', 'Assessment-recording sequence'), @('8', 'AI-learning request and cache sequence'), @('9', 'Study-session state machine'),
        @('10', 'C4 container diagram'), @('11', 'Layer dependency diagram'), @('12', 'Observer pattern diagram'),
        @('13', 'Adapter pattern diagram'), @('14', 'Facade pattern diagram'),
        @('15', 'Scheduler control-flow graph')
    )
    Add-Table $document @('No.', 'Figure') $figureRows @(40, 390)
    Add-Heading $document 'List of tables' 1
    $tableRows = @(
        @('1', 'Stakeholders and actors'), @('2', 'Functional requirement catalogue'), @('3', 'Non-functional requirements'),
        @('4', 'Core use cases'), @('5', 'Data dictionary summary'), @('6', 'Quality attribute scenarios'),
        @('7', 'Architecture alternative assessment'), @('8', 'Component contracts'), @('9', 'Patterns and participants'),
        @('10', 'Work breakdown and remaining estimate'), @('11', 'Risk register'), @('12', 'Automated verification evidence'),
        @('13', 'Manual/UAT status'), @('14', 'Requirement appendix'), @('15', 'Test-case appendix')
    )
    Add-Table $document @('No.', 'Table') $tableRows @(40, 390)
    # SRS
    Add-Heading $document '1. Software Requirements Specification' 1 -NewPage
    Add-Heading $document '1.1 Purpose, scope, and boundaries' 2
    New-WordParagraph $document 'StudyForge supports personal academic record keeping and short-horizon study planning for higher-education learners in a local desktop installation. It is not a learning-management system, proctoring tool, institutional record system, medical/mental-health service, or automated academic-decision maker. Generated assistance is supplementary learning material and must not be treated as authoritative academic advice.' 'Body Text'
    New-WordParagraph $document 'The original concept paper proposed PostgreSQL/Supabase and optional ML/LLM technologies. The checked-in implementation instead uses SQLite for the local MVP, a bundled predictor, and an optional Gemini integration. This manuscript documents that implementation decision but does not infer separate course approval for changed database, ML, or LLM scope.' 'Body Text'
    Add-TableCaption $document 1 'Stakeholders and system actors'
    Add-Table $document @('Actor/stakeholder', 'Goal and boundary') @(
        @('Student', 'Own courses, topics, attempts, plans, preferences and optional consented AI requests. Cannot select arbitrary owner identifiers.'),
        @('Academic adviser', 'Review submitted plans only for an approved assignment; cannot review their own submission.'),
        @('Administrator', 'Provision/manage local accounts and roles through protected operations.'),
        @('Auditor', 'Verify authorised security/audit evidence through application controls.'),
        @('Optional Gemini provider', 'External content-generation dependency; no guarantee of availability or institutional approval.')
    ) @(130, 300)
    Add-Figure $document (Join-Path $Root 'docs\srs\diagrams\context.png') 'System context: local roles, persistence, model asset, and optional provider boundary.' 1

    Add-Heading $document '1.2 Functional requirements baseline' 2
    New-WordParagraph $document 'The engineering catalogue contains 26 functional requirements and 14 nonfunctional requirements. Appendix A links stakeholder needs to requirement IDs, design and code. Appendix B records the verification links and status.' 'Body Text'
    $requirements = Import-Csv (Join-Path $Root 'docs\testing\requirements.csv')
    $functional = @($requirements | Where-Object { $_.req_id -like 'REQ-F-*' })
    $functionalRows = foreach ($item in $functional) {
        @($item.req_id, $item.title, $item.description, 'Automated')
    }
    Add-TableCaption $document 2 'Functional requirement catalogue'
    Add-Table $document @('ID', 'Title', 'Canonical statement', 'Verification') $functionalRows @(60, 125, 185, 80)

    Add-Heading $document '1.3 Non-functional requirements baseline' 2
    $nonfunctional = @($requirements | Where-Object { $_.req_id -like 'REQ-NF-*' })
    $statusIndex = @{}
    Import-Csv (Join-Path $Root 'docs\testing\test_cases.csv') | ForEach-Object {
        foreach ($id in ($_.req_ids -split ';')) { $statusIndex[$id] = $_.status }
    }
    $nonfunctionalRows = foreach ($item in $nonfunctional) {
        @($item.req_id, $item.title, $item.description, $statusIndex[$item.req_id])
    }
    Add-TableCaption $document 3 'Non-functional requirements and latest mapped status'
    Add-Table $document @('ID', 'Title', 'Canonical statement', 'Status') $nonfunctionalRows @(72, 110, 195, 70)
    New-WordParagraph $document 'The two NOT RUN rows are intentional release gates: REQ-NF-USAB-02 requires a keyboard-only human check, and REQ-NF-PORT-01 requires a clean Windows machine that has no Python installation. Neither is marked as passed in this manuscript.' 'Body Text'

    Add-Heading $document '1.4 Core use-case model' 2
    Add-Figure $document (Join-Path $Root 'docs\srs\diagrams\use-cases.png') 'Core student, adviser, administrator, and auditor use cases.' 2
    Add-TableCaption $document 4 'Core use-case specifications'
    Add-Table $document @('ID', 'Primary actor', 'Preconditions', 'Main success outcome', 'Key alternative') @(
        @('UC-01 Record assessment', 'Student', 'Active session; owned active topic.', 'Valid 0-100 attempt persists with explicit local date and updates derived study state.', 'Invalid/unauthorised/stale input is rejected with no partial record.'),
        @('UC-02 Plan and session', 'Student', 'Active session; topics/prefs available.', 'Read-only preview is confirmed, saved atomically, then session may transition under rules.', 'Stale preview or invalid transition is refused; missed history remains.'),
        @('UC-03 AI learning assistance', 'Student', 'Active session; scoped request and consent; optional provider configured.', 'Structured practice/summary/feedback is validated and protected in cache.', 'Timeout/config/provider/malformed content is bounded; prior cache is not overwritten.'),
        @('UC-04 Submit/review plan', 'Student and adviser', 'Student has saved plan; adviser is assigned.', 'Submission snapshot is preserved and authorised adviser records decision.', 'Unassigned adviser or self-review is denied.')
    ) @(80, 80, 100, 130, 100)
    foreach ($line in (Get-Content (Join-Path $Root 'docs/srs/use-cases.md') -Encoding UTF8)) {
        if ($line.StartsWith('## ')) {
            Add-Heading $document $line.Substring(3) 3
        } elseif ($line.StartsWith('- **Diagram and verification.** [Profile sequence]')) {
            New-WordParagraph $document 'Figure 4b traces REQ-F-026 and REQ-NF-SEC-03 to TC-041.' 'Body Text'
        } elseif ($line -and -not $line.StartsWith('# ')) {
            New-WordParagraph $document ($line -replace '^\s*-\s*','' -replace '\*\*|`','') 'Body Text'
        }
    }

    Add-Heading $document '1.5 Information model and data dictionary' 2
    New-WordParagraph $document 'The implementation has 23 SQLite tables across the identity and academic schemas. The source DDL, docs/srs/data-dictionary.md and docs/srs/sqlite-column-inventory.md record the table inventory, declared types and constraints. Repositories own schema access.' 'Body Text'
    Add-TableCaption $document 5 'Data dictionary summary'
    Add-Table $document @('Group', 'Tables', 'Key integrity/privacy property') @(
        @('Identity/RBAC', 'users, roles, permissions, user_roles, role_permissions, account_profile_pictures', 'Unique identity and permission codes. Each account can have one encrypted profile picture.'),
        @('Session/audit', 'sign_in_attempts, student_registration_attempts, desktop_sessions, security_audit, security_state', 'Digest-based sessions; revocation trigger; MAC-chain audit records.'),
        @('Review', 'adviser_assignments, plan_submissions, submitted_plan_sessions', 'Assignment and self-review checks; submitted session snapshot.'),
        @('Academic', 'courses, topics, assessment_results, study_sessions, study_preferences, academic_undo', 'Owner FK, date/score/budget/state constraints, soft-delete/undo history.'),
        @('Planning/AI', 'saved_plans, submitted_saved_plans, ai_response_cache', 'Preview digest/receipt, submission link, scoped protected cache.')
    ) @(85, 200, 205)
    Add-Figure $document (Join-Path $Root 'docs\srs\diagrams\logical-data.png') 'Logical data groupings; detailed relational constraints remain in the SQLite DDL and data dictionary.' 3
    Add-Figure $document (Join-Path $Root 'docs\srs\diagrams\domain-class.png') 'Academic data, planning and profile interfaces.' '4a' 384
    Add-Figure $document (Join-Path $Root 'docs/srs/diagrams/sequence-profile.png') 'UC-05 preserves the saved picture if validation fails.' '4b' 377

    # Analysis/design
    Add-Heading $document '2. Analysis and Detailed Design' 1
    Add-Heading $document '2.1 Academic rule and workflow design' 2
    New-WordParagraph $document 'Assessment results distinguish an unassessed topic from a recorded zero. Scores use a 0-100 range; planning budgets use whole minutes; local academic dates and UTC outcome instants have distinct roles. Priority/ranking and allocation are kept pure so they can be verified separately from Flet, SQLite, and authorisation. Saved previews use a receipt/digest and are rejected if stale; writes use repository transactions; completed and missed sessions retain history.' 'Body Text'
    Add-Heading $document '2.2 Activity and interaction models' 2
    Add-Figure $document (Join-Path $Root 'docs\srs\diagrams\activity-assessment.png') 'Activity: authorised assessment recording and notification.' 5
    Add-Figure $document (Join-Path $Root 'docs\srs\diagrams\activity-plan-review.png') 'Activity: plan generation, submission, and assigned-adviser review.' 6
    Add-Figure $document (Join-Path $Root 'docs\srs\diagrams\sequence-assessment.png') 'Sequence: assessment command crosses ViewModel, service/security, and repository boundaries.' 7
    Add-Figure $document (Join-Path $Root 'docs\srs\diagrams\sequence-ai.png') 'Sequence: scoped AI request, protected operation, external provider, and cache boundary.' 8
    Add-Figure $document (Join-Path $Root 'docs\srs\diagrams\study-session-state.png') 'Permitted study-session states and replacement relationship.' 9
    Add-Heading $document '2.3 Design constraints and assumptions' 2
    Add-Bullet $document 'SQLite is an installation-local MVP database; separate installations do not synchronise automatically.'
    Add-Bullet $document 'The bundled risk model and optional assistant are planning aids, not high-stakes student evaluation.'
    Add-Bullet $document 'Production security paths must not use temporary credentials, fake permissions, hard-coded secrets, or UI bypasses.'
    Add-Bullet $document 'Current requirements are a repository-derived baseline; source elicitation evidence must be supplied separately if the course requires it.'

    # Architecture
    Add-Heading $document '3. Architecture and Design Rationale' 1
    Add-Heading $document '3.1 Architectural style' 2
    New-WordParagraph $document 'StudyForge follows a local desktop MVVM and service/repository architecture: Flet Views render state and send commands; Flet-free ViewModels coordinate typed application contracts; services enforce workflows and protected operations; repositories own SQLite access. Pure academic calculations, the local model, and external-provider client remain isolated from Flet. Composition occurs in the application/workspace layer.' 'Body Text'
    Add-Figure $document (Join-Path $Root 'docs\architecture\diagrams\c4-container.png') 'C4-style containers: local desktop process, SQLite/user storage, bundled model, and optional external provider.' 10
    Add-Figure $document (Join-Path $Root 'docs\architecture\diagrams\layer-dependencies.png') 'Permitted dependency direction. Static import analysis checks this representation.' 11
    Add-Heading $document '3.2 Quality attributes and trade-offs' 2
    Add-TableCaption $document 6 'Quality attribute scenarios and mechanisms'
    Add-Table $document @('Attribute', 'Scenario/measure', 'Mechanism and status') @(
        @('Performance', 'Allocate 200 synthetic topics within the 300 ms diagnostic target.', 'See benchmark evidence for fixture, environment, observed range and workload limitations.'),
        @('Reliability', 'A failed plan batch causes no partial plan.', 'Repository transaction/stale preview; automated TC-032 passes.'),
        @('Availability', 'Optional assistant unavailable.', 'Local core still works; bounded client failure. No hosted availability SLA.'),
        @('Security', 'Invalid session/unauthorised command.', 'Service boundary, RBAC/ownership/audit tests; no claim of completed IAS verification.'),
        @('Maintainability', 'Forbidden layer import is introduced.', 'tools/check_layers.py reports zero violations in current run.'),
        @('Usability/portability', 'Keyboard-only and clean Windows package flows.', 'Both required human/release checks are NOT RUN.')
    ) @(80, 165, 245)
    Add-TableCaption $document 7 'Alternative assessment'
    Add-Table $document @('Criterion', 'Local Flet + SQLite', 'Flet + PostgreSQL/Supabase', 'Browser SPA + hosted API') @(
        @('Offline use', '5', '2', '1'), @('Deployment simplicity', '5', '3', '2'), @('Central operations', '1', '5', '5'),
        @('Local data control', '4', '3', '2'), @('Institutional scaling', '2', '4', '5'), @('Matches checked-in code', '5', '2', '1')
    ) @(150, 100, 100, 100)
    New-WordParagraph $document 'Scores are design-comparison judgments on a 1-5 scale, not empirical performance claims. The local option was selected because it matches the checked-in implementation, while institution-wide hosting and scope approval remain unresolved governance decisions.' 'Body Text'
    Add-Heading $document '3.3 Interface contracts and external dependencies' 2
    Add-TableCaption $document 8 'Component contracts'
    Add-Table $document @('Boundary', 'Input/output', 'Failure handling') @(
        @('View to ViewModel', 'User command to presentation state.', 'Validation message; no direct database access.'),
        @('ViewModel to service', 'Typed command/context to DTO/result.', 'Application error becomes presentation state.'),
        @('Service to repository', 'Authorised domain operation to records.', 'Transaction rollback; ownership/transition enforcement.'),
        @('Planner to scheduler', 'TopicInput + whole-minute budget to allocations.', 'Invalid input rejected before persistence.'),
        @('AI service to LLMClient', 'Scoped consented request/schema to structured result.', 'Config/timeout/transport/malformed response bounded; prior cache protected.'),
        @('Profile ViewModel to account service', 'Picture bytes or removal for the signed-in account.', 'Invalid input preserves the saved picture.'),
        @('Appearance selector to preferences service', 'Theme selection to saved preferences.', 'The theme update preserves the saved budget and the separate form draft.'),
        @('Repository to SQLite', 'Parameterised data operation to local rows.', 'Constraint/transaction error translated at boundary.')
    ) @(105, 185, 200)
    New-WordParagraph $document 'The only external runtime interface is the optional Gemini generation endpoint. It is configured at runtime; provider/model input is validated; credentials are not placed in the URL; and the client uses bounded connection/read timeouts. Its availability, provider terms, and privacy approval are not guarantees made by the application.' 'Body Text'
    Add-Heading $document '3.4 Design patterns and decision records' 2
    Add-TableCaption $document 9 'GoF patterns and concrete participants'
    Add-Table $document @('Pattern', 'Participants', 'Purpose') @(
        @('Observer', 'Academic state and ViewModels.', 'Publish shared-state change for UI refresh without placing business policy in views.'),
        @('Adapter', 'Service ports with repository/provider implementations.', 'Hide SQLite/HTTP details behind typed application contracts.'),
        @('Facade', 'Academic workspace and production AI service.', 'Sequence validation, policy, cache/provider/persistence behind focused operations.')
    ) @(80, 190, 220)
    Add-Figure $document (Join-Path $Root 'docs\architecture\diagrams\pattern-observer.png') 'Observer pattern: shared academic state and interested ViewModels.' 12
    Add-Figure $document (Join-Path $Root 'docs\architecture\diagrams\pattern-adapter.png') 'Adapter pattern: AI client protocol and concrete provider adapter.' 13
    Add-Figure $document (Join-Path $Root 'docs\architecture\diagrams\pattern-facade.png') 'Facade pattern: workspace/account boundary and presentation consumers.' 14
    New-WordParagraph $document 'ADR 0001 (docs/architecture/adr/0001-combined-layer-dependencies.md) records the combined-layer and SQLite direction. It is an implementation record, not proof of approval for a concept-paper database change.' 'Body Text'

    # Project management
    Add-Heading $document '4. Project Management, Risk, and Release Controls' 1
    Add-Heading $document '4.1 Work breakdown and remaining estimate' 2
    New-WordParagraph $document 'The following PERT estimate is prospective work remaining from this evidence checkpoint, not hours claimed as already performed. Exact script output is stored in docs/evidence/pert.txt.' 'Body Text'
    Add-TableCaption $document 10 'Remaining PERT work estimate'
    Add-Table $document @('Task', 'O', 'M', 'P', 'TE') @(
        @('Reconcile manuscript and traceability', '3', '4', '6', '4.33'), @('Render/inspect final DOCX and PDF', '1', '2', '4', '2.17'),
        @('Keyboard-only accessibility check', '1', '2', '4', '2.17'), @('Independent Windows package check', '2', '3', '5', '3.25'),
        @('Collect representative UAT', '3', '4', '6', '4.33'), @('Team approval and peer review', '2', '3', '5', '3.33')
    ) @(240, 40, 40, 40, 50)
    New-WordParagraph $document 'The calculated total expected effort is 19.6 hours (SD 2.02; approximately 95% within 22.9 hours under the stated model). This estimate should not be repurposed as an actual effort log.' 'Body Text'
    Add-Heading $document '4.2 Risk register' 2
    Add-TableCaption $document 11 'Current risk register'
    Add-Table $document @('ID', 'Risk', 'Score', 'Response') @(
        @('R-08', 'Required human IAS records cannot be authored by automation.', '25', 'Human team owns official IAS documentation/verification.'),
        @('R-03', 'Representative UAT and elicitation records unavailable.', '25', 'Conduct/retain actual sessions; do not reconstruct evidence.'),
        @('R-04', 'Roster/combined declarations not confirmed.', '25', 'Obtain instructor/team confirmation.'),
        @('R-01', 'Clean-machine Windows behavior unverified.', '20', 'Package and execute real smoke test.'),
        @('R-02', 'Keyboard-only accessibility unverified.', '16', 'Run manual keyboard test and record result.'),
        @('R-07', 'Manuscript evidence/tag can diverge.', '15', 'Freeze reviewed commit; tag only with explicit authorisation.'),
        @('R-05', 'Provider/network failure prevents new AI output.', '12', 'Maintain bounded optional path and clear error.'),
        @('R-06', 'Proxy-data model generalisation is limited.', '12', 'Keep model assistive; disclose limitation.')
    ) @(55, 235, 45, 120)
    New-WordParagraph $document 'The PM toolkit calculates a 26.2-hour contingency reserve for the top five risks. See docs/evidence/risk.txt; this is a planning aid, not a completed risk-treatment record.' 'Body Text'
    Add-Heading $document '4.3 Configuration, release, and rollback' 2
    New-WordParagraph $document 'The tests at 905716c cover application source 8d9d888a68a0a340cf16b8adfb590257d0a03374. PR #10 integrated PT09. PR #12 integrated the refreshed workspace, dashboard and profile functions. GitHub recorded no submitted review for PR #12. Christian approved PR #11, which integrated the preceding documentation candidate. The Windows x64 ZIP was built from 8d9d888. See docs/release/finalization-candidate.md for its hash and acceptance scope.' 'Body Text'
    New-WordParagraph $document 'The PERT estimate predates this checkpoint. The team has yet to supply recorded actual hours for the same tasks. Effort variance and its causes remain unverified. The Git and PR timelines establish event order and dates.' 'Body Text'

    # Testing
    Add-Heading $document '5. Testing and Quality Assurance' 1
    Add-Heading $document '5.1 Strategy and test design' 2
    New-WordParagraph $document 'The test strategy spans pure rule tests, service/repository behavior, ViewModel integration, static import-layer analysis, machine-readable traceability, and pending manual system/UAT work. Test partitions cover unassessed versus zero score, 0/100 score bounds, whole-minute budgets, stale versus current preview receipts, session transition validity, ownership/adviser/self-review constraints, assistant consent/configuration/timeout/malformed content, and model artifact fallback.' 'Body Text'
    New-WordParagraph $document 'The plan_study graph abstracts each comprehension and the compound budget guard as single operations. Four decision nodes yield V(G) = 5 at that granularity. Appendix B and docs/testing/test-design.md identify the executed witnesses, and coverage.py measures Python branches separately.' 'Body Text'
    Add-Figure $document (Join-Path $Root 'docs/srs/diagrams/scheduler-control-flow.png') 'Scheduler control flow from budget validation to exact whole-minute allocation.' 15
    New-WordParagraph $document 'Basis paths are A B C for invalid budget, A B D E F for no topics, A B D E G I J L for no remainder, A B D E G I J K J L for positive weights with remainder, and A B D E G H I J K J L for zero total priority and equal weights.' 'Body Text'
    Add-Heading $document '5.2 Automated verification evidence' 2
    Add-TableCaption $document 12 'Commands and actual results from the 13 December 2026 documentation run'
    $testSummary = Get-Content -LiteralPath (Join-Path $Root 'docs\evidence\pytest.txt') |
        Where-Object { $_ -match '\d+ passed' } | Select-Object -Last 1
    $branchSummary = Get-Content -LiteralPath (Join-Path $Root 'docs\evidence\coverage.txt') |
        Where-Object { $_ -like 'Service and ViewModel branch coverage*' } | Select-Object -First 1
    if (-not $testSummary -or -not $branchSummary) {
        throw 'Fresh pytest and scoped branch coverage results are required for the manuscript.'
    }
    Add-Table $document @('Command/check', 'Observed result', 'Evidence') @(
        @('coverage run --branch -m pytest', $testSummary, 'docs/evidence/pytest.txt'),
        @('coverage report and branch calculation', $branchSummary, 'docs/evidence/coverage.txt'),
        @('python tools/check_layers.py src', 'See the actual layer-check output.', 'docs/evidence/check_layers.txt'),
        @('python tools/trace_check.py requirements.csv test_cases.csv', 'See mapped cases and manual gates in the output.', 'docs/evidence/trace_check.txt'),
        @('Scheduler benchmark (30 measured runs)', 'Standalone p95 68.903 ms and max 95.662 ms. Under concurrent verification load, max 352.174 ms exceeded the 300 ms diagnostic target.', 'docs/evidence/scheduler-benchmark.md'),
        @('PM toolkit PERT/risk', 'Total TE 19.6 h; top-five reserve 26.2 h.', 'docs/evidence/pert.txt and risk.txt')
    ) @(145, 220, 100)
    New-WordParagraph $document 'Coverage was collected with one branch-aware coverage.py session. The evidence lists executed and possible branches for src/services and src/viewmodels separately from the combined statement and branch figure.' 'Body Text'
    Add-Heading $document '5.3 Traceability and manual validation status' 2
    New-WordParagraph $document 'The machine-readable traceability matrix links the current baseline to automated cases and manual gates. REQ-NF-USAB-02 and REQ-NF-PORT-01 require pending manual evidence. The PT09 diagnostic is integrated and covered by automated regressions. The official IAS outcome remains for the human team to record.' 'Body Text'
    Add-TableCaption $document 13 'Manual/UAT verification status'
    Add-Table $document @('Area', 'Current status', 'Required completion evidence') @(
        @('360/1280 responsive flow', 'Independent manual acceptance pending.', 'See current browser evidence and native package gates in the release candidate notes.'),
        @('Keyboard-only operation', 'NOT RUN.', 'MST-03 result with observed focus/activation behavior.'),
        @('No-Python Windows package', 'NOT RUN.', 'MST-04 clean-machine install/start/smoke record.'),
        @('Representative UAT', 'NOT RUN.', 'Voluntary human task observations, build identity, actual findings.'),
        @('Peer review', 'PR #11 approved. PR #12 has no recorded review.', 'Review the documentation PR and follow up on the PR #12 baseline.'),
        @('Official IAS evidence', 'Not authored here.', 'Human team permitted records and official verification.')
    ) @(150, 130, 185)
    New-WordParagraph $document 'The pending sheets are in docs/testing/manual-system-tests.md, uat-task-sheet.md, and defect-log.md. They intentionally contain no fabricated participants, signatures, checkmarks, screenshots, timing, or approvals.' 'Body Text'

    # Conclusion
    Add-Heading $document '6. Conclusions, Limitations, and Next Steps' 1
    New-WordParagraph $document 'StudyForge has a coherent repository-derived engineering baseline: a local desktop architecture, explicit service/repository boundaries, a nontrivial academic data model, testable pure scheduling, optional bounded AI integration, traceability, and reproducible ordinary checks. The test and static-analysis evidence supports the limited claim that the checked-in automated scope passed at this checkpoint.' 'Body Text'
    New-WordParagraph $document 'Release gates remain open for keyboard-only navigation, independent Windows acceptance, UAT, M2 self-review and official IAS evidence. The team must also verify the roster, combined declaration, IAS track, organizational scenario and scope approvals. The instructor still needs to confirm how ST3 applies to adviser actions and how Combined Guide Section 5.1 applies to audit ordering within a transaction.' 'Body Text'
    Add-Heading $document '6.1 Recommended next actions for the human team' 2
    Add-Bullet $document 'Confirm the four-member roster, combined declaration, organisational scenario, IAS track, and any approved database/ML/LLM scope change with the instructor.'
    Add-Bullet $document 'Complete and preserve the two NOT RUN manual gates, UAT, independent review, and permitted IAS records using real observations only.'
    Add-Bullet $document 'Run the approved regression/lint/package checks on the candidate release commit and reconcile evidence dates/commits.'
    Add-Heading $document 'Impact, Ethics, and Learning' 1
    New-WordParagraph $document 'StudyForge gives learners a way to connect study activity to recorded assessments, deadlines and progress. The Dashboard summarizes risk and mastery from saved records. A learner can preview a plan and decide whether to save it. Advisers see submitted plans for assigned learners. The intended academic benefit is helping learners decide where to invest study time. Evidence of improved learning outcomes would require representative use and a separate evaluation. Current engineering evidence establishes that the tested workflows run on fictional records.' 'Body Text'
    New-WordParagraph $document 'The risk predictor uses an OULAD-derived proxy and gives study suggestions. Differences between the benchmark and individual topics limit how far its estimates can be generalized. A risk estimate can direct attention to a topic. Advisers still need context about individual learners before drawing conclusions. The system distinguishes unassessed topics from scored attempts and makes the recommendation explanation visible. These design choices help learners question predictions and reduce the chance that a missing score is treated as a poor score.' 'Body Text'
    New-WordParagraph $document 'Local SQLite storage limits the academic workflow to one installation. The optional Gemini feature sends selected learning inputs after consent. Academic planning works offline and provider errors have an explicit outcome. The demonstration should use fictional course records and a fictional profile image. Team members should omit credentials, key material and raw audit content from evidence. Key files and backups require restricted storage, and an institution would need its own policy before deploying the system with real records.' 'Body Text'
    New-WordParagraph $document 'The collected regressions and responsive captures show how automated evidence helps isolate changes to confirmed state, error handling and package behavior. Human checks still matter for focus order, accessibility, comprehension and utility. The next evaluation should record what users actually do, where a task blocks them and which fixes are verified. Those observations belong with the tested build, alongside estimates and recorded effort, so the team can explain which engineering decisions held up in practice.' 'Body Text'
    Add-Heading $document 'References' 1
    New-WordParagraph $document 'Camarines Sur Polytechnic Colleges. (2026a, December 10). CS 3110 capstone manuscript template [Course template].' 'Bibliography'
    New-WordParagraph $document 'Camarines Sur Polytechnic Colleges. (2026b, December 13). SE1 capstone project final project instructions [Assignment brief].' 'Bibliography'
    New-WordParagraph $document 'Camarines Sur Polytechnic Colleges. (2026c). Combined final project guide for CCCS 106 and CS 319 [Assignment guide].' 'Bibliography'
    New-WordParagraph $document 'Kuzilek, J., Hlosta, M., & Zdrahal, Z. (2017). Open University Learning Analytics dataset. Scientific Data, 4, Article 170171. https://doi.org/10.1038/sdata.2017.171' 'Bibliography'
    New-WordParagraph $document 'StudyForge team. (2026). StudyForge concept paper [Unpublished course manuscript].' 'Bibliography'
    New-WordParagraph $document 'StudyForge team. (2026, December 13). StudyForge (Version 1.0.0 candidate, commit 8d9d888) [Computer software]. GitHub. https://github.com/Jiannxyz/Studyforge/tree/8d9d888' 'Bibliography'

    # Appendices
    Add-Heading $document 'Appendix A. Requirement-to-design-to-code baseline' 1
    New-WordParagraph $document 'N-01 covers learner records and progress. N-02 covers prioritization, planning and study workflow. N-03 covers account ownership, oversight and recovery. N-04 covers consented AI learning assistance. N-05 covers quality and operational needs. The requirement IDs join this table to the verification rows in Appendix B.' 'Body Text'
    $appendixReqRows = foreach ($item in $requirements) {
        @($item.req_id, $item.stakeholder_need, $item.design_ref, $item.code_ref)
    }
    Add-TableCaption $document 14 'Requirement appendix'
    Add-Table $document @('ID', 'Stakeholder need', 'Design reference', 'Code reference') $appendixReqRows @(85, 80, 130, 155)
    Add-Heading $document 'Appendix B. Requirement test case mapping' 1
    $testCases = Import-Csv (Join-Path $Root 'docs\testing\test_cases.csv')
    $testRows = foreach ($case in $testCases) {
        $evidencePointer = if ([string]::IsNullOrWhiteSpace($case.pytest_node)) {
            'Manual gate; see docs/testing/test_cases.csv'
        } else {
            ($case.pytest_node -split '::', 2)[1]
        }
        @($case.test_id, $case.req_ids, $case.status, $evidencePointer)
    }
    Add-TableCaption $document 15 'Test-case appendix'
    Add-Table $document @('Test ID', 'Requirement', 'Status', 'Evidence pointer') $testRows @(60, 95, 60, 235)
    Add-Heading $document 'Appendix C. Reproducibility commands' 1
    New-WordParagraph $document 'Appendix C links to the team review at https://github.com/Jiannxyz/Studyforge/issues?q=is%3Aissue+label%3Aself-review. Team findings and dispositions are still due.' 'Body Text'
    New-WordParagraph $document 'From the repository root, use the configured virtual environment and run:' 'Body Text'
    foreach ($command in @(
        'python -m ruff check .',
        'python -m pytest -q',
        'python tools/check_layers.py src',
        'python tools/trace_check.py docs/testing/requirements.csv docs/testing/test_cases.csv',
        'python tools/pm_toolkit.py pert docs/planning/pert.csv',
        'python tools/pm_toolkit.py risk docs/planning/risks.csv',
        'See the release notes for the Mermaid CLI diagram render command.'
    )) {
        New-WordParagraph $document $command 'Code'
    }
    New-WordParagraph $document 'The manuscript build itself is reproducible with scripts/build_cs3110_manuscript.ps1, which refuses to overwrite an existing output. Rendered diagrams retain editable Mermaid sources next to their PNG forms.' 'Body Text'

    $tocRange = $document.Content.Duplicate
    if (-not $tocRange.Find.Execute($tocMarker)) {
        throw 'The table of contents placeholder was not found.'
    }
    $tocRange.Text = ''
    $tocRange.Collapse(1)
    $toc = $document.TablesOfContents.Add($tocRange, $true, 1, 2)
    $document.Repaginate()
    [void]$toc.Update()
    $document.Repaginate()
    [void]$toc.UpdatePageNumbers()
    $document.Save()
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
