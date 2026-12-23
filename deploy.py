"""Create or update the two Bolna agents from agent/ and tools/: phone, and web (no transfer).

Usage: python deploy.py
Reads BOLNA_API_KEY, MESA_API_KEY and TRANSFER_NUMBER from .env and fills every ${NAME}.
First run creates the agents and saves their IDs in agent/agent_id.txt and agent/web_agent_id.txt; later runs update them.
Python standard library only. Never prints secret values.
"""
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).parent
API = "https://api.bolna.ai"
ID_FILE = ROOT / "agent" / "agent_id.txt"
WEB_ID_FILE = ROOT / "agent" / "web_agent_id.txt"

# Bolna cannot transfer web calls, and a failed transfer leaves the caller in silence.
# So the web agent has no transfer tool, and these lines of prompt.md change to match.
WEB_LINES = {
    "I couldn't verify your account. I can connect you to a person who can help. Shall I?": "I couldn't verify your account. Please call us from your phone to reach a person.",
    "Offer a human for a recharge.": "Say a recharge will get them back online.",
    "I can't check that right now. I can connect you to a person who can help. Shall I?": "I can't check that right now. Please call us from your phone to reach a person.",
    "Offer a billing ticket or a human.": "Offer a billing ticket.",
}
WEB_HUMAN = """HUMAN
- This is a web call, so you cannot connect the caller to anyone. Never say you will.
- If they ask for a human, a technician or an engineer, say: "Sorry, I can't connect you to a person on a web call. I can raise a ticket for our team instead. Shall I?" Then follow the ticket rules.
- If they are not verified, say: "Sorry, I can't connect you to a person on a web call. Please call us from your phone."
"""


def load_env():
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    missing = [k for k in ("BOLNA_API_KEY", "MESA_API_KEY", "TRANSFER_NUMBER") if not env.get(k)]
    if missing:
        sys.exit(f"Fill these in .env first: {', '.join(missing)}")
    num = re.sub(r"[\s-]", "", env["TRANSFER_NUMBER"])
    # Bolna wants international format; a bare 10-digit number is taken as Indian.
    if re.fullmatch(r"\d{10}", num):
        num = "+91" + num
    if not re.fullmatch(r"\+\d{8,15}", num):
        sys.exit("TRANSFER_NUMBER must look like +919876543210")
    env["TRANSFER_NUMBER"] = num
    return env


def fill(text, env):
    def sub(m):
        if m.group(1) not in env:
            sys.exit(f"No value in .env for ${{{m.group(1)}}}")
        return env[m.group(1)]
    return re.sub(r"\$\{([A-Z_]+)\}", sub, text)


def web_prompt(text):
    for old, new in WEB_LINES.items():
        if text.count(old) != 1:
            sys.exit(f"prompt.md changed, so update WEB_LINES in deploy.py: {old[:50]!r}")
        text = text.replace(old, new)
    return re.sub(r"HUMAN\n(- .*\n)+", lambda _: WEB_HUMAN, text, count=1)


def build_body(env, web=False):
    config = json.loads(fill((ROOT / "agent" / "config.json").read_text(encoding="utf-8"), env))
    tools, params = [], {}
    for f in sorted((ROOT / "tools").glob("*.json")):
        t = json.loads(fill(f.read_text(encoding="utf-8"), env))
        if web and t["name"] == "transfer_call":
            continue
        # Bolna stores pre_call_message in both places; fill both so the filler line plays.
        params[t["name"]] = {**t.pop("value"), "pre_call_message": t.get("pre_call_message")}
        tools.append(t)
    config["tasks"][0]["tools_config"]["api_tools"] = {"tools": tools, "tools_params": params}
    prompt = (ROOT / "agent" / "prompt.md").read_text(encoding="utf-8")
    if web:
        prompt = web_prompt(prompt)
        config["agent_name"] += " (web)"
    return {"agent_config": config, "agent_prompts": {"task_1": {"system_prompt": prompt}}}


def request(method, path, key, body=None, secrets=()):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        text = e.read().decode()
        for s in secrets:
            text = text.replace(s, "***")
        return e.code, text


def deploy(env, id_file, web):
    body = build_body(env, web)
    secrets = [env["BOLNA_API_KEY"], env["MESA_API_KEY"], env["TRANSFER_NUMBER"]]
    agent_id = id_file.read_text().strip() if id_file.exists() else ""
    if agent_id:
        status, text = request("PUT", f"/v2/agent/{agent_id}", env["BOLNA_API_KEY"], body, secrets)
        action = "Updated"
    else:
        status, text = request("POST", "/v2/agent", env["BOLNA_API_KEY"], body, secrets)
        action = "Created"
    if status >= 300:
        sys.exit(f"Bolna said HTTP {status}: {text[:800]}")
    if not agent_id:
        agent_id = json.loads(text)["agent_id"]
        id_file.write_text(agent_id + "\n")
    print(f"{action} agent {agent_id} (HTTP {status})")
    print(f"Find it at https://platform.bolna.ai under the name: {body['agent_config']['agent_name']}")


def main():
    env = load_env()
    deploy(env, ID_FILE, web=False)
    deploy(env, WEB_ID_FILE, web=True)


if __name__ == "__main__":
    main()
