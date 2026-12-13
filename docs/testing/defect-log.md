# Defect and issue log

Documented fixes and open verification gates for application source `8d9d888`.

| ID | Title | Severity | Status | Evidence needed / disposition |
| --- | --- | --- | --- | --- |
| DOC-01 | Previous manuscript exported two empty pages | Medium | Corrected and verified | Prior PDF pages 9 and 19 contained only headers and footers. The verified 27-page export has no blank pages. All 38 contents entries match the PDF bookmarks. |
| DOC-02 | Previous diagram images simplified the editable UML sources | Medium | Corrected in the freeze manuscript | The revised renderer uses the Mermaid definitions directly. |
| GAP-01 | Keyboard accessibility manual verification absent | High | Open | Execute MST-03 and update TC-029 from actual result. |
| GAP-02 | Clean Windows no-Python package verification absent | High | Open | Build/package, execute MST-04, and update TC-035 from actual result. |
| GAP-03 | Human UAT and M2 self-review evidence absent | High | Open | PR #11 has Christian's approval. PR #12 has no submitted review. Complete representative UAT, log genuine M2 findings and review the new documentation PR. |
| GAP-04 | Course/organizational approvals not evidenced in repository | Medium | Open | Instructor/team confirms roster, combined declaration, IAS track, and approved database/AI scope. |

New defects should include reproducible steps, actual/expected result, build
identity, owner, severity rationale, and a link to a genuine test/evidence item.
