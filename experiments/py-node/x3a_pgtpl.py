# pytest plugin for x-pytest-xdist-pgtpl: each pytest-django process uses a clone that
# "pit garage pg-template clone --count N" made, and does not make a test database.
# Load it with -p x3a_pgtpl. It reads X_TPL (the template name).
import os

import pytest


@pytest.fixture(scope="session")
def django_db_setup(django_db_blocker):
    from django.conf import settings
    from django.db import connections

    worker = os.environ.get("PYTEST_XDIST_WORKER", "gw0")
    name = f"{os.environ['X_TPL']}_{int(worker[2:]) + 1}"
    with django_db_blocker.unblock():
        for conn in connections.all():
            conn.close()
        settings.DATABASES["default"]["NAME"] = name
        connections["default"].settings_dict["NAME"] = name
    yield
