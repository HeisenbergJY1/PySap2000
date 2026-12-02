"""Database import outcome must retain native diagnostics."""
from types import SimpleNamespace
import pytest

pytestmark = pytest.mark.smoke
from PySap2000.database_tables import DatabaseTables
from PySap2000.exceptions import ResultError


def apply(response):
    model = SimpleNamespace(DatabaseTables=SimpleNamespace(ApplyEditedTables=lambda *args: response))
    return DatabaseTables.apply_edited_tables(model)


@pytest.mark.parametrize("counts,success", [((0, 0, 0, 2), True), ((0, 0, 3, 1), True), ((1, 0, 0, 0), False), ((0, 2, 0, 0), False)])
def test_import_outcome_and_diagnostics(counts, success):
    result = apply((*counts, "native import log", 0))
    assert result.success is success
    assert result.return_code == 0
    assert (result.num_fatal_errors, result.num_error_msgs, result.num_warn_msgs, result.num_info_msgs) == counts
    assert result.import_log == "native import log"


def test_failed_api_call_preserves_code_and_log():
    result = apply((0, 0, 0, 0, "failed", 7))
    assert result.success is False
    assert result.return_code == 7
    assert result.import_log == "failed"


@pytest.mark.parametrize("response", [(0,), (0, 0, 0, 0, 0), (-1, 0, 0, 0, "", 0), (False, 0, 0, 0, "", 0), (0, 0, 0, 0, 42, 0)])
def test_malformed_import_response_is_rejected(response):
    with pytest.raises(ResultError):
        apply(response)
