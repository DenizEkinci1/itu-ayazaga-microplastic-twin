import pytest

from twin import build


@pytest.fixture(scope="session")
def result():
    return build.build_all()


@pytest.fixture(scope="session")
def m1(result):
    return result["tables"]


@pytest.fixture(scope="session")
def tables(result):
    return result["tables"]
