from types import SimpleNamespace
import pytest

pytestmark = pytest.mark.smoke
from PySap2000.design.concrete import get_concrete_design_group, set_concrete_design_group


@pytest.mark.parametrize("function,args", [(get_concrete_design_group, ()), (set_concrete_design_group, ("G",))])
def test_unavailable_concrete_group_api_is_explicit(function, args):
    with pytest.raises(NotImplementedError, match="concrete design group"):
        function(SimpleNamespace(), *args)
