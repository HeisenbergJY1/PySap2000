"""Model adapters stay scoped to one read and never reach the Rhino writer."""
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize('cancel', [False, True])
def test_adapter_is_applied_after_options_and_shared_with_classifier(monkeypatch, cancel):
    from PySap2000 import application, visualization
    from PySap2000.visualization import rhino

    calls = []
    raw = SimpleNamespace(GetModelFilepath=lambda: 'C:/models',
                          GetModelFilename=lambda full: 'C:/models/model.sdb')
    adapted = SimpleNamespace()
    scene = SimpleNamespace(metadata=SimpleNamespace(complete=True))
    class App:
        model = raw
        def __enter__(self):
            calls.append('connect')
            return self
        def __exit__(self, *args):
            calls.append('disconnect')
    def configure(source):
        calls.append('configure')
        return None if cancel else (rhino.DisplayOptions(), classify)
    def adapter(model):
        assert model is raw
        calls.append('adapt')
        return adapted
    def extract(model, **options):
        assert model is adapted
        calls.append('extract')
        return scene
    def classify(model, value):
        assert model is adapted and value is scene
        calls.append('classify')
        return {}
    def write(value, **options):
        assert value is scene and calls[-1] == 'disconnect'
        assert 'model_adapter' not in options
        calls.append('write')
        return 'result'
    monkeypatch.setattr(application, 'Application', App)
    monkeypatch.setattr(visualization, 'extract_scene', extract)
    monkeypatch.setattr(rhino, 'import_scene', write)
    result = rhino.import_current_sap_scene(configure=configure, model_adapter=adapter)
    if cancel:
        assert result is None and calls == ['connect', 'configure', 'disconnect']
    else:
        assert result == 'result'
        assert calls == ['connect', 'configure', 'adapt', 'extract', 'classify', 'disconnect', 'write']


def test_adapter_failure_releases_connection_without_writing(monkeypatch):
    from PySap2000 import application
    from PySap2000.visualization import rhino
    calls = []
    class App:
        model = SimpleNamespace(GetModelFilepath=lambda: 'C:/models')
        def __enter__(self):
            return self
        def __exit__(self, *args):
            calls.append('disconnect')
    def adapter(model):
        raise RuntimeError('Cannot read model')
    monkeypatch.setattr(application, 'Application', App)
    monkeypatch.setattr(rhino, 'import_scene', lambda *a, **kw: pytest.fail('must not write'))
    with pytest.raises(RuntimeError, match='Cannot read model'):
        rhino.import_current_sap_scene(model_adapter=adapter)
    assert calls == ['disconnect']
