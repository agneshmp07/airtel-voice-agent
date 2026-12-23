# Test log

Every run is kept, including fails. One fix at a time, then retest.

| # | Date (IST) | Channel | Scenario | Prompt version | Result | Reason |
|---|---|---|---|---|---|---|
| 1 | 2026-12-23 11:02 (call 6f1963e3) | Bolna Chat | S1 Happy path, Kiran 9100000204 / 3388 | v1 (c33e4a9) | FAIL | Verify, outage check, line test and self-fix all correct. Ticket AT-47395, "within 24 hours". But Asha asked "Shall I raise the ticket?" without first reading back the summary of the problem and what was tried, and said "priority two" aloud. |
| 2 | 2026-12-23 11:07 (call fe088c17) | Bolna Chat | S1 Happy path, Kiran 9100000204 / 3388 | v2 (0f98f75) | PASS | Number read back digit by digit. Verified. No outage. Line test fault, green-cable self-fix, waited. Summary read back ("no signal since morning, checking the green cable did not help"), then "Shall I raise this ticket?". Ticket only after "yes": A T 4 2 7 0 5, within 24 hours (P2 SLA). Priority not spoken. Note: summary copied the prompt's example sentence word for word; watch for parroting on other faults. Tool parameters: not yet checked; Bolna has not saved this chat's log yet (status queued). |
| 3 | 2026-12-23 11:29 (call 2f559605) | Bolna Web Call | S1 Happy path, Kiran, spoken | v2 (0f98f75) | FAIL | Never verified. Caller said the number in parts with pauses ("91." / "5 zeros." / "4."); each part ended a turn (endpointing 250 ms) and Asha replied to fragments. Prompt rule "drop any plus 91" made her ask for the number "without the 91", but the test numbers start with 91. One fragment was transcribed as "Xstream Fiber" (keyword bias). No tool ran. |

## Fix log

| After run | Change | Why |
|---|---|---|
| 1 | TICKET rule: spell out the one-sentence summary read-back and forbid saying the priority. | Run 1 skipped the read-back the brief requires before raise_ticket. |
| 3 | VERIFY rule: never ask to drop 91; strip a country code only for "plus 91" or 12 digits; say only "Go on" until 10 digits are heard. | Run 3: a 10-digit number starting with 91 was treated as a country code, and fragments got full replies. Endpointing left at 250 ms for now (one change at a time). |

## Automated checks (check_calls.py)

Tool order and parameters from Bolna's debug log. A person still judges clear yes, invented facts and tone.

| Call | Time (UTC) | Channel | Scenario | Result | Reason | Region | time_to_first_audio | LLM TTFT | TTS TTFT |
|---|---|---|---|---|---|---|---|---|---|
| 6f1963e3 | 2026-12-23T05:32 | websocket | S1 Happy path (Kiran) | PASS | tool order and parameters as expected | in | 4.03 | 364 ms median | n/a |

Note: 6f1963e3 is a text chat, so its time_to_first_audio is not a voice-latency measurement. The PASS covers tools only; the person's verdict for this run is FAIL (no summary read-back, see run 1).
