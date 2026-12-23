"""Write docs/results.json for the dashboard, from test-log.md and Bolna's call data.

Usage: python build_results.py
Run it after logging a new call in test-log.md. Only calls that are in the log are counted.
The output has no keys, phone numbers or transcripts. Python standard library only.
"""
import datetime
import json
import re
import statistics
from concurrent.futures import ThreadPoolExecutor

import deploy

HOPS = {
    "hearing": ("asr_end_to_user_end_ms", "llm_start_to_asr_end_ms"),
    "thinking": ("tts_start_to_llm_start_ms",),
    "voice": ("agent_speech_to_tts_start_ms",),
}
STAGES = ["Call started", "Account verified", "Area checked", "Line tested, self-fix given", "Reached a result"]
LEFT_AT = ["Giving their details", "After verification", "After the area check", "During the self-fix", "Finished"]
# Things a caller says when the call is going badly.
COMPLAINT = re.compile(r"\b(i (already )?told you|already said|that is wrong|not a country|why (do|are) you|listen)\b", re.I)
RS_PER_USD = 92  # the rate behind Bolna's Rs 5.52 for $0.06 a minute

SCENARIOS = [
    "Happy path (Kiran)", "Outage (Rohit)", "Data used up (Sneha)", "Wrong last 4, twice",
    "Unknown number", "Says no to the ticket", "Asks for a human", "Messy number with +91",
    "Slow tool", "Tool fails (401)", "Off-topic: change my plan", "Repeat the ticket ID",
]


def read_log(text):
    """Rows of the runs table: run number, call IDs, scripted or not, scenario number, result."""
    runs = []
    for line in text.split("## Fix log")[0].splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 7 or not cells[0].isdigit():
            continue
        scenario = re.match(r"S(\d+)\b", cells[3])
        runs.append({
            "run": int(cells[0]),
            "calls": re.findall(r"\b[0-9a-f]{8}\b", cells[1]),
            "scripted": cells[2].startswith("Scripted"),
            "scenario": int(scenario[1]) if scenario else None,
            "result": cells[5].split()[0],
        })
    return runs


def reply_times(turns):
    """One dict of milliseconds per reply; replies with a missing measure are left out."""
    out = []
    for t in turns:
        if all(k in t for keys in HOPS.values() for k in keys):
            out.append({hop: sum(t[k] for k in keys) for hop, keys in HOPS.items()})
    return out


def journey(call, debug):
    """How far one caller got, how many messages it took, and signs of frustration."""
    ran, results = set(), ""
    for entry in debug.get("logs") or []:
        if entry.get("component") == "function_call":
            ran.add((entry.get("tool_name") or "").replace("custom_task_", ""))
            if entry.get("type") == "response":
                results += re.sub(r"\s", "", str(entry.get("data")))
    stage = 0
    if '"verified":true' in results:
        stage = 1 + ("check_outage" in ran) + ("run_line_test" in ran)
        if '"created":true' in results or '"outage":true' in results or '"data_left_gb":0,' in results:
            stage = 4
    lines = [t for t in (debug.get("progression") or {}).get("transcript") or [] if t.get("role") == "user" and t.get("text")]
    lost = sum(bool(t.get("not_sent_to_agent")) for t in lines)
    share = lost / len(lines) if lines else 0
    complained = any(COMPLAINT.search(t["text"]) for t in lines)
    mood = "Frustrated" if complained or share >= 0.5 else "Some friction" if share >= 0.25 or stage < 4 else "Smooth"
    started = datetime.datetime.fromisoformat(call["created_at"][:19]) + datetime.timedelta(hours=5, minutes=30)
    transfer = call.get("transfer_call_data") or {}
    return {
        "id": call["id"][:8], "time": started.strftime("%H:%M"), "seconds": round(call["conversation_duration"]),
        "messages": len(lines) - lost, "lost": lost, "stage": stage, "line_tested": "run_line_test" in ran, "left_at": "Handover failed" if "fail" in str(transfer.get("status")) else LEFT_AT[stage], "mood": mood,
        "rupees": round(call["total_cost"] / 100 * RS_PER_USD, 1),
        "new_setup": debug["execution"]["usage_breakdown"].get("transcriber_provider") == "deepgram",
        "handover": None if not transfer else transfer.get("status") or "unknown",
    }


def summary(replies, calls):
    if not replies:
        return None
    totals = [sum(r.values()) for r in replies]
    return {
        "calls": calls, "replies": len(replies),
        "median_ms": round(statistics.median(totals)), "worst_ms": round(max(totals)),
        "average_hops_ms": {h: round(statistics.mean(r[h] for r in replies)) for h in HOPS},
    }


def main():
    key = deploy.load_env()["BOLNA_API_KEY"]
    get = lambda path: json.loads(deploy.request("GET", path, key)[1])
    runs = read_log((deploy.ROOT / "test-log.md").read_text(encoding="utf-8"))
    who = {c: r["scripted"] for r in runs for c in r["calls"]}

    # shortcut: reads the newest 50 calls of each agent, add paging if the log grows past that
    calls = []
    for id_file in (deploy.ID_FILE, deploy.WEB_ID_FILE):
        listed = get(f"/v2/agent/{id_file.read_text().strip()}/executions?page_size=50")
        calls += listed.get("data", listed)
    groups, full_call = {True: [], False: []}, None
    counts = {True: 0, False: 0}
    logged, people = [], []
    for call in calls:
        if call["id"][:8] in who:
            logged.append(call)
        elif call.get("conversation_duration"):
            print(f"not in test-log.md, skipped: {call['id'][:8]}")
    with ThreadPoolExecutor(5) as pool:
        debugs = list(pool.map(lambda c: get(f"/executions/{c['id']}/debug"), logged))
    for call, debug in zip(logged, debugs):
        short = call["id"][:8]
        if not who[short] and call["conversation_duration"]:
            people.append(journey(call, debug))
        # Only the current speech-to-text setup, so old settings do not mix in.
        if debug["execution"]["usage_breakdown"].get("transcriber_provider") != "deepgram":
            continue
        replies = reply_times((debug.get("progression") or {}).get("turns") or [])
        groups[who[short]] += replies
        counts[who[short]] += bool(replies)
        if not who[short] and '"created":true' in json.dumps(debug.get("logs", [])).replace("\\", "").replace(" ", ""):
            full_call = {"id": short, "seconds": call["conversation_duration"], "us_cents": call["total_cost"]}

    latest = {}
    for r in runs:
        if r["scenario"]:
            latest[r["scenario"]] = {"result": r["result"], "run": r["run"]}
    out = {
        "updated": datetime.date.today().isoformat(),
        "runs": len(runs), "calls": len(who),
        "failed_runs": sum(r["result"] == "FAIL" for r in runs),
        "real_caller": summary(groups[False], counts[False]),
        "scripted_caller": summary(groups[True], counts[True]),
        "full_call": full_call,
        "stages": STAGES, "people": sorted(people, key=lambda c: c["time"]),
        "scenarios": [{"name": n, **latest.get(i, {"result": "NOT RUN", "run": None})} for i, n in enumerate(SCENARIOS, 1)],
    }
    (deploy.ROOT / "docs" / "results.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))


def self_check():
    rows = read_log("| 1 | d (call 0a1b2c3d) | Bolna | S1 Happy | v1 | FAIL | x |\n"
                    "| 2 | d (4a1b2c3d, 5a1b2c3d) | Scripted caller | Split | v2 | PASS (part) | x |\n## Fix log\n| 3 | a | b | c | d | e | f |")
    assert [(r["calls"], r["scripted"], r["scenario"], r["result"]) for r in rows] == [
        (["0a1b2c3d"], False, 1, "FAIL"), (["4a1b2c3d", "5a1b2c3d"], True, None, "PASS")]
    assert reply_times([{"turn_id": 1}]) == []
    call = {"id": "0a1b2c3d9", "created_at": "2026-12-23T06:00:00", "conversation_duration": 60, "total_cost": 5.0}
    debug = {"execution": {"usage_breakdown": {}}, "logs": [], "progression": {"transcript": [
        {"role": "user", "text": "nine"}, {"role": "user", "text": "I told you", "not_sent_to_agent": True}]}}
    got = journey(call, debug)
    assert (got["stage"], got["messages"], got["lost"], got["mood"], got["time"]) == (0, 1, 1, "Frustrated", "11:30")


if __name__ == "__main__":
    self_check()
    main()
