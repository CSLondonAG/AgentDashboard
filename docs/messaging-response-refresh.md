# Verified Messaging responses — refresh and coverage

## Current state
The two derived CSVs were added on 1 December 2026 (commit 377f83c9); the 15 December upload did not update them. The original generator has not been recovered. The dashboard does not fetch Salesforce conversation events itself.

## Required refresh inputs
- Salesforce AgentWork: work ID, agent User ID, MessagingSession relationship, accepted and assignment end timestamps (full precision, UTC).
- MessagingSession: session ID/name and Conversation identifier.
- Complete conversation entries, including sender identity/role, event type and timestamp, obtained using authorised Salesforce conversation-data access. A normal session-metrics report is not sufficient.

## Derivation contract (to validate against the original November records)
1. Extract all accepted human-agent assignments for the reporting period, including repeats/transfers.
2. Retrieve the complete conversation event history for each affected session, with pagination. Resolve the sender to the actual Salesforce user. Never infer sender from display name or session owner alone.
3. For each work ID, identify the first genuine agent message by that assigned user within the assignment's accepted-to-ended interval. Exclude bot, system and customer events. Validate overlap/reassignment boundaries against real examples.
4. Record responded and exact elapsed seconds from acceptance, or no_recorded_reply only if complete conversation history and assignment boundaries establish that no matching reply exists. API failures, ambiguous identity, incomplete transcripts or open assignments are unknown; do not manufacture no-reply records.
5. Emit report_messaging_assignment_responses.csv with existing columns (Messaging Session Name, Messaging Session ID, Agent Work ID, Agent User ID, Accepted At UTC, First Response At UTC, First Response Seconds, Response Status). The legacy report_messaging_verified_responses.csv contains the same fields except Response Status and is a first-agent-only compatibility override; preserve that contract if refreshing it.
6. Reconcile unique work IDs to accepted assignments; record extraction timestamps, source counts, coverage, failures and duplicate IDs. Compare to November known cases before accepting the new generator. Publish validated exports together; do not replace a good file with an incomplete extract silently.

## Automation proposal
Run an authorised read-only Salesforce integration after each normal weekly upload; use least-privilege OAuth, approved secure secret storage and a private execution/data location. Do not commit secrets or conversation text. Verify API support, sender mapping, pagination and historical retention in the actual org before enabling a scheduled run. Keep customer transcripts out of this repository. This document is a proposed contract, not a tested Salesforce integration.

## Dashboard behaviour
Coverage matches work ID plus session name for the selected agent/date range. Missing, stale, invalid or ambiguous records cannot establish no-reply counts. Native first-agent response metrics remain provisional when coverage is incomplete. No-response is a review signal, not a finding of misconduct. The current repository is public; review access controls for staff-level performance data before expanding the integration.
