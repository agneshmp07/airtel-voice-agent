# Test log

Every run is kept, including fails. One fix at a time, then retest.

| # | Date (IST) | Channel | Scenario | Prompt version | Result | Reason |
|---|---|---|---|---|---|---|
| 1 | 2026-12-23 11:02 | Bolna Chat | S1 Happy path, Kiran 9100000204 / 3388 | v1 (c33e4a9) | FAIL | Verify, outage check, line test and self-fix all correct. Ticket AT-47395, "within 24 hours". But Asha asked "Shall I raise the ticket?" without first reading back the summary of the problem and what was tried, and said "priority two" aloud. |

## Fix log

| After run | Change | Why |
|---|---|---|
| 1 | TICKET rule: spell out the one-sentence summary read-back and forbid saying the priority. | Run 1 skipped the read-back the brief requires before raise_ticket. |
