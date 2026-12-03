# SPDX-License-Identifier: Apache-2.0
"""Check the records of `pit export --format json`.

Usage: records.py FILE CHECK...
  action=result[:reason text]  one record has this action and result (and the text in its reason)
  absent:action                no record has this action
  profile:NAME                 every record with a profile has this profile
Exit code 0 means that all checks hold. Else the exit code is 1 and the reason is on stderr.
"""
import json
import sys


def main(argv):
    with open(argv[1], encoding="utf-8") as handle:
        logs = json.load(handle).get("logs", [])
    rows = [entry["attributes"] for entry in logs]
    bad = []
    for check in argv[2:]:
        if check.startswith("absent:"):
            name = check[len("absent:"):]
            if any(r.get("pitcrew.undercut.action") == name for r in rows):
                bad.append("record present: " + name)
        elif check.startswith("profile:"):
            want = check[len("profile:"):]
            profiles = {r["pitcrew.undercut.profile"] for r in rows if "pitcrew.undercut.profile" in r}
            if profiles != {want}:
                bad.append("profiles %s, expected %s" % (sorted(profiles), want))
        else:
            head, _, text = check.partition(":")
            action, _, result = head.partition("=")
            hit = [
                r for r in rows
                if r.get("pitcrew.undercut.action") == action
                and r.get("pitcrew.undercut.result") == result
                and text in r.get("pitcrew.undercut.reason", "")
            ]
            if not hit:
                bad.append("no record " + check)
    for line in bad:
        print("records: " + line, file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
