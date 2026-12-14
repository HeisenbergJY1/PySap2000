"""Read an active SAP2000 model, then import its scene into Rhino."""


def import_current_sap_scene(*, options=None, classify=None, configure=None, progress=None,
                             model_adapter=None, **import_options):
    """Import a saved active model, releasing the SAP connection before writing.

    ``classify(model, scene)`` may return category placements or ``None`` to
    cancel. Without a classifier, the normal scene layer options apply.
    ``configure(source_id)`` can select options and a classifier before extraction,
    or return ``None`` to cancel. ``progress(stage, completed, total)`` is an
    optional UI-independent callback; unknown counts are ``None``.
    ``model_adapter(model)`` may provide an operation-local, read-only model
    proxy for extraction and classification. It runs only after configuration
    succeeds and is never forwarded to the Rhino writer.
    """
    from PySap2000.application import Application
    from PySap2000.visualization import extract_scene
    from PySap2000.visualization.rhino import DisplayOptions, import_scene

    from PySap2000.utils.progress import progress_reporter

    reporter = progress_reporter(progress)
    progress_options = {"progress": reporter} if progress is not None else {}
    reporter("Connecting to SAP2000")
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
        if model_adapter is not None:
            model = model_adapter(model)
        scene = extract_scene(model, kinds=options.kinds, **progress_options)
        require_complete = import_options.get("incremental") or import_options.get("require_complete")
        if classify is not None and (not require_complete or getattr(getattr(scene, "metadata", None), "complete", True)):
            reporter("Organizing model categories")
            categories = classify(model, scene)
            if categories is None:
                return None
            import_options["categories"] = categories
    return import_scene(scene, options=options, **progress_options, **import_options)
