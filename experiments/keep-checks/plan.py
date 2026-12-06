#!/usr/bin/env python3
"""Make the job matrices of experiments-keep-checks.yml.

Usage: plan.py <checks: JSON list or "all"> <jobs: JSON list> <reps for k7> <reps for k2real>
Prints GitHub output lines: main, k2real, k7_off and k7_preinit (matrices), checks.
Checks: k1 k2 k2real k5 k8 k7.
"""
import json
import os
import sys

ALL = ["k1", "k2", "k2real", "k5", "k8", "k7"]
X64, ARM = "ubuntu-24.04", "ubuntu-24.04-arm"
# The official mysql and mariadb images: the same digests as images.lock.json.
DBS = {
    "mysql": {"health": "mysqladmin ping -h 127.0.0.1 --silent", "period": "120s", "interval": "500ms"},
    "mariadb": {"health": "healthcheck.sh --connect --innodb_initialized", "period": "120s", "interval": "500ms"},
}


# The finished experiment keeps the images of its published record. The main keys of
# images.lock.json moved to newer majors, so the plan reads the old keys.
OLD_KEY = {"mysql": "mysql84", "mariadb": "mariadb11"}


def lock_image(name):
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "..", "..", "images.lock.json"), encoding="utf-8") as fh:
        e = json.load(fh)[OLD_KEY.get(name, name)]
    return f'{e["image"]}:{e["tag"]}@{e["digest"]}'


def main(want, jobs, reps7, reps2):
    checks = ALL if want.strip() == "all" else [c for c in json.loads(want) if c in ALL]
    jobs = [int(j) for j in json.loads(jobs)]
    main_inc = []
    for j in jobs:
        for c in checks:
            if c == "k1":
                main_inc.append({"id": "k1", "job": str(j), "runner": X64, "arg": "cli gotify"})
            elif c == "k2":
                main_inc.append({"id": "k2", "job": str(j), "runner": X64, "arg": ""})
            elif c == "k5":
                main_inc.append({"id": "k5", "job": str(j), "runner": X64, "arg": ""})
            elif c == "k8":
                for stack in ("pg-redis", "mysql-es"):
                    main_inc.append({"id": "k8", "job": str(j), "runner": X64, "arg": stack})
    if "k2" in checks:
        main_inc.append({"id": "k2", "job": "arm", "runner": ARM, "arg": ""})
    k2real = []
    if "k2real" in checks:
        for r in range(1, int(reps2) + 1):
            for v in ("off", "install"):
                k2real.append({"variant": v, "rep": str(r), "runner": X64})
        for v in ("off", "install"):
            k2real.append({"variant": v, "rep": "arm", "runner": ARM})
    k7 = []
    if "k7" in checks:
        for r in range(1, int(reps7) + 1):
            for db in DBS:
                for v in ("off", "preinit"):
                    if v == "off":
                        image, user = lock_image(db), ""
                    else:
                        run = os.environ.get("GITHUB_RUN_ID", "0") + "-" + os.environ.get("GITHUB_RUN_ATTEMPT", "1")
                        image, user = f"ghcr.io/pitcrew-ci/bench-cache:x4-k7-{db}-{run}", "pit-bench"
                    k7.append({"db": db, "variant": v, "rep": str(r), "image": image, "user": user,
                               "health": DBS[db]["health"],
                               "period": DBS[db]["period"], "interval": DBS[db]["interval"]})
    k7_off = [e for e in k7 if e["variant"] == "off"]
    k7_pre = [e for e in k7 if e["variant"] == "preinit"]
    out = {
        "checks": json.dumps(checks),
        "main": json.dumps({"include": main_inc}, separators=(",", ":")),
        "k2real": json.dumps({"include": k2real}, separators=(",", ":")),
        "k7_off": json.dumps({"include": k7_off}, separators=(",", ":")),
        "k7_preinit": json.dumps({"include": k7_pre}, separators=(",", ":")),
        "has_main": str(bool(main_inc)).lower(),
        "has_k2real": str(bool(k2real)).lower(),
        "has_k7": str(bool(k7)).lower(),
    }
    for k, v in out.items():
        print(f"{k}={v}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
