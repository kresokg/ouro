import pytest

from ouro.brain import Brain
from ouro.config import Settings


@pytest.fixture
def settings(tmp_path):
    return Settings(home=tmp_path / "brain")


@pytest.fixture
def brain(settings):
    return Brain(settings.home).ensure()


@pytest.fixture
def workdir(tmp_path):
    d = tmp_path / "work"
    d.mkdir()
    return d
