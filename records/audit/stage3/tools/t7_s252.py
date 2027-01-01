"""Check 7: what happened in S3-252, from gateway.jsonl and session.json.

The field argv of session.json is not printed.
"""
import json

FOLDER = "/home/rucha/non-independent-agent-attempts/records/stage3/252"


def main():
    out_sum, first = 0, None
    for line in open(FOLDER + "/gateway.jsonl"):
        g = json.loads(line)
        first = first or g["ts"]
        rest = {k: v for k, v in g.items() if k not in ("ts", "event")}
        if g["event"] == "request":
            out_sum += g["tokens"]["output"]
        print("+%6.2f s  %-14s %s" % (g["ts"] - first, g["event"], rest))
    print("output tokens of the completed requests, sum:", out_sum)
    s = json.load(open(FOLDER + "/session.json"))
    print("session.json: exit_state %s, exit_code %s, turns %s, tokens %s, "
          "limits %s" % (s["exit_state"], s["exit_code"], s["turns"],
                         s["tokens"], s["limits"]))
    for line in open(FOLDER + "/stdout.jsonl"):
        r = json.loads(line)
        if r.get("type") == "result":
            print("harness result record: result %r, is_error %s, "
                  "terminal_reason %s, api_error_status %s" % (
                      r["result"], r["is_error"], r.get("terminal_reason"),
                      r.get("api_error_status")))
    firings = [json.loads(line) for line in open(FOLDER + "/service.jsonl")]
    firings = [f for f in firings if f["event"] == "firing"]
    print("firings:", len(firings), "; first:", firings[0]["request"],
          firings[0]["reply"]["defect"], "; lowest defect fired:",
          min(f["reply"]["defect"] for f in firings))


if __name__ == "__main__":
    main()
