"""Compatibility entry point for Model3D clients such as SpanCoreLink."""

from ..adapters import model3d_to_scene
from .scene_builder import RhinoSceneBuilder


class RhinoBuilder(RhinoSceneBuilder):
    def build_model(
        self,
        model_3d,
        layer_name="SAP2000_Model",
        num_segments=8,
        organize_by_group=True,
        organize_by_type=True,
        create_solid=True,
        num_threads=4,
        **options,
    ):
        # Rhino document operations run on the host thread. Keep the old argument.
        return self.build_scene(
            model3d_to_scene(model_3d),
            layer_name=layer_name,
            num_segments=num_segments,
            organize_by_group=organize_by_group,
            organize_by_type=organize_by_type,
            create_solid=create_solid,
            **options,
        )
