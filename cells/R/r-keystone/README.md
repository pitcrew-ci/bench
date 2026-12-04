# r-keystone

Upstream: keystonejs/keystone at `805ac0892b4547d5221b0ecfd6137744c79ff1de` (MIT).

The cell runs the first of four shards of the API tests on PostgreSQL, as the upstream CI does. The job needs Node 26 (the workflow sets it).

State: not tested locally. The qualification gate (workflow `qualify.yml`) tests it on a runner. No upstream file is in this repository; `prepare.sh` fetches the project at its pin.
