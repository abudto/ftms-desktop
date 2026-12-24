import pytest

from ftms.ui.context import AppContext


@pytest.fixture
def context(programs, requirements, overview, fte):
    context = AppContext(programs, requirements, overview)
    context.set_actor(fte)
    return context
