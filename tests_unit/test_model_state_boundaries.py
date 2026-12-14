from types import SimpleNamespace
import gc
import weakref
import pytest

pytestmark = pytest.mark.smoke
from PySap2000 import Application
from PySap2000.database_tables import DatabaseTables
from PySap2000 import file as model_file

class Model:
    def __init__(self):
        self.key = "Before"
        self.DatabaseTables = SimpleNamespace(GetAvailableTables=lambda *a: (1, [self.key], [self.key], [1], 0))
        self.InitializeNewModel = self.reset
        self.File = SimpleNamespace(NewBlank=lambda: 0, OpenFile=lambda path: self.reset())
    def reset(self, *args):
        self.key = "After"
        return 0

@pytest.mark.parametrize("action", ["new", "open", "file_new", "file_open"])
def test_model_replacement_invalidates_tables(action):
    model = Model()
    assert DatabaseTables.resolve_table_key(model, "Before") == "Before"
    app = object.__new__(Application)
    app._model = model
    if action == "new": app.new_model()
    elif action == "open": app.open_model("other.sdb")
    elif action == "file_new": model_file.new_blank(model)
    else: model_file.open_file(model, "other.sdb")
    assert DatabaseTables.resolve_table_key(model, "After") == "After"
    assert DatabaseTables.resolve_table_key(model, "Before") == ""
    app._model = None


def test_table_cache_does_not_keep_model_alive():
    model = Model()
    DatabaseTables.get_available_tables(model)
    reference = weakref.ref(model)
    del model
    gc.collect()
    assert reference() is None


def test_sdk_model_generation_advances_only_after_successful_replacement():
    model = Model()
    app = object.__new__(Application)
    app._model = model
    app._model_generation = 0
    assert app.new_model() == 0
    assert app._model_generation == 1
    model.InitializeNewModel = lambda *args: 7
    assert app.new_model() == 7
    assert app._model_generation == 1
    assert app.open_model("replacement.sdb") == 0
    assert app._model_generation == 2
