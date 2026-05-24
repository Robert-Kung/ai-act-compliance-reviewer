# frontend-pdf-export Specification

## Purpose
TBD - created by archiving change frontend-phase1. Update Purpose after archive.
## Requirements
### Requirement: PDF Export from Report Page
The frontend SHALL provide a "Export PDF" action on the results page that triggers a PDF generation flow.

#### Scenario: PDF action available on results
- **WHEN** the user has a successfully completed analysis displayed on the results page
- **THEN** a visible "Export PDF" button is rendered in the report header area

#### Scenario: PDF action triggers print flow
- **WHEN** the user clicks "Export PDF"
- **THEN** the browser displays the print preview or initiates PDF download via `window.print()`

---

### Requirement: PDF Content Requirements
The exported PDF SHALL contain a complete representation of the compliance report suitable for archival and sharing.

#### Scenario: Header content
- **WHEN** the PDF is rendered
- **THEN** the first page displays system name, ISO 8601 analysis date, and job_id

#### Scenario: Body content
- **WHEN** the PDF is rendered
- **THEN** it includes (a) executive summary if present, (b) the complete list of compliance gaps with severity, title, description, suggestion, tags, confidence, and legal references

#### Scenario: Footer disclaimer
- **WHEN** the PDF is rendered
- **THEN** each page footer displays the watermark "For informational purposes only — not legal advice"

#### Scenario: Interactive elements excluded
- **WHEN** the PDF is rendered
- **THEN** buttons, tabs, expand chevrons, hover states, and the right-side legal panel are not present in the printed output

---

### Requirement: Print Stylesheet
The frontend SHALL provide a `src/styles/print.css` stylesheet implementing `@media print` rules.

#### Scenario: Print stylesheet defines A4 page
- **WHEN** the print stylesheet loads
- **THEN** it declares `@page { size: A4; margin: 20mm; }`

#### Scenario: no-print and pdf-only classes
- **WHEN** an element has class `.no-print`
- **THEN** it is hidden in print media
- **WHEN** an element has class `.pdf-only`
- **THEN** it is hidden on screen and visible in print media

---

### Requirement: CJK Font Support in Print
The PDF output SHALL render Traditional Chinese characters correctly without missing-glyph boxes.

#### Scenario: CJK fonts available in Docker
- **WHEN** the frontend Docker container renders print preview
- **THEN** a CJK-capable font (Noto Sans CJK or equivalent) is available either via system fonts (`fonts-noto-cjk` package) or via embedded web font
- **AND** Traditional Chinese characters render correctly in PDF output

