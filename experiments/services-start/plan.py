#!/usr/bin/env python3
"""Make the job matrix of X8 (database start: services entry or step start).

One matrix entry is one job and one measurement. A services entry starts before the
first step, so a job can hold one variant only. The entries come in rounds. In round r
the variant order is rotated left by r - 1 places, so no variant always starts first.

The service image of a services variant is the pinned image of images.lock.json
(image@digest). The step variants have an empty service image: the runner then starts
no service, and the job starts the database itself.

Usage: plan.py LABELS_JSON DBS_JSON VARIANTS_JSON ROUNDS [published|current]
The last argument selects the images: "published" (PostgreSQL 17, MySQL 8.4, the record
of run 47446446819) or "current" (the main keys of images.lock.json).
Prints the JSON list for strategy.matrix.include.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VARIANTS = ["svc-default", "svc-tuned", "svc-garage", "step-garage", "step-seccomp", "bg-garage", "bg-pit"]

# The fixed workload of each database: the number of test cases of the suite S driver.
CASES = {"postgres": 1000, "mysql": 300}

# GitHub documentation example values: health check each 10 s, 5 retries.
DEFAULT_HEALTH = {
    "postgres": '--health-cmd pg_isready --health-interval 10s --health-timeout 5s --health-retries 5',
    "mysql": '--health-cmd "mysqladmin ping" --health-interval 10s --health-timeout 5s --health-retries 5',
}
# The health options of pit garage preset NAME --format services (pit 0.4.1), with the
# start period and the start interval (the docs recipe health-start-interval).
TUNED_HEALTH = {
    "postgres": '--health-cmd "pg_isready -U postgres -h 127.0.0.1" --health-interval 2s --health-timeout 5s'
                ' --health-retries 30 --health-start-period 60s --health-start-interval 200ms',
    "mysql": '--health-cmd "mysqladmin ping -h 127.0.0.1 --silent" --health-interval 2s --health-timeout 5s'
             ' --health-retries 30 --health-start-period 120s --health-start-interval 500ms',
}
# The server flags and the data tmpfs of the garage preset (pit 0.4.1, services format).
GARAGE_COMMAND = {
    "postgres": "-c fsync=off -c synchronous_commit=off -c full_page_writes=off -c wal_level=minimal"
                " -c max_wal_senders=0 -c max_wal_size=512MB -c checkpoint_timeout=30min",
    "mysql": "--skip-log-bin --innodb-flush-log-at-trx-commit=0 --innodb-doublewrite=0 --performance-schema=OFF",
}
GARAGE_TMPFS = {"postgres": "--tmpfs /var/lib/postgresql/data:rw,size=1g", "mysql": "--tmpfs /var/lib/mysql:rw,size=1g"}
# The default command of each image: the same server as with no command key.
PLAIN_COMMAND = {"postgres": "postgres", "mysql": "mysqld"}
PORT = {"postgres": 5432, "mysql": 3306}
# PostgreSQL 18 and later keep the data in a folder below /var/lib/postgresql.
PG18_TMPFS = "--tmpfs /var/lib/postgresql:rw,size=1g"


# The finished experiment keeps the images of its published record. The main keys of
# images.lock.json moved to newer majors, so the plan reads the old keys.
LOCK_KEY = {"postgres": "postgres17", "mysql": "mysql84"}


def pinned(db, images="published"):
    with open(os.path.join(ROOT, "images.lock.json"), encoding="utf-8") as fh:
        e = json.load(fh)[LOCK_KEY.get(db, db) if images == "published" else db]
    return e["image"] + "@" + e["digest"], e["image"], e["tag"]


def tmpfs(db, tag):
    if db == "postgres" and int(tag.split(".")[0]) >= 18:
        return PG18_TMPFS
    return GARAGE_TMPFS[db]


def entry(label, db, variant, rnd, images="published"):
    ref, name, tag = pinned(db, images)
    e = {"label": label, "db": db, "variant": variant, "round": rnd, "port": PORT[db],
         "cases": CASES[db], "ref": ref, "tag": tag, "image": "", "command": PLAIN_COMMAND[db],
         "options": "", "initdb": ""}
    if variant == "bg-pit" and db != "postgres":
        raise SystemExit("bg-pit supports postgres only")
    if variant == "svc-default":
        e.update(image=ref, options=DEFAULT_HEALTH[db])
    elif variant == "svc-tuned":
        e.update(image=ref, options=TUNED_HEALTH[db])
    elif variant == "svc-garage":
        e.update(image=ref, command=GARAGE_COMMAND[db],
                 options=tmpfs(db, tag) + " " + TUNED_HEALTH[db] + " --label pit.garage=" + db,
                 initdb="--no-sync" if db == "postgres" else "")
    elif variant not in ("step-garage", "step-seccomp", "bg-garage", "bg-pit"):
        raise SystemExit("unknown variant %s" % variant)
    return e


def plan(labels, dbs, variants, rounds, images="published"):
    out = []
    for r in range(1, rounds + 1):
        k = (r - 1) % len(variants)
        for v in variants[k:] + variants[:k]:
            for db in dbs:
                for label in labels:
                    out.append(entry(label, db, v, r, images))
    return out


def main(argv):
    labels, dbs, variants = (json.loads(a) for a in argv[1:4])
    rounds = int(argv[4])
    images = argv[5] if len(argv) > 5 else "published"
    if images not in ("published", "current"):
        raise SystemExit("unknown images %s" % images)
    out = plan(labels, dbs, variants, rounds, images)
    if len(out) > 256:
        raise SystemExit("%d jobs: a matrix holds at most 256" % len(out))
    print(json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    main(sys.argv)
