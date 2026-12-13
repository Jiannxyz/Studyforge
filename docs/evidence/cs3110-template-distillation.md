# Official CS 3110 manuscript template distillation

## Reference

- Source supplied with the course: `CS3110_Capstone_Manuscript_Template_updated_2026-12-10 (1).docx`
- SHA-256: `8DA113C12EFE9E3E27988B2E224B30D208C72EC60B2FD5E9888FBB5A371AD847`
- Inspected on: 13 December 2026, Philippine time.

## Layout and retained conventions

The reference is a 17-page, two-section A4 document with 72-point margins,
512 paragraphs, and 21 sample tables. Its built-in Heading, Body Text, Caption,
Bibliography, Table Grid/Colorful Grid, and related Word styles are retained in
the output copy; no replacement template is used. The supplied manuscript
organizes a title/front-matter area followed by requirements/SRS, analysis and
design, architecture, project management, testing/quality assurance, conclusion
and appendices. The samples establish 20+ functional requirements, four use
cases, UML activities/sequences/state, C4-style architecture, patterns, test
evidence, and traceability as expected content.

The final manuscript is generated as a copy of this source. It uses native Word
heading/caption/table styles, named figures/tables, page breaks between major
sections, a table of contents and table/figure lists where Word fields can be
updated. Bracketed instructional prose and placeholder values are not retained
as final findings. Pending human evidence is retained as a clearly labelled
limitation rather than silently removed.

The candidate DOCX was exported with LibreOffice 26.8.3 on Windows. The PDF has 24 pages and 14 rendered figures. All 15 table-of-contents entries agree with their PDF bookmarks. Pages 9 and 19 contain only the running header and footer.

## Content mapping

| Template expectation | Final manuscript source |
| --- | --- |
| Scope, objectives, actors, use cases | `docs/srs/requirements.md`, `docs/srs/use-cases.md` |
| Domain, data, UML models | `docs/srs/data-dictionary.md`, `docs/srs/diagrams/` |
| C4/layers/patterns/ADRs | `docs/architecture/` and `docs/architecture/diagrams/` |
| Test strategy, cases, results, trace | `docs/testing/`, `docs/evidence/` |
| Plans, risks, release controls | `docs/planning/`, `docs/release/` |
| Verified command output | `docs/evidence/pytest.txt`, `coverage.txt`, `check_layers.txt`, `trace_check.txt`, `pert.txt`, `risk.txt` |

This record is a template/reproducibility aid, not a claim of course approval,
human UAT, peer review, or IAS verification.
