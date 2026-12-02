"""Rhino preview backend: operates inside an existing Rhino document."""
from ..registry import register_backend


class RhinoBackend:
    def show(self, scene, **options):
        from ..rhino import preview_scene
        return preview_scene(scene,**options)


register_backend("rhino",RhinoBackend)
