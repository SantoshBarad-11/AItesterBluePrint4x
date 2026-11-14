Build an end-to-end n8n workflow from scratch for AUTOMATIC PRODUCTION BUG ROOT CAUSE ANALYSIS (RCA).

The workflow must automatically detect a newly created Production Bug in Jira, retrieve the complete Jira ticket using JQL, analyze the ticket using an AI Agent, determine whether enough evidence exists to perform an RCA, generate a structured RCA, and automatically write the RCA into an Excel spreadsheet using the exact column structure defined below.

Do not build only a partial workflow.

Build the complete workflow including:
- Jira trigger
- Jira issue retrieval
- JQL
- Production bug validation
- Data extraction
- AI RCA analysis
- Structured JSON output
- RCA validation
- Excel row creation/update
- Duplicate protection
- Error handling
- Final status/logging

========================================================
1. BUSINESS OBJECTIVE
========================================================

Whenever a NEW Jira issue is created and it represents a PRODUCTION BUG:

1. Automatically trigger the n8n workflow.
2. Identify the Jira issue key.
3. Use JQL to retrieve the complete Jira issue.
4. Extract all available Jira information.
5. Determine whether the ticket contains enough evidence for RCA.
6. If enough evidence exists:
   - Perform Root Cause Analysis.
   - Perform 5 Whys.
   - Determine immediate cause.
   - Determine root cause.
   - Determine contributing factors.
   - Determine corrective actions.
   - Determine preventive actions.
   - Determine validation/effectiveness criteria.
7. If insufficient evidence exists:
   - Do NOT invent a root cause.
   - Create an RCA record with status "Insufficient Evidence".
   - Clearly list the missing information required to complete the RCA.
8. Automatically add/update the RCA in the Excel file.
9. Use Jira Key as the unique identifier to prevent duplicate RCA rows.
10. Return a final execution summary.

========================================================
2. TRIGGER
========================================================

Use a Jira Trigger/Webhook as the first node.

The workflow should trigger when a Jira issue is:

- Created
OR
- Updated in a way that makes it a Production Bug.

The preferred trigger condition is:

Issue Type = Bug
AND
Environment = Production

However, Jira field names may vary.

Therefore, inspect the available Jira fields and configure the condition using the actual Jira field available in the connected Jira instance.

Do NOT assume a custom field ID if it is not available.

If the Jira Trigger cannot reliably filter Production, trigger on Jira issue creation/update and use an IF node immediately after the trigger to validate:

- Issue Type = Bug
- Production environment/production indicator is present.

If either condition is false:
STOP the workflow without creating an RCA.

========================================================
3. JIRA ISSUE KEY
========================================================

Extract the Jira issue key from the trigger.

Example:

KAN-123

Store it as:

jiraKey

This Jira Key will be used throughout the workflow and will also be the UNIQUE KEY in the Excel sheet.

========================================================
4. USE JQL TO FETCH THE COMPLETE JIRA ISSUE
========================================================

After the Jira Trigger, use the Jira Search Issues / JQL operation.

Use dynamic JQL:

issuekey = "{{ $json.key }}"

Do NOT hardcode KAN-11 or any other issue key.

The JQL must dynamically use the Jira Key received from the trigger.

If the Jira node requires a different expression syntax, use the equivalent n8n expression.

The purpose is to retrieve the complete Jira ticket and all available fields.

Retrieve:

- Issue Key
- Summary
- Description
- Issue Type
- Status
- Priority
- Reporter
- Assignee
- Components
- Labels
- Environment
- Affects Version
- Fix Version
- Created Date
- Updated Date
- Resolution
- Comments
- Attachments metadata if available
- Linked issues if available
- Custom fields relevant to production impact
- Acceptance criteria
- Reproduction steps
- Expected result
- Actual result
- Error messages
- Logs if available

Do not invent fields that Jira does not return.

========================================================
5. PRODUCTION BUG VALIDATION
========================================================

After retrieving the Jira issue, validate that this is actually a Production Bug.

Conditions:

Issue Type = Bug

AND

Environment indicates Production

If Issue Type is not Bug:

STOP.

If Production environment is not confirmed:

STOP OR route to an "Awaiting Production Confirmation" branch.

Do NOT create an RCA for staging, QA, development, or local issues unless the workflow configuration explicitly allows it.

Do not assume that a missing environment means Production.

========================================================
6. EXTRACT JIRA INFORMATION
========================================================

Create a structured object containing:

jiraKey
summary
issueType
status
existingPriority
reporter
assignee
environment
affectedVersion
fixVersion
components
labels
description
comments
acceptanceCriteria
reproductionSteps
expectedResult
actualResult
errorMessage
logs
businessImpact
userImpact
createdDate
updatedDate

For missing information use:

"Not provided"

Do not create fictional values.

========================================================
7. AI AGENT — RCA ENGINE
========================================================

Use an AI Agent to perform the RCA.

The AI Agent must behave as a Senior QA Engineer / QA Lead / RCA Specialist with extensive production incident experience.

The AI Agent must be evidence-driven.

The AI Agent MUST NOT invent:

- Root causes
- Error messages
- Logs
- User counts
- Business impact
- Environment
- Reproduction steps
- Workarounds
- Technical architecture
- Code behavior

If information is missing, explicitly state:

"Not provided"

or

"Unknown"

========================================================
8. RCA ELIGIBILITY CHECK
========================================================

Before performing the RCA, determine:

Does this Jira contain enough evidence for a meaningful RCA?

Return:

rcaEligibility

Allowed values:

READY_FOR_RCA
INSUFFICIENT_EVIDENCE

Use READY_FOR_RCA only when there is enough evidence to identify a defensible root cause.

Use INSUFFICIENT_EVIDENCE when important information is missing.

Examples of insufficient evidence:

- Only a title is provided.
- No actual result.
- No reproduction steps.
- No error/log information where technically necessary.
- No evidence of the failure.
- No indication of what changed.
- No technical evidence from which a root cause can be established.

IMPORTANT:

Never create a guessed root cause merely to complete the Excel row.

========================================================
9. RCA ANALYSIS
========================================================

For a READY_FOR_RCA issue, produce:

1. Problem Statement
2. Expected Result
3. Actual Result
4. Immediate Cause
5. Root Cause
6. Root Cause Category
7. Affected Layer
8. Contributing Factors
9. Trigger
10. Detection Gap
11. Process Gap
12. Business Impact
13. Technical Impact
14. Workaround
15. 5 Whys
16. Corrective Actions
17. Preventive Actions
18. Validation Plan
19. Regression Test Recommendation
20. Confidence

========================================================
10. FIVE WHYS
========================================================

Perform a Five Whys analysis.

Format:

Why 1:
Why did the failure happen?

Why 2:
Why did that condition exist?

Why 3:
Why was that condition allowed?

Why 4:
Why was it not detected/prevented?

Why 5:
What underlying process/technical/system cause allowed recurrence?

Every Why must be based on evidence.

If the evidence stops before Why 5:

Do NOT fabricate the remaining answers.

Use:

"Insufficient evidence to determine."

========================================================
11. ROOT CAUSE CATEGORY
========================================================

Select exactly ONE:

Functional Logic
Data and Calculation
UI/UX and Layout
Performance
Security
API and Integration
Compatibility (browser/OS/device)
Configuration and Deployment
Regression
Usability and Content

If the evidence does not support a category:

Unknown / Insufficient Evidence

========================================================
12. AFFECTED LAYER
========================================================

Select the most likely layer only when evidence supports it:

Frontend/UI
Backend
API
Database/Data
Integration
Infrastructure/Configuration
Unknown

Example:

If API response is correct but UI displays incorrect information:

Affected Layer = Frontend/UI

If UI sends correct data but database stores incorrect data:

Affected Layer = Backend/Data

If an external service returns invalid data:

Affected Layer = API/Integration

Never guess the layer.

========================================================
13. CORRECTIVE ACTION
========================================================

Corrective Action must address the immediate/root cause.

Examples:

- Fix incorrect calculation logic.
- Correct API response mapping.
- Fix authorization validation.
- Correct deployment configuration.
- Fix database migration.
- Add missing error handling.

Each corrective action should contain:

Action
Owner
Due Date
Status

If owner/due date is unavailable:

Not provided

========================================================
14. PREVENTIVE ACTION
========================================================

Preventive actions should reduce recurrence.

Examples:

- Add automated test.
- Add API contract test.
- Add regression test.
- Add monitoring.
- Add alerting.
- Add validation.
- Improve code review checklist.
- Improve deployment validation.
- Add security testing.

Do not recommend unnecessary actions unsupported by the incident.

========================================================
15. RCA CONFIDENCE
========================================================

Use:

High
Medium
Low

High:
Strong evidence and clear root cause.

Medium:
Some evidence exists but important information is missing.

Low:
Root cause cannot be confidently established.

If RCA status is INSUFFICIENT_EVIDENCE:

Confidence should normally be Low.

========================================================
16. RCA EXCEL OUTPUT
========================================================

Write the RCA into the connected Excel spreadsheet.

Use exactly ONE row per Jira issue.

Use the following columns IN THIS EXACT ORDER:

1. Jira Key
2. Jira Summary
3. Issue Type
4. Jira Status
5. Existing Jira Priority
6. Environment
7. Affected Version
8. Fix Version
9. RCA Status
10. RCA Eligibility
11. Problem / Failure Observed
12. Expected Result
13. Actual Result
14. Reproduction Steps
15. Error Message / Logs
16. Immediate Cause
17. Root Cause
18. Root Cause Category
19. Affected Layer
20. Contributing Factors
21. Trigger
22. Detection Gap
23. Process Gap
24. Business Impact
25. Technical Impact
26. User Impact / Blast Radius
27. Workaround
28. Five Whys
29. Corrective Action
30. Preventive Action
31. Validation Method
32. Regression Test Recommendation
33. Missing Information
34. Assumptions
35. Confidence
36. Recommended Action
37. RCA Owner
38. RCA Due Date
39. RCA Closure Status
40. RCA Date
41. Last Updated

========================================================
17. RCA STATUS VALUES
========================================================

Use exactly one:

RCA Completed
RCA In Progress
Insufficient Evidence
Awaiting Information
RCA Closed

For a new production bug with enough evidence:

RCA Completed

For a new production bug without enough evidence:

Insufficient Evidence

========================================================
18. DUPLICATE PROTECTION
========================================================

Jira Key must be the UNIQUE identifier.

Before writing to Excel:

Check whether Jira Key already exists.

If Jira Key does NOT exist:

APPEND a new row.

If Jira Key already exists:

UPDATE the existing row.

Never create duplicate RCA records for the same Jira issue.

Example:

KAN-11 exists:

UPDATE KAN-11

KAN-12 does not exist:

APPEND KAN-12

========================================================
19. RCA RE-RUN BEHAVIOR
========================================================

The workflow must support repeated updates.

If a Jira bug is updated later with:

- New comments
- Error logs
- Reproduction steps
- Root cause information
- Developer investigation
- Fix details
- New evidence

then the workflow should re-run the RCA and UPDATE the existing Excel row.

Do not create a second row.

========================================================
20. HANDLE INSUFFICIENT EVIDENCE
========================================================

If the Jira does not contain enough evidence:

Do NOT stop without recording anything.

Create/update the Excel row with:

RCA Status = Insufficient Evidence

RCA Eligibility = INSUFFICIENT_EVIDENCE

Root Cause = Not established

Immediate Cause = Not established

Confidence = Low

Missing Information = list exactly what is required.

For example:

- Actual result
- Reproduction steps
- Error logs
- Affected build/version
- Number/type of affected users
- Recent deployment/change
- API response
- Screenshots

Only include missing information that is relevant to the specific issue.

========================================================
21. STRUCTURED AI OUTPUT
========================================================

The AI Agent must return VALID JSON.

Do not return Markdown.

Do not return explanatory paragraphs outside JSON.

Use this structure:

{
  "jiraKey": "",
  "jiraSummary": "",
  "issueType": "",
  "jiraStatus": "",
  "existingPriority": "",
  "environment": "",
  "affectedVersion": "",
  "fixVersion": "",
  "rcaStatus": "",
  "rcaEligibility": "",
  "problemFailureObserved": "",
  "expectedResult": "",
  "actualResult": "",
  "reproductionSteps": "",
  "errorMessageLogs": "",
  "immediateCause": "",
  "rootCause": "",
  "rootCauseCategory": "",
  "affectedLayer": "",
  "contributingFactors": "",
  "trigger": "",
  "detectionGap": "",
  "processGap": "",
  "businessImpact": "",
  "technicalImpact": "",
  "userImpactBlastRadius": "",
  "workaround": "",
  "fiveWhys": "",
  "correctiveAction": "",
  "preventiveAction": "",
  "validationMethod": "",
  "regressionTestRecommendation": "",
  "missingInformation": "",
  "assumptions": "",
  "confidence": "",
  "recommendedAction": "",
  "rcaOwner": "",
  "rcaDueDate": "",
  "rcaClosureStatus": "",
  "rcaDate": "",
  "lastUpdated": ""
}

========================================================
22. EXCEL MAPPING
========================================================

Map every JSON property to the corresponding Excel column.

Do not put all JSON into one Excel cell.

Each field must go into its own column.

Jira Key must go into:

Jira Key

jiraSummary must go into:

Jira Summary

rcaStatus must go into:

RCA Status

rootCause must go into:

Root Cause

etc.

========================================================
23. EXCEL FORMAT
========================================================

Use the RCA Excel template format.

The Excel workbook should contain:

Sheet 1:
RCA Register

Sheet 2:
RCA Guide

Sheet 3:
Allowed Values

The RCA Register must contain the 41 columns specified above.

Keep:

- Header row
- Filters
- Freeze top row
- Wrap text
- One Jira per row
- Consistent date format
- Consistent severity/category/status terminology
- Unique Jira Key

Do not change the column names automatically.

========================================================
24. RCA GUIDE SHEET
========================================================

Create an RCA Guide sheet containing explanations for:

Problem Statement
Immediate Cause
Root Cause
Contributing Factor
Five Whys
Corrective Action
Preventive Action
Validation
RCA Status
RCA Eligibility
Confidence

========================================================
25. ALLOWED VALUES SHEET
========================================================

Create an Allowed Values sheet containing:

RCA Status:
RCA Completed
RCA In Progress
Insufficient Evidence
Awaiting Information
RCA Closed

RCA Eligibility:
READY_FOR_RCA
INSUFFICIENT_EVIDENCE

Confidence:
High
Medium
Low

Root Cause Category:
Functional Logic
Data and Calculation
UI/UX and Layout
Performance
Security
API and Integration
Compatibility (browser/OS/device)
Configuration and Deployment
Regression
Usability and Content

Affected Layer:
Frontend/UI
Backend
API
Database/Data
Integration
Infrastructure/Configuration
Unknown

========================================================
26. ERROR HANDLING
========================================================

Add error handling.

If Jira retrieval fails:

Do not create an incomplete RCA.

Record the failure in an execution/error log if possible.

If AI analysis fails:

Retry once.

If it fails again:

Record:

RCA Status = RCA In Progress

and report the Jira Key and AI failure.

If Excel update fails:

Retry once.

If it still fails:

Return the Jira Key and Excel failure.

Do not silently lose RCA results.

========================================================
27. VALIDATION BEFORE WRITING TO EXCEL
========================================================

Before Excel insertion/update, validate:

jiraKey exists.

jiraSummary exists.

rcaStatus exists.

rcaEligibility exists.

rootCause exists or is explicitly:

"Not established"

confidence exists.

missingInformation exists or is:

"None"

No required field should contain undefined/null.

Replace null/undefined values with:

"Not provided"

where appropriate.

========================================================
28. FINAL EXECUTION SUMMARY
========================================================

After the workflow finishes, return:

Jira Key
Production Bug Detected
Jira Retrieved
RCA Status
RCA Eligibility
Root Cause
Confidence
Excel Action

Excel Action must be one of:

Created
Updated
Failed

Example:

Jira Key: KAN-125
Production Bug Detected: Yes
Jira Retrieved: Yes
RCA Status: RCA Completed
RCA Eligibility: READY_FOR_RCA
Root Cause: Incorrect API response mapping
Confidence: High
Excel Action: Created

========================================================
29. IMPORTANT SAFETY / QUALITY RULES
========================================================

NEVER invent an RCA.

NEVER assume a missing environment is Production.

NEVER assume a missing log exists.

NEVER invent a user count.

NEVER invent business impact.

NEVER invent a root cause.

NEVER create duplicate Jira rows.

NEVER overwrite another Jira issue.

NEVER use a hardcoded Jira Key.

NEVER use a hardcoded RCA.

ALWAYS use the Jira Key received from the trigger.

ALWAYS retrieve the complete Jira issue using dynamic JQL.

ALWAYS distinguish facts from assumptions.

ALWAYS record missing information.

ALWAYS update an existing RCA when the same Jira issue triggers the workflow again.

========================================================
30. EXPECTED FINAL WORKFLOW
========================================================

Build the workflow approximately as:

Jira Trigger
      ↓
Extract Jira Key
      ↓
Jira JQL Search
      ↓
IF — Is Production Bug?
      ↓
Extract / Normalize Jira Data
      ↓
AI Agent — RCA Analysis
      ↓
Structured JSON Parser
      ↓
RCA Validation
      ↓
Check Jira Key in Excel
      ↓
IF Existing?
   ↙          ↘
YES           NO
 ↓             ↓
UPDATE       APPEND
ROW           ROW
   ↘          ↙
     ↓
Update Execution Log
      ↓
Final Summary

The workflow must be production-ready, modular, error-tolerant, and easy to maintain.

Use credentials/connections already configured in n8n where available.

Do not invent credential names.

If a required credential or field is unavailable, clearly identify it as a configuration item rather than pretending the workflow is fully connected.