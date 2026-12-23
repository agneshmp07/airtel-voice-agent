"""Create or update the Bolna agent from agent/ and tools/.

Usage: python deploy.py
Reads BOLNA_API_KEY, MESA_API_KEY and TRANSFER_NUMBER from .env and fills every ${NAME}.
First run creates the agent and saves its ID in agent/agent_id.txt; later runs update it.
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


def build_body(env):
    config = json.loads(fill((ROOT / "agent" / "config.json").read_text(encoding="utf-8"), env))
    tools, params = [], {}
    for f in sorted((ROOT / "tools").glob("*.json")):
        t = json.loads(fill(f.read_text(encoding="utf-8"), env))
        # Bolna stores pre_call_message in both places; fill both so the filler line plays.
        params[t["name"]] = {**t.pop("value"), "pre_call_message": t.get("pre_call_message")}
        tools.append(t)
    config["tasks"][0]["tools_config"]["api_tools"] = {"tools": tools, "tools_params": params}
    prompt = (ROOT / "agent" / "prompt.md").read_text(encoding="utf-8")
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


def main():
    env = load_env()
    body = build_body(env)
    secrets = [env["BOLNA_API_KEY"], env["MESA_API_KEY"], env["TRANSFER_NUMBER"]]
    agent_id = ID_FILE.read_text().strip() if ID_FILE.exists() else ""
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
        ID_FILE.write_text(agent_id + "\n")
    print(f"{action} agent {agent_id} (HTTP {status})")
    print(f"Find it at https://platform.bolna.ai under the name: {body['agent_config']['agent_name']}")


if __name__ == "__main__":
    main()
