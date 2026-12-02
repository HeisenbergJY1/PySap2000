"""Read an active SAP2000 model, then import its scene into Rhino."""


def import_current_sap_scene(*, options=None, classify=None, configure=None, **import_options):
    """Import a saved active model, releasing the SAP connection before writing.

    ``classify(model, scene)`` may return category placements or ``None`` to
    cancel. Without a classifier, the normal scene layer options apply.
    ``configure(source_id)`` can select options and a classifier before extraction,
    or return ``None`` to cancel.
    """
    from PySap2000.application import Application
    from PySap2000.visualization import extract_scene
    from PySap2000.visualization.rhino import DisplayOptions, import_scene

    options = options or DisplayOptions(solid=True)
    with Application() as app:
        model = app.model
        if not model.GetModelFilepath():
            raise ValueError("Please save the SAP2000 model before importing.")
        if configure is not None:
            from PySap2000.visualization.extractor import _model_identity

            configured = configure(_model_identity(model))
            if configured is None:
                return None
            options, classify = configured
        scene = extract_scene(model, kinds=options.kinds)
        require_complete = import_options.get("incremental") or import_options.get("require_complete")
        if classify is not None and (not require_complete or getattr(getattr(scene, "metadata", None), "complete", True)):
            categories = classify(model, scene)
            if categories is None:
                return None
            import_options["categories"] = categories
    return import_scene(scene, options=options, **import_options)
