import argparse
import json
import ssl
import sys
import time
import urllib.request

from .core import Agent, Config


def make_transport(cfg: Config):
    ctx = ssl.create_default_context(cafile=cfg.ca_file or None) if cfg.server_url.startswith("https") else None

    def send(body: dict) -> dict:
        req = urllib.request.Request(cfg.server_url.rstrip("/") + "/agent/sync", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {cfg.token}"})
        with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
            return json.loads(r.read())
    return send


def main() -> int:
    ap = argparse.ArgumentParser(prog="miftah-agent")
    ap.add_argument("command", choices=["run", "once", "baseline", "status"])
    ap.add_argument("-c", "--config", default="/etc/miftah/agent.json")
    a = ap.parse_args()
    cfg = Config.load(a.config)
    agent = Agent(cfg)
    if a.command == "baseline":
        agent.snapshot_baseline()
        print("baseline recorded")
        return 0
    if a.command == "status":
        print(json.dumps({k: {"expires_at": v["payload"]["expires_at"], "user": v["payload"]["user"]}
                          for k, v in agent.state["grants"].items()}, indent=2))
        return 0
    send = make_transport(cfg)
    while True:
        try:
            agent.cycle(send)
        except Exception as e:  # network down etc: local expiry still runs every loop
            agent.log(f"sync failed: {e}")
            agent.enforce_expiry()
        if a.command == "once":
            return 0
        time.sleep(cfg.poll_interval)


if __name__ == "__main__":
    sys.exit(main())
