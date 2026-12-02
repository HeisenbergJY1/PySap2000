"""Document-scoped preview sessions. SAP2000 is never accessed during redraw."""

from dataclasses import replace
from types import MappingProxyType
from time import perf_counter

from .scene_geometry import DisplayOptions, prepare_scene

_previews = {}


class RhinoPreview:
    def __init__(
        self, scene, options=None, *, document=None, source_id=None, _host=None
    ):
        self.options = options or DisplayOptions()
        started = perf_counter()
        prepared = prepare_scene(scene, self.options, source_id=source_id)
        self._prepare_seconds = perf_counter() - started
        if _host is None:
            from .host import RhinoDisplayHost

            _host = RhinoDisplayHost(document)
        self._host = _host
        self._source_id = prepared.source_id
        self._explicit_source_id = source_id is not None
        self.scene = scene
        self.prepared = prepared
        self.highlighted = frozenset()
        self.visible = True
        self._closed = False
        self._registry_key = None
        try:
            self._host.present(prepared, self.highlighted, True)
            if hasattr(self._host, "on_close"):
                self._host.on_close(self.close)
        except Exception:
            self._host.close()
            raise

    @property
    def closed(self):
        if (
            not self._closed
            and hasattr(self._host, "document")
            and not self._host.document.IsAvailable
        ):
            self.close()
        return self._closed

    @property
    def issues(self):
        return self.prepared.issues + tuple(getattr(self._host, "issues", ()))

    @property
    def stats(self):
        return MappingProxyType(
            dict(
                getattr(self._host, "stats", {}), prepare_seconds=self._prepare_seconds
            )
        )

    @property
    def status(self):
        if any(i.action in {"skipped", "retained_previous"} for i in self.issues):
            return "failed" if self.stats.get("compiled_count") == 0 else "partial"
        return "degraded" if self.issues else "success"

    @property
    def objects(self):
        result = {}
        for item in getattr(self._host, "rendered_items", self.prepared.items):
            result.setdefault(item.identity, []).append(item)
        return MappingProxyType({key: tuple(value) for key, value in result.items()})

    def _check(self):
        if self.closed:
            raise RuntimeError("Preview is closed")

    def update(self, scene, options=None):
        self._check()
        options = options or self.options
        source_id = (
            self._source_id
            if self._explicit_source_id
            else (scene.metadata.model_id or self._source_id)
        )
        started = perf_counter()
        prepared = prepare_scene(scene, options, source_id=source_id)
        prepare_seconds = perf_counter() - started
        highlighted = (
            self.highlighted if prepared.source_id == self._source_id else frozenset()
        )
        self._host.present(prepared, highlighted, self.visible)
        self.scene, self.options, self.prepared = scene, options, prepared
        self.highlighted = highlighted
        self._source_id = source_id
        self._prepare_seconds = prepare_seconds
        return self

    def set_options(self, **changes):
        return self.update(self.scene, replace(self.options, **changes))

    def highlight(self, identities=()):
        self._check()
        highlighted = frozenset(tuple(value) for value in identities)
        self._host.present(self.prepared, highlighted, self.visible)
        self.highlighted = highlighted
        return self

    def hide(self):
        self._check()
        self._host.present(self.prepared, self.highlighted, False)
        self.visible = False
        return self

    def show(self):
        self._check()
        self._host.present(self.prepared, self.highlighted, True)
        self.visible = True
        return self

    def clear(self):
        self._check()
        return self.update(
            replace(self.scene, nodes=(), frames=(), areas=(), restraints=())
        )

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            self._host.close()
        finally:
            if self._registry_key is not None:
                _previews.pop(self._registry_key, None)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def preview_scene(
    scene, *, options=None, document=None, slot="default", source_id=None
):
    from .host import active_document

    document = active_document(document)
    key = (int(document.RuntimeSerialNumber), str(slot))
    previous = _previews.get(key)
    if previous is not None and not previous.closed:
        if source_id is not None and str(source_id) != previous._source_id:
            previous.close()
        else:
            return previous.update(scene, options)
    preview = RhinoPreview(scene, options, document=document, source_id=source_id)
    preview._registry_key = key
    _previews[key] = preview
    return preview


def clear_preview(*, document=None, slot="default"):
    from .host import active_document

    document = active_document(document)
    preview = _previews.get((int(document.RuntimeSerialNumber), str(slot)))
    if preview is not None:
        preview.close()
