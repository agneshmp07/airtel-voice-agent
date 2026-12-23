# Test log

Every run is kept, including fails. One fix at a time, then retest.

| # | Date (IST) | Channel | Scenario | Prompt version | Result | Reason |
|---|---|---|---|---|---|---|
| 1 | 2026-12-23 11:02 | Bolna Chat | S1 Happy path, Kiran 9100000204 / 3388 | v1 (c33e4a9) | FAIL | Verify, outage check, line test and self-fix all correct. Ticket AT-47395, "within 24 hours". But Asha asked "Shall I raise the ticket?" without first reading back the summary of the problem and what was tried, and said "priority two" aloud. |
| 2 | 2026-12-23 | Bolna Chat | S1 Happy path, Kiran 9100000204 / 3388 | v2 (0f98f75) | PASS | Number read back digit by digit. Verified. No outage. Line test fault, green-cable self-fix, waited. Summary read back ("no signal since morning, checking the green cable did not help"), then "Shall I raise this ticket?". Ticket only after "yes": A T 4 2 7 0 5, within 24 hours (P2 SLA). Priority not spoken. Note: summary copied the prompt's example sentence word for word; watch for parroting on other faults. Tool-call params not visible in Chat logs (tool_call_logs empty). |

## Fix log

| After run | Change | Why |
|---|---|---|
| 1 | TICKET rule: spell out the one-sentence summary read-back and forbid saying the priority. | Run 1 skipped the read-back the brief requires before raise_ticket. |
