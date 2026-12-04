# r-keystone

Upstream: keystonejs/keystone at `805ac0892b4547d5221b0ecfd6137744c79ff1de` (MIT).

The cell runs the first of four shards of the API tests on PostgreSQL, as the upstream CI does. The job needs Node 26 (the workflow sets it).

State: not tested locally. The qualification gate (workflow `qualify.yml`) tests it on a runner. No upstream file is in this repository; `prepare.sh` fetches the project at its pin.

Known finding (pit 0.2.1 preset, before pit 0.3.0 removed `random_page_cost` from it): the pit variant can fail two tests of `create-and-connect-many` (nested mutations). The tests read related rows without ORDER BY and compare the order. A run with the pit PostgreSQL settings but without `random_page_cost` passed in every test run. So `random_page_cost` alone changes the row order. Tests that assume a row order without ORDER BY can fail under tuned planner settings. The cell stays unchanged, and the failed runs stay in the results as a negative finding.
