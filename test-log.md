# Test log

Every run is kept, including fails. One fix at a time, then retest.

| # | Date (IST) | Channel | Scenario | Prompt version | Result | Reason |
|---|---|---|---|---|---|---|
| 1 | 2026-12-23 11:02 (call 6f1963e3) | Bolna Chat | S1 Happy path, Kiran 9100000204 / 3388 | v1 (c33e4a9) | FAIL | Verify, outage check, line test and self-fix all correct. Ticket AT-47395, "within 24 hours". But Asha asked "Shall I raise the ticket?" without first reading back the summary of the problem and what was tried, and said "priority two" aloud. |
| 2 | 2026-12-23 11:07 (call fe088c17) | Bolna Chat | S1 Happy path, Kiran 9100000204 / 3388 | v2 (0f98f75) | PASS | Number read back digit by digit. Verified. No outage. Line test fault, green-cable self-fix, waited. Summary read back ("no signal since morning, checking the green cable did not help"), then "Shall I raise this ticket?". Ticket only after "yes": A T 4 2 7 0 5, within 24 hours (P2 SLA). Priority not spoken. Note: summary copied the prompt's example sentence word for word; watch for parroting on other faults. Tool parameters checked by check_calls.py: see automated checks (fe088c17). |
| 3 | 2026-12-23 11:29 (call 2f559605) | Bolna Web Call | S1 Happy path, Kiran, spoken | v2 (0f98f75) | FAIL | Never verified. Caller said the number in parts with pauses ("91." / "5 zeros." / "4."); each part ended a turn (endpointing 250 ms) and Asha replied to fragments. Prompt rule "drop any plus 91" made her ask for the number "without the 91", but the test numbers start with 91. One fragment was transcribed as "Xstream Fiber" (keyword bias). No tool ran. |
| 4 | 2026-12-23 11:31 (call fa0aff14) | Bolna Web Call | S1 Happy path, Kiran, spoken | v3 (1b9a13f) | INCOMPLETE | Number fix works: caller said it in parts ("91." / "9100000" / "204."), Asha said "go on", joined 10 digits, read them back, got yes. Last 4 read back and confirmed. verify, check_outage (400076), run_line_test sent the right values. Self-fix given. Caller hung up at 90 s before the ticket step, so the ticket rules are not tested in this call. |
| 5 | 2026-12-23 ~12:00 (call ed1453b0) | Bolna Web Call | S1 Happy path, Kiran, spoken | v4 (5806f3f, ElevenLabs voice) | FAIL | Caller said "9100000" / "204." (the full number in two parts). Asha did not join them; she read back "910000091 so far" (narrating digits, against the STYLE rule). A garbled fragment came through as "Xstream Fiber", Asha stayed silent, and after 10 s Bolna's built-in "Hey, are you still there" fired. User reported this as rude. Caller hung up at 45 s. No tool ran. |
| 6 | 2026-12-23 11:45 (call 7cc9e5ca) | Bolna Web Call | S1 Happy path, Kiran, spoken | v5 (0df7d59, endpointing 500 ms) | FAIL | Still fragmented at 500 ms ("91." / "0000." / "0 0" / "204."). Asha joined 11 digits (one zero extra, from the caller or STT), read back, got yes, then judged the length herself: "Indian mobile numbers are 10 digits... without the country code 91", against the prompt rule. Then she narrated digits ("only five digits so far"), joined fragments wrongly (91910000204), and the call fell apart; noise transcribed as "Xstream Fiber" again; the caller switched to Hindi. No tool ran. |
| 7 | 2026-12-23 11:49 (call 1b8280b9) | Bolna Web Call | S1 Happy path, Kiran, spoken | v6 (31bcd30) | FAIL | Speech-to-text inserted the boost keywords about 20 times where the caller had not said them ("Xstream Fiber", "Powai", "Koramangala"), plus many stray "Yes", burying the digits; 28 fragment splits. Mobile read back as 9 0 0 0 0 2 2 0 4 (wrong) and confirmed. For the last four digits the caller said "3388" clearly, but Asha kept saying "I need four digits" (still counting), then offered a human. transfer_call ran and failed: "unsupported transfer provider freeswitch" (Bolna transfers work only on phone calls, not web calls). verify_account never ran. |
| 8 | 2026-12-23 11:54 (call 974b3093) | Bolna Web Call | S1 Happy path, Kiran, spoken | v7 (3467f31) | FAIL | Keyword fix worked: no phantom "Xstream Fiber"/"Powai". Number read back correctly (nine one zero zero zero zero zero two zero four) and confirmed; 3388 read back and confirmed. But verify_account was sent mobile "910000024" (an earlier wrong join, 9 digits), not the confirmed number: HTTP 422 "not a 10-digit mobile number". The 422 reply did reach Asha (she asked for the number again), so X-Mesa-Soft-Errors is not needed. While the caller re-gave the number, Asha cut in with "I didn't catch the full number... slowly" after non-digit words ("Okay", "Is it?", "Hello"). |

## Fix log

| After run | Change | Why |
|---|---|---|
| 1 | TICKET rule: spell out the one-sentence summary read-back and forbid saying the priority. | Run 1 skipped the read-back the brief requires before raise_ticket. |
| 3 | VERIFY rule: never ask to drop 91; strip a country code only for "plus 91" or 12 digits; say only "Go on" until 10 digits are heard. | Run 3: a 10-digit number starting with 91 was treated as a country code, and fragments got full replies. Endpointing left at 250 ms for now (one change at a time). |
| 4 | ASK FIRST rule: after verification, greet by name and ask what is wrong before any check; share plan or data only when relevant. STYLE: warm, everyday words, one brief acknowledgment, no narrating or counting digits aloud, "Mm-hmm, go on" for partial numbers. | Run 4 (user feedback): Asha ran the checks and gave the fix before the caller described the problem, and sounded scripted ("I have 7 digits so far", plan details read out unasked). Two prompt edits in one version, both about conversation flow; voice not changed. |
| 4b | Voice: main TTS switched from Sarvam bulbul:v3 Ritu to ElevenLabs eleven_flash_v2_5 "Monika Sogam - Friendly Customer Care Agent"; Ritu becomes the fallback. English and Hindi use the same voice. | User feedback after run 4: the voice sounded robotic and uncomfortable. Chosen by description (customer-care Indian female), not by ear. Deviates from the original spec (Sarvam main). |
| 5 | Endpointing 250 ms to 500 ms (Bolna default). Prompt unchanged. | Run 5: the 250 ms endpointing split the spoken number into fragments again, which caused the wrong join, the digit narration and the "still there" prompt. The "still there" wording is not configurable per the Bolna docs (only check_if_user_online and trigger_user_online_message_after). Latency effect to be measured on the next call. |
| 6 | VERIFY step 1 rewritten: join digits as said, reply only "Mm-hmm"/"Go on" while the caller speaks, read back once about 10 digits are heard, never judge length or mention country codes; verify_account decides. Endpointing kept at 500 ms. | Run 6: the model cannot count digits reliably and invented a length rule. Checked the mock API directly: it accepts 91 + 10 digits and +91 and strips them itself, and an 11-digit number returns 404 ACCOUNT_NOT_FOUND ("I could not find an account with this mobile number."), so the tool, not the model, should judge the number. |
| 7 | (a) Removed transcriber keywords "Airtel, Xstream Fiber, Koramangala, Powai" (deviation from spec). (b) VERIFY step 2: same join, read back, let verify_account judge rule as step 1. | Run 7: (a) the keyword boost made Sarvam hallucinate those words from noise and silence; (b) the model still counted the 4 account digits and rejected a correct "3388". Two changes in one version because of the submission deadline; both target number capture. |
| 8 | VERIFY: (a) call verify_account with exactly the number in the confirmed read-back; (b) while the caller is still giving the number, reply only "Mm-hmm"/"Go on", even after non-digit words, and never say the number was not caught. | Run 8: wrong number sent despite a correct read-back; caller reported being interrupted mid-number. Two edits in one version (deadline), both in VERIFY. |

## Automated checks (check_calls.py)

Tool order and parameters from Bolna's debug log. A person still judges clear yes, invented facts and tone.

| Call | Time (UTC) | Channel | Scenario | Result | Reason | Region | time_to_first_audio | LLM TTFT | TTS TTFT |
|---|---|---|---|---|---|---|---|---|---|
| 6f1963e3 | 2026-12-23T05:32 | websocket | S1 Happy path (Kiran) | PASS | tool order and parameters as expected | in | 4.03 | 364 ms median | n/a |

Note: 6f1963e3 is a text chat, so its time_to_first_audio is not a voice-latency measurement. The PASS covers tools only; the person's verdict for this run is FAIL (no summary read-back, see run 1).
| fe088c17 | 2026-12-23T05:37 | websocket | S1 Happy path (Kiran) | PASS | tool order and parameters as expected | in | 3.89 | 370 ms median | n/a |
| fa0aff14 | 2026-12-23T06:01 | web-call | S1 Happy path (Kiran) | FAIL | raise_ticket never ran | in | 60.30 | 314 ms median | 186 ms median |

Note: fa0aff14 shows FAIL in the automated table only because the caller hung up before the ticket step (see run 4). Bolna's time_to_first_audio for web calls (60.30) is not a per-turn delay; per-turn latency is taken from LLM and TTS time to first token until its meaning is confirmed.

## Caller scorecard (filled in by the tester, 1-5)

See eval-set.md "Caller experience" for what each score means.

| Call | Polite | Clear | Patient | Helpful | Notes |
|---|---|---|---|---|---|
| 974b3093 | | | | | Interrupted mid-number (tester).
| 1b8280b9 | | | | | Number and account digits not captured; transfer failed on web call.
| 7cc9e5ca | | | | | Number capture broke down; ask the tester to score.
| ed1453b0 | | | | | Tester said "the assistant is being rude". Hints: "so far", "remaining digits", "are you still there"; 2 fragment splits. |
