# i18n-language-toggle Specification

## Purpose
Provide a Traditional Chinese (`zh-Hant`) ⇄ English (`en`) language toggle for the UI chrome and
for compliance report generation/translation, including locale resolution, persistence, and
machine-translation disclosure.

## Requirements
### Requirement: Language Toggle Control
The UI SHALL present a language toggle control in the global header that switches the active
locale between Traditional Chinese (`zh-Hant`) and English (`en`). The control SHALL be
available on every route and SHALL indicate the currently active locale.

#### Scenario: Toggle visible on every route
- **WHEN** the user is on the home, jobs list, or job debug route
- **THEN** the header displays the language toggle showing the active locale

#### Scenario: Switching locale updates chrome immediately
- **WHEN** the user activates the toggle to the inactive locale
- **THEN** all UI chrome re-renders in the selected locale without a page reload

### Requirement: Default Locale From Browser Language
On a visitor's first session (no stored preference), the system SHALL resolve the default
locale from `navigator.language`: a value beginning with `zh` SHALL resolve to `zh-Hant`,
otherwise the default SHALL be `en`.

#### Scenario: Browser prefers Chinese
- **WHEN** there is no stored language preference and `navigator.language` starts with `zh`
- **THEN** the initial active locale is `zh-Hant`

#### Scenario: Browser prefers a non-Chinese language
- **WHEN** there is no stored language preference and `navigator.language` does not start with `zh`
- **THEN** the initial active locale is `en`

### Requirement: Persisted Explicit Preference
When the user explicitly selects a locale, the system SHALL persist it to `localStorage` and
SHALL use the stored value as the active locale on subsequent visits, overriding the
browser-language default.

#### Scenario: Explicit choice survives reload
- **WHEN** the user selects a locale and later reloads or revisits the app
- **THEN** the previously selected locale is active regardless of `navigator.language`

### Requirement: Localized UI Chrome
The system SHALL render all user-facing UI chrome strings through react-i18next translation
keys, covering navigation, buttons, labels, status text, upload prompts, empty states, and
debug-view labels. A missing `zh-Hant` resource SHALL fall back to the `en` resource
(`fallbackLng: 'en'`), never to the raw translation key.

#### Scenario: Chrome rendered in active locale
- **WHEN** the active locale is `zh-Hant`
- **THEN** header, navigation, and status strings render in Traditional Chinese

#### Scenario: Missing translation falls back to English
- **WHEN** a key has no `zh-Hant` resource and the active locale is `zh-Hant`
- **THEN** the English resource is shown instead of the raw key

### Requirement: Document Language Attribute
The system SHALL set `document.documentElement.lang` to the active locale so assistive
technology and font selection reflect the displayed language.

#### Scenario: lang attribute tracks active locale
- **WHEN** the active locale is `zh-Hant`
- **THEN** the root `<html>` element has `lang="zh-Hant"`

### Requirement: Report Generated In Active Locale
The system SHALL send the active locale with the analysis request so the report is generated in
that language.

#### Scenario: Submission locale drives report language
- **WHEN** the user submits a document while the active locale is `zh-Hant`
- **THEN** the analysis request carries `zh-Hant` and the resulting report is generated in Traditional Chinese

### Requirement: Localized Report Retrieval With Disclaimer
Switching the UI language SHALL NOT by itself translate or re-fetch the report. When the active
locale differs from the report's generation locale, the UI SHALL show an explicit "Translate"
control; only when the user activates it SHALL the UI request the report with the active locale
(`?lang=`) and then display a machine-translation disclaimer indicating the original is
authoritative (with an action to return to the original). The translate control SHALL be disabled
while a translation is in flight. When the active locale matches the report's generation locale,
neither a translate control nor a disclaimer SHALL be shown.

#### Scenario: Switching UI language does not auto-translate the report
- **WHEN** a report was generated in `en` and the user switches the UI to `zh-Hant`
- **THEN** the chrome re-renders in Traditional Chinese, the report remains in English, and an explicit "Translate" control is shown (no fetch is issued yet)

#### Scenario: Explicit translation shows the translated copy with disclaimer
- **WHEN** the user activates the "Translate" control while viewing an `en` report with the UI in `zh-Hant`
- **THEN** the UI fetches the report with `?lang=zh-Hant` and shows a "machine translation, refer to the original" disclaimer

#### Scenario: Viewing in the original locale shows no disclaimer
- **WHEN** the active locale matches the report's generation locale
- **THEN** the original report is shown with no machine-translation disclaimer and no translate control

### Requirement: Jobs List Does Not Translate Rows
The jobs list SHALL render each row in that report's own generation language with a language
badge and SHALL NOT translate report content on list render. Translation SHALL be triggered only
when a report is opened.

#### Scenario: Mixed-language list renders without translation
- **WHEN** the jobs list contains reports generated in both `en` and `zh-Hant`
- **THEN** each row shows its own language with a badge and no translation requests are issued for the list

#### Scenario: Translation deferred to open
- **WHEN** the user opens a report whose generation language differs from the active locale
- **THEN** the translation request is issued at that point, not earlier
