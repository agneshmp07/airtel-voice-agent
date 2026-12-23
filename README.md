# Asha: internet support voice agent (Airtel case study)

Asha is an AI voice agent on Bolna for "my internet is not working" calls. She verifies the caller, finds the cause with tools and gives one clear next step, in English or Hindi.

Mesa School case study. Mock API and mock data. Not affiliated with or endorsed by Airtel.

**[Call Asha](https://agneshmp07.github.io/airtel-voice-agent/)** · [Dashboard](https://agneshmp07.github.io/airtel-voice-agent/dashboard.html) · [One-page note](https://agneshmp07.github.io/airtel-voice-agent/one-pager.html)

Try it with test account Kiran: mobile 9100000204 (say each digit), last four 3388, then "My internet is not working since morning".

## What is in this repo

| Part | File |
|---|---|
| Prompt | [agent/prompt.md](agent/prompt.md) |
| Agent settings | [agent/config.json](agent/config.json) |
| Tool JSON | [verify_account](tools/verify_account.json), [check_outage](tools/check_outage.json), [run_line_test](tools/run_line_test.json), [raise_ticket](tools/raise_ticket.json), [transfer_call](tools/transfer_call.json) |
| Test cases | [eval-set.md](eval-set.md) |
| Test log, with every fail | [test-log.md](test-log.md) |
| Pitch deck | [deck.pptx](deck.pptx) |
| Call page and results | [docs/](docs/) |

Bolna agent ID: `049b7b8e-79c2-430d-bd48-ac1ce8b4d9cf`

## Architecture

```mermaid
flowchart LR
  C([Caller]) <-->|web call or phone| B[Bolna]
  B --> S[Speech to text<br/>Deepgram nova-3<br/>backup: Sarvam saaras:v4]
  S --> L[Language model<br/>Azure gpt-4.1-mini<br/>backup: OpenAI gpt-4.1-mini]
  L --> T[Text to speech<br/>ElevenLabs flash v2.5<br/>backup: Sarvam bulbul:v3]
  T --> B
  L <-->|tool calls| A[Mesa mock Airtel API<br/>verify_account, check_outage<br/>run_line_test, raise_ticket]
  L -->|asks for a human<br/>phone calls only| H([Support person])
```

The order is fixed: verify, data left, outage, line test, self-fix, then a ticket after a clear yes.

## Setup

You need Python 3 and a Bolna account. There is nothing to install.

1. Copy `.env.example` to `.env` and fill in the three values. Never commit `.env`.
2. Run `python deploy.py`. It creates or updates two agents from one prompt: phone, and web (no transfer). For your own new agents, delete `agent/agent_id.txt` and `agent/web_agent_id.txt` first.
3. Test it in the Bolna dashboard with a web call.
4. Check a call's tools with `python check_calls.py CALLID=SCENARIO`.
5. After logging a call in `test-log.md`, run `python build_results.py` to update the dashboard.

## Results

Measured on 23 December 2026 from Bolna's call logs.

| Measure | Result |
|---|---|
| Full spoken English call to a ticket | Pass (run 16) |
| Brief scenarios passed | 6 of 12. "Plus 91" and asking for a human fail (the transfer works, the summary was skipped), one call did not finish, three are not run |
| Reply time, real caller | median 1.8 s, worst 5.3 s (3 calls, 55 replies) |
| Reply time, scripted computer voice | median 1.6 s, worst 2.6 s (29 calls, 163 replies) |
| Cost of the full call | $0.1375 for 131 seconds |

Most of the reply time is waiting to be sure the caller has finished. Shorter waits made Asha cut in while callers read out their number.

## Known limits

- "Five zeros" can be misheard. Saying each digit works.
- "Plus 91" before the number: Asha sends 12 digits. The mock API still accepts it.
- Transfer to a human or technician works on phone calls (run 36: answered on the support number), but Asha skipped the short summary first. Two people talking after the transfer was not checked. Bolna cannot transfer web calls, so `deploy.py` builds a second agent for the web page without that tool; it offers a ticket instead.
- Hindi and Hinglish are tested only up to the account details.
- The Mesa Sandbox API has no notify or handoff endpoint (checked in its public API list), so Asha sends no Telegram message or email. The action outside the call is the ticket, sent to `POST /v1/telecom/tickets`.
