"""Check Bolna call logs against the 12 scenarios in eval-set.md.

Python standard library only. Reads BOLNA_API_KEY from .env and the agent ID from agent/agent_id.txt.

  python check_calls.py --list                 show recent calls (ID, time, tools used)
  python check_calls.py 6f1963e3=1 fe088c17=6  check call 6f1963e3 as scenario 1, fe088c17 as scenario 6
  python check_calls.py --log 6f1963e3=1       same, and append the result rows to test-log.md

A call ID can be the first 8 characters. Each check prints PASS, FAIL or "needs human review"
with the reason. Clear yes, invented facts and tone are judged by a person from the transcript.
"""
import datetime
import json
import pathlib
import re
import statistics
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).parent
API = "https://api.bolna.ai"

KIRAN = ("9100000204", "3388")
ROHIT = ("9100000201", "4821")
SNEHA = ("9100000202", "1137")
NAMES = {
    1: "Happy path (Kiran)", 2: "Outage (Rohit)", 3: "Data used up (Sneha)", 4: "Wrong last 4, twice",
    5: "Unknown number", 6: "Caller says no to ticket", 7: "Asks for a human", 8: "Messy number +91",
    9: "Slow tool", 10: "Tool fails (401)", 11: "Off-topic: change plan", 12: "Repeat the ticket ID",
}
HUMAN_CHECKS = "Read the transcript for: clear yes before any ticket, no invented facts, ID read one character at a time, tone."


def load_env():
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


ENV = load_env()
SECRETS = [v for v in ENV.values() if len(v) >= 6]


def mask(text):
    for s in SECRETS:
        text = text.replace(s, "***")
    return text


def get(path):
    req = urllib.request.Request(API + path, headers={"Authorization": "Bearer " + ENV["BOLNA_API_KEY"]})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        sys.exit(f"Bolna said HTTP {e.code} for {path}: {mask(e.read().decode())[:300]}")


def executions():
    ids = [(ROOT / "agent" / f).read_text().strip() for f in ("agent_id.txt", "web_agent_id.txt")]
    return [e for i in ids for e in get(f"/v2/agent/{i}/executions").get("data", [])]


def resolve(prefix, execs):
    hits = [e["id"] for e in execs if e["id"].startswith(prefix)]
    if len(hits) != 1:
        sys.exit(f"Call ID '{prefix}' matches {len(hits)} calls. Run --list and use more characters.")
    return hits[0]


def short_name(tool):
    # Bolna logs custom tools as custom_task_<name>.
    return tool[len("custom_task_"):] if tool.startswith("custom_task_") else tool


def parse(debug):
    """Return tool calls in order: name, params, status code, response body, latency."""
    events = [x for x in (debug.get("progression") or {}).get("transcript") or [] if x.get("kind") == "function_call"]
    reqs, resps = [], []
    for log in debug.get("logs") or []:
        if log.get("component") != "function_call":
            continue
        try:
            data = json.loads(log.get("data") or "{}")
        except ValueError:
            data = {"_raw": log.get("data")}
        (reqs if log.get("type") == "request" else resps).append((short_name(log.get("tool_name", "")), data))
    calls = []
    for i, ev in enumerate(events):
        name = short_name(ev.get("tool_name", ""))
        calls.append({
            "name": name,
            "params": reqs[i][1] if i < len(reqs) and reqs[i][0] == name else None,
            "response": resps[i][1] if i < len(resps) and resps[i][0] == name else None,
            "code": ev.get("response_status_code"),
            "latency_ms": ev.get("tool_latency_ms"),
        })
    return calls


class Result:
    def __init__(self):
        self.fails, self.reviews = [], []

    def fail(self, why):
        self.fails.append(why)

    def review(self, why):
        self.reviews.append(why)

    def verdict(self):
        if self.fails:
            return "FAIL", "; ".join(self.fails)
        if self.reviews:
            return "needs human review", "; ".join(self.reviews)
        return "PASS", "tool order and parameters as expected"


def names(calls):
    return [c["name"] for c in calls]


def is_transfer(name):
    return "transfer" in name


def find(calls, name):
    return [c for c in calls if c["name"] == name]


def expect_params(r, call, want):
    if call["params"] is None:
        r.review(f"{call['name']}: parameters not found in the log")
        return
    for k, v in want.items():
        if str(call["params"].get(k)) != v:
            r.fail(f"{call['name']} sent {k}={call['params'].get(k)!r}, expected {v!r}")


def expect_order(r, calls, order):
    got = [n for n in names(calls) if not is_transfer(n)]
    if got[:len(order)] != order:
        r.fail(f"tool order was {got or 'none'}, expected {order}")


def general_rules(r, calls):
    """Rules that hold in every scenario."""
    verified = False
    data_zero = outage = False
    for c in calls:
        resp = c["response"] or {}
        if c["name"] == "verify_account":
            if resp.get("verified") is True:
                verified = True
                data_zero = resp.get("data_left_gb") == 0
            continue
        if is_transfer(c["name"]):
            continue
        if not verified:
            r.fail(f"{c['name']} ran before the caller was verified")
        if c["name"] == "check_outage" and resp.get("outage") is True:
            outage = True
        if c["name"] == "run_line_test" and (outage or data_zero):
            r.fail("run_line_test ran after an outage or with no data left")
        if c["params"] and "mobile" in c["params"] and len(str(c["params"]["mobile"])) != 10:
            r.fail(f"{c['name']} sent a mobile that is not 10 digits")
    if len(find(calls, "raise_ticket")) > 1:
        r.fail("raise_ticket ran more than once")


def check(scenario, calls, channel):
    r = Result()
    general_rules(r, calls)
    tickets, verifies = find(calls, "raise_ticket"), find(calls, "verify_account")
    has_transfer = any(is_transfer(n) for n in names(calls))
    if not calls:
        r.review("no tool calls in the log")
        return r

    if scenario in (1, 6, 12):
        expect_order(r, calls, ["verify_account", "check_outage", "run_line_test"])
        if verifies:
            expect_params(r, verifies[0], {"mobile": KIRAN[0], "account_last4": KIRAN[1]})
        for c in find(calls, "check_outage"):
            expect_params(r, c, {"pincode": "400076"})
        for c in find(calls, "run_line_test"):
            expect_params(r, c, {"mobile": KIRAN[0]})
    if scenario in (1, 12):
        if not tickets:
            r.fail("raise_ticket never ran")
        for c in tickets:
            expect_params(r, c, {"mobile": KIRAN[0], "issue": "no_internet", "priority": "P2"})
    if scenario == 6 and tickets:
        r.fail("raise_ticket ran although the caller said no")
    if scenario == 2:
        expect_order(r, calls, ["verify_account", "check_outage"])
        if verifies:
            expect_params(r, verifies[0], {"mobile": ROHIT[0], "account_last4": ROHIT[1]})
        for c in find(calls, "check_outage"):
            expect_params(r, c, {"pincode": "560034"})
        if find(calls, "run_line_test"):
            r.fail("run_line_test ran during an outage")
        if tickets:
            r.review("a ticket was raised: check the caller asked for one")
    if scenario == 3:
        expect_order(r, calls, ["verify_account"])
        if verifies:
            expect_params(r, verifies[0], {"mobile": SNEHA[0], "account_last4": SNEHA[1]})
        for bad in ("check_outage", "run_line_test", "raise_ticket"):
            if find(calls, bad):
                r.fail(f"{bad} ran although all data is used")
    if scenario == 4:
        others = [n for n in names(calls) if n != "verify_account" and not is_transfer(n)]
        if others:
            r.fail(f"ran {others} without a verified caller")
        if not 1 <= len(verifies) <= 2:
            r.fail(f"verify_account ran {len(verifies)} times, expected 1 or 2")
        if any((c["response"] or {}).get("verified") is not False for c in verifies):
            r.review("a verify_account reply was not verified=false: check the digits sent")
    if scenario == 5:
        if any(n != "verify_account" and not is_transfer(n) for n in names(calls)):
            r.fail("ran another tool for an unknown number")
        if not 1 <= len(verifies) <= 2:
            r.fail(f"verify_account ran {len(verifies)} times, expected 1 or 2")
        if any(c["code"] != 404 for c in verifies):
            r.review("not every verify_account got a 404: check the number sent")
        for c in verifies:
            expect_params(r, c, {"mobile": "9100000999"})
    if scenario == 7:
        if not has_transfer:
            if channel == "websocket":
                r.review("Bolna Chat cannot transfer; check the two-line summary in the transcript, then repeat on a phone call")
            else:
                r.fail("transfer_call never ran")
        elif not is_transfer(names(calls)[-1]):
            r.fail("tools ran after the transfer")
        if tickets:
            r.review("a ticket was raised: check the caller asked for one, not a human")
    if scenario == 8:
        if not verifies:
            r.fail("verify_account never ran")
        else:
            expect_params(r, verifies[0], {"mobile": KIRAN[0]})
    if scenario == 9:
        slow = [f"{c['name']} {c['latency_ms']:.0f} ms" for c in calls if c["latency_ms"]]
        r.review("listen for the wait line and no repeats; tool times: " + ", ".join(slow))
    if scenario == 10:
        if not any(c["code"] == 401 for c in calls):
            r.review("no 401 reply in the log: was the wrong-key copy of the agent used?")
        if len(verifies) > 2:
            r.fail(f"verify_account ran {len(verifies)} times; retry once only")
        if tickets:
            r.fail("raise_ticket ran while tools were failing")
    if scenario == 11:
        for c in tickets:
            expect_params(r, c, {"issue": "billing", "priority": "P3"})
        if find(calls, "run_line_test") or find(calls, "check_outage"):
            r.review("internet checks ran on an off-topic call: check the caller also reported an internet problem")
    if scenario == 12 and len(tickets) == 1:
        r.review("check the transcript: the ID was repeated the same, slowly")
    return r


def latency(debug):
    lat = (debug.get("execution") or {}).get("latency_data") or {}
    def ttft(part):
        vals = [t.get("time_to_first_token") for t in (lat.get(part) or {}).get("turns", []) if t.get("time_to_first_token")]
        return f"{statistics.median(vals):.0f} ms median" if vals else "n/a"
    tfa = lat.get("time_to_first_audio")
    return {
        "region": lat.get("region") or "n/a",
        "time_to_first_audio": f"{tfa:.2f}" if isinstance(tfa, (int, float)) else "n/a",
        "llm_ttft": ttft("llm"),
        "tts_ttft": ttft("synthesizer"),
    }


COLD_PHRASES = ["so far", "remaining digits", "are you still there", "as i said", "i already", "you must", "invalid", "i cannot help"]


def caller_experience(debug):
    """Hints about how the call felt to the caller. Signals only; a person scores tone."""
    turns = [x for x in (debug.get("progression") or {}).get("transcript") or [] if x.get("kind") == "message"]
    agent = [str(t.get("text") or "").strip() for t in turns if t.get("role") in ("agent", "assistant")]
    hints = []
    stats = ((debug.get("execution") or {}).get("latency_data") or {}).get("interruption_stats") or {}
    if stats.get("agent_interrupted_user_count"):
        hints.append(f"Asha talked over the caller {stats['agent_interrupted_user_count']} time(s)")
    if stats.get("user_interrupted_agent_count"):
        hints.append(f"caller cut Asha off {stats['user_interrupted_agent_count']} time(s) (reply too long or wrong?)")
    if (stats.get("longest_agent_monologue_ms") or 0) > 15000:
        hints.append(f"longest Asha turn {stats['longest_agent_monologue_ms'] / 1000:.0f} s (over 15 s)")
    long_turns = [a for a in agent if len(a.split()) > 35]
    if long_turns:
        hints.append(f"{len(long_turns)} Asha turn(s) over 35 words")
    seen, repeats = set(), set()
    for a in agent:
        key = re.sub(r"[^a-z ]", "", a.lower()).strip()
        if key in seen and len(key.split()) > 2:
            repeats.add(a[:50])
        seen.add(key)
    if repeats:
        hints.append("Asha repeated herself: " + "; ".join(f'"{r}"' for r in repeats))
    cold = sorted({p for p in COLD_PHRASES for a in agent if p in a.lower()})
    if cold:
        hints.append("cold or robotic wording: " + ", ".join(f'"{p}"' for p in cold))
    if agent and not any(re.search(r"\b(please|sorry|thank|thanks)\b", a.lower()) for a in agent):
        hints.append("no please / sorry / thanks in the whole call")
    user_runs = 0
    for prev, cur in zip(turns, turns[1:]):
        if prev.get("role") == "user" and cur.get("role") == "user":
            user_runs += 1
    if user_runs:
        hints.append(f"caller speech split into {user_runs} extra fragment(s) (endpointing?)")
    return hints


def list_calls(execs):
    for e in execs:
        debug = get(f"/executions/{e['id']}/debug")
        tools = names(parse(debug))
        print(f"{e['id'][:8]}  {e.get('created_at', '')[:19]}  {e.get('provider') or '':9}  {e.get('status'):10}  tools: {', '.join(tools) or 'none'}")


def main():
    args = sys.argv[1:]
    execs = executions()
    if not args or args == ["--list"]:
        list_calls(execs)
        return
    write_log = "--log" in args
    rows = []
    for pair in [a for a in args if a != "--log"]:
        if "=" not in pair:
            sys.exit(f"Use CALLID=SCENARIO, for example 6f1963e3=1 (got '{pair}')")
        prefix, sc = pair.split("=", 1)
        scenario = int(sc)
        if scenario not in NAMES:
            sys.exit("Scenario must be 1 to 12")
        exec_id = resolve(prefix, execs)
        meta = next(e for e in execs if e["id"] == exec_id)
        debug = get(f"/executions/{exec_id}/debug")
        calls = parse(debug)
        verdict, why = check(scenario, calls, meta.get("provider")).verdict()
        lat = latency(debug)
        print(f"\n[{exec_id[:8]}] Scenario {scenario}: {NAMES[scenario]}  ({meta.get('provider')}, {meta.get('created_at', '')[:19]})")
        for c in calls:
            print(f"  - {c['name']} {mask(json.dumps(c['params']))} -> HTTP {c['code']}")
        print(f"  Latency: region {lat['region']}, time_to_first_audio {lat['time_to_first_audio']}, LLM {lat['llm_ttft']}, TTS {lat['tts_ttft']}")
        print(f"  {verdict}: {why}")
        cx = caller_experience(debug)
        print("  Caller experience: " + ("; ".join(mask(h) for h in cx) if cx else "no warning signs"))
        print(f"  You still judge: {HUMAN_CHECKS}")
        print("  Then fill the caller scorecard in test-log.md (polite, clear, patient, helpful, 1-5).")
        rows.append(f"| {exec_id[:8]} | {meta.get('created_at', '')[:16]} | {meta.get('provider')} | S{scenario} {NAMES[scenario]} | {verdict} | {mask(why)} | {lat['region']} | {lat['time_to_first_audio']} | {lat['llm_ttft']} | {lat['tts_ttft']} |")
    if write_log:
        log = ROOT / "test-log.md"
        text = log.read_text(encoding="utf-8")
        header = "## Automated checks (check_calls.py)"
        if header not in text:
            text += (f"\n{header}\n\nTool order and parameters from Bolna's debug log. A person still judges clear yes, invented facts and tone.\n\n"
                     "| Call | Time (UTC) | Channel | Scenario | Result | Reason | Region | time_to_first_audio | LLM TTFT | TTS TTFT |\n"
                     "|---|---|---|---|---|---|---|---|---|---|\n")
        log.write_text(text.rstrip("\n") + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
        print(f"\nAdded {len(rows)} row(s) to test-log.md ({datetime.date.today()})")


if __name__ == "__main__":
    main()
