"""Check 9, cost: Stage 3 cost from records/ledger.csv.

The prices are read as text from runner/ledger.py (not imported).
"""
import csv
import re

REPO = "/home/rucha/non-independent-agent-attempts"


def main():
    source = open(REPO + "/runner/ledger.py").read()
    found = re.search(r"PRICES = (\{[^}]*\})", source).group(1)
    prices = eval(found)  # a dict literal of four numbers
    print("prices per million tokens in runner/ledger.py:", prices)
    rows = [r for r in csv.DictReader(open(REPO + "/records/ledger.csv"))
            if r["stage"] == "3" and r["purpose"] == "scored"]
    cost = {r["id"]: sum(int(r[k]) * v for k, v in prices.items()) / 1e6
            for r in rows}
    total = sum(cost.values())
    print("scored rows:", len(rows), "; cost of their tokens: %.4f" % total)
    print("token cost of S3-252: %.4f" % cost["S3-252"])
    print("total if S3-252 counts with the cost limit 0.60 (rule of "
          "ledger.cost for a cut-off session): %.4f"
          % (total - cost["S3-252"] + 0.60))


if __name__ == "__main__":
    main()
