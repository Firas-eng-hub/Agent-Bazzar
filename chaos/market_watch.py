"""Evidence for kill-market-during-firm-offer.sh. Standard library only.

watch MARKET SESSION     runs inside the surviving pod: asks the StrategicMarket actor itself (not
                         the read model) for this session's firm offer, again and again
report LOG KILLED_AT     compares the offer before and after the kill; exit 1 if it changed
"""

import json
import os
import sys
import time
import urllib.request


def watch(market: str, session: str) -> None:
    port = os.environ.get("DAPR_HTTP_PORT", "3500")
    url = f"http://127.0.0.1:{port}/v1.0/actors/StrategicMarket/{market}/method/look"
    body = json.dumps({"sessionId": session}).encode()
    end = time.time() + 240
    while time.time() < end:
        row = {"asked": time.time()}
        try:
            req = urllib.request.Request(url, data=body, method="PUT")
            with urllib.request.urlopen(req, timeout=5) as resp:
                board = json.load(resp)
            row |= {"status": board["status"], "mine": board["mine"]}
        except Exception as e:  # the actor is moving: record it and ask again
            row["error"] = type(e).__name__
        row["answered"] = time.time()
        print(json.dumps(row), flush=True)
        if row.get("status", "OPEN") != "OPEN":
            return
        time.sleep(0.3)


def clock(t: float) -> str:
    return time.strftime("%H:%M:%S", time.localtime(t)) + f".{int(t % 1 * 10)}"


def describe(o: dict) -> str:
    return f"{o['price']} TND  round {o['round']}  valid until {clock(o['expiresAt'])}"


def report(path: str, killed: float) -> int:
    with open(path) as f:
        rows = [json.loads(line) for line in f if line.startswith("{")]
    before = [r for r in rows if r["answered"] <= killed and r.get("mine")]
    after = [r for r in rows if r["asked"] > killed and "error" not in r]
    if not before or not after:
        print("INCONCLUSIVE: no answer before or after the kill")
        return 1
    old, new = before[-1]["mine"], after[0]["mine"]
    errors = sum("error" in r for r in rows if r["asked"] > killed)
    delay = after[0]["answered"] - killed
    print(f"before the kill  {describe(old)}")
    print(f"first answer     {delay:.1f} s after the kill ({errors} failed calls)")
    caught = [r["answered"] - r["asked"] for r in rows if r["asked"] <= killed <= r["answered"]]
    if caught:
        print(f"interrupted call answered after {caught[0]:.2f} s")
    if new is None:
        gone = after[0]["answered"] >= old["expiresAt"] or after[0]["status"] != "OPEN"
        print("after the kill   no offer:", "expired or market closed" if gone else "LOST")
        return 1
    print(f"after the kill   {describe(new)}")
    if new["round"] != old["round"]:
        print("INCONCLUSIVE: the shop had already made a newer offer; run it again")
        return 1
    same = (new["price"], new["expiresAt"]) == (old["price"], old["expiresAt"])
    print("SAME price and SAME deadline" if same else "FAILED: the offer changed")
    return 0 if same else 1


if __name__ == "__main__":
    if sys.argv[1] == "watch":
        watch(sys.argv[2], sys.argv[3])
    else:
        sys.exit(report(sys.argv[2], float(sys.argv[3])))
