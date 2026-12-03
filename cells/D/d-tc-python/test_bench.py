# SPDX-License-Identifier: Apache-2.0
"""Test project of d-tc-python: one container for each test class, single-statement commits.

When BENCH_PRESET_JSON names a file, the project applies the preset values
(command, environment, tmpfs) with the Testcontainers API.
"""
import json
import os

import psycopg
import pymongo
import pytest
from testcontainers.mongodb import MongoDbContainer
from testcontainers.postgres import PostgresContainer

POSTGRES_IMAGE = os.environ["BENCH_PG_IMAGE"]
MONGO_IMAGE = os.environ["BENCH_MONGO_IMAGE"]
COMMITS = int(os.environ.get("BENCH_TC_COMMITS", "40"))


def apply_preset(container, name):
    path = os.environ.get("BENCH_PRESET_JSON")
    if not path or not os.path.exists(path):
        return container
    with open(path, encoding="utf-8") as handle:
        cfg = json.load(handle).get(name)
    if not cfg:
        return container
    if cfg["command"]:
        container.with_command(cfg["command"])
    for key, value in cfg["env"].items():
        container.with_env(key, value)
    if cfg["tmpfs"]:
        for folder in cfg["tmpfs"]:
            container.tmpfs[folder] = "rw,size=1g"
    container._bench_preset = cfg
    return container


def check_preset(container):
    """Fail when the preset command is not in the started container (docker inspect)."""
    cfg = getattr(container, "_bench_preset", None)
    if cfg and cfg["command"]:
        cmd = container.get_wrapped_container().attrs["Config"]["Cmd"] or []
        assert cfg["command"][0] in cmd, "the preset command is not in the container"


@pytest.fixture(scope="class")
def pg():
    container = apply_preset(PostgresContainer(POSTGRES_IMAGE), "postgres")
    with container:
        check_preset(container)
        yield container


@pytest.fixture(scope="class")
def mongo():
    container = apply_preset(MongoDbContainer(MONGO_IMAGE), "mongodb")
    with container:
        check_preset(container)
        yield container


def make_pg_class(n):
    class TestPg:
        @pytest.mark.parametrize("case", range(5))
        def test_commits(self, pg, case):
            url = pg.get_connection_url().replace("postgresql+psycopg2://", "postgresql://")
            with psycopg.connect(url, autocommit=True) as conn:
                conn.execute("CREATE TABLE IF NOT EXISTS t%d (id serial PRIMARY KEY, v text)" % case)
                for i in range(COMMITS):
                    conn.execute("INSERT INTO t%d (v) VALUES ('r%d')" % (case, i))

    TestPg.__name__ = "TestPg%d" % n
    return TestPg


def make_mongo_class(n):
    class TestMongo:
        @pytest.mark.parametrize("case", range(5))
        def test_inserts(self, mongo, case):
            client = pymongo.MongoClient(mongo.get_connection_url())
            coll = client["bench"].get_collection("c%d" % case, write_concern=pymongo.WriteConcern(w=1, j=True))
            for i in range(COMMITS):
                coll.insert_one({"i": i})
            client.close()

    TestMongo.__name__ = "TestMongo%d" % n
    return TestMongo


for _n in range(4):
    globals()["TestPg%d" % _n] = make_pg_class(_n)
    globals()["TestMongo%d" % _n] = make_mongo_class(_n)
