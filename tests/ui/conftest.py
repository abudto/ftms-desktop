import pytest

from ftms.ui.context import AppContext


@pytest.fixture
def context(services, fte):
    context = AppContext(services)
    context.set_actor(fte)
    return context
