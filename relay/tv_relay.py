#!/usr/bin/env python3
"""Home-server relay: collect TV messages from housetools and show them on the TV.

The TV is only reachable inside the house and housetools runs on Appliku, so
this box polls outbound - no port opened, no tailnet rule changed. It uses the
forced-command key ~/.ssh/tv_message, which can do nothing on the TV except
show a toast or an alert (tech/runbooks/lg-tv-messages.md).

Run from cron every minute; each run polls for ~55 s and a lock stops two runs
overlapping:

    * * * * * /usr/bin/python3 $HOME/tv-relay/tv_relay.py >> $HOME/tv-relay/relay.log 2>&1

Stdlib only: the system python here is PEP-668 managed and sudo needs a password.
Token: ~/.config/tv-relay/token (mode 600), the same value as TV_RELAY_TOKEN on Appliku.
"""
import fcntl
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

BASE = os.environ.get("HOUSETOOLS_URL", "https://housetools.applikuapp.com")
TV = "root@192.168.4.47"
KEY = Path.home() / ".ssh" / "tv_message"
TOKEN_FILE = Path.home() / ".config" / "tv-relay" / "token"
LOCK = Path.home() / ".config" / "tv-relay" / "lock"
RUN_FOR = 55
EVERY = 5


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def post(path, token, data=None):
    req = urllib.request.Request(
        BASE + path, data=urllib.parse.urlencode(data or {}).encode(),
        headers={"Authorization": f"Bearer {token}"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def show(mode, text):
    """Returns a short result string for housetools."""
    try:
        p = subprocess.run(
            ["ssh", "-i", str(KEY), "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
             "-o", "IdentitiesOnly=yes", TV, mode],
            input=text.encode(), capture_output=True, timeout=20)
    except subprocess.TimeoutExpired:
        return "failed: TV did not answer"
    if p.returncode == 0:
        return "shown"
    err = (p.stderr.decode(errors="replace").strip().splitlines() or ["?"])[-1]
    if "timed out" in err or "No route" in err or "refused" in err:
        return "failed: TV off or in standby"
    return f"failed: {err[:80]}"


def main():
    token = TOKEN_FILE.read_text().strip()
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        end = time.monotonic() + RUN_FOR
        while time.monotonic() < end:
            try:
                msg = post("/tv/next/", token).get("message")
                if msg and msg.get("mode") in ("toast", "alert", "pause"):
                    command = msg["mode"] + (" chime" if msg.get("chime") else "")
                    result = show(command, msg["text"])
                    log(msg["id"], msg["mode"], result)
                    post("/tv/result/", token, {"id": msg["id"], "result": result})
                    continue  # drain the queue before sleeping
            except Exception as e:  # network blips: log and keep polling
                log("error:", type(e).__name__, str(e)[:120])
            time.sleep(EVERY)
    return 0


if __name__ == "__main__":
    sys.exit(main())
