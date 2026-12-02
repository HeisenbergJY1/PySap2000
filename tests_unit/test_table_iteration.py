"""Large table consumers can stream rows and request only needed columns."""
from itertools import islice
import tracemalloc

import pytest
from PySap2000.database_tables import TableData


def table(count=3):
    return TableData("T",1,["A","B","C"],count,[str(i) for i in range(count*3)])


def test_iter_rows_and_dicts_keep_column_order_and_normal_eager_output():
    data=table()
    assert list(data.iter_rows(["C","A"]))==[("2","0"),("5","3"),("8","6")]
    assert list(data.iter_dicts(["B"]))==[{"B":"1"},{"B":"4"},{"B":"7"}]
    assert data.to_dict_list()==list(data.iter_dicts())
    assert list(data.iter_rows([]))==[(),(),()]


def test_iteration_is_lazy_and_does_not_copy_all_rows():
    data=table(100_000)
    tracemalloc.start()
    try:
        rows=list(islice(data.iter_dicts(["A"]),3))
        peak=tracemalloc.get_traced_memory()[1]
    finally: tracemalloc.stop()
    assert rows==[{"A":"0"},{"A":"3"},{"A":"6"}]
    assert peak<100_000


@pytest.mark.parametrize("columns",[["missing"],["A","A"]])
def test_bad_column_projection_is_explicit(columns):
    with pytest.raises((ValueError,KeyError)):
        list(table().iter_rows(columns))


def test_empty_valid_tables_iterate_without_rows():
    assert list(table(0).iter_dicts())==[]


def test_dataframe_does_not_build_a_dict_list(monkeypatch):
    pd=pytest.importorskip("pandas")
    data=table(2)
    def eager():
        pytest.fail("dict-list intermediary should not be built")
    monkeypatch.setattr(data,"to_dict_list",eager)
    frame=data.to_dataframe()
    assert frame.columns.tolist()==["A","B","C"]
    assert frame.values.tolist()==[["0","1","2"],["3","4","5"]]
