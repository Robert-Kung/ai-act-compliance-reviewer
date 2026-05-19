# Delta Spec: Frontend API Integration

## ADDED Requirements

### Requirement: Document Upload API Call
`UploadArea` component MUST submit the uploaded file to `POST /api/v1/documents/analyze` and receive a `job_id`.

#### Scenario: Successful upload
- GIVEN the user drops or selects a file
- WHEN the file is submitted
- THEN the component calls `POST /api/v1/documents/analyze` with `multipart/form-data`
- AND stores the returned `job_id` in application state
- AND navigates to the analysis view

#### Scenario: Upload error
- GIVEN the backend returns a non-2xx response
- WHEN the upload completes
- THEN an error message is shown to the user
- AND the upload UI resets to idle state

---

### Requirement: Real-Time Agent Progress via WebSocket
`AgentTrail` component MUST connect to `WS /ws/v1/agents/status/{job_id}` and render live agent step updates.

#### Scenario: Agent in progress
- GIVEN a job_id is in state
- WHEN `AgentTrail` mounts
- THEN it opens a WebSocket to `/ws/v1/agents/status/{job_id}`
- AND each received `AgentMessage` updates the corresponding agent step to WORKING or DONE

#### Scenario: Pipeline complete
- GIVEN the WebSocket receives `{"status": "DONE"}` from Router
- THEN `AgentTrail` marks all steps as complete
- AND triggers fetching the final report

---

### Requirement: Report Display
`SplitView` component MUST fetch and display the real compliance report after pipeline completion.

#### Scenario: Report ready
- GIVEN WebSocket signals DONE
- WHEN `GET /api/v1/reports/{job_id}` is called
- THEN gaps are rendered in the left pane with severity badges
- AND referenced legal text is shown in the right pane
- AND high-severity gaps are shown first (sorted by severity)

---

## MODIFIED Requirements

### Requirement: Mock Data Removal
All hardcoded mock `gaps` and `agentSteps` arrays in `App.tsx` or component files MUST be replaced with data from API responses.
(Previously: static mock arrays used for frontend prototype demo)
