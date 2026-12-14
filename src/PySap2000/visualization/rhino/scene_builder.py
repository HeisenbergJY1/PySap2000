"""Import scene geometry into a Rhino document, preserving ownership and identity."""

from collections import Counter, defaultdict
from contextlib import nullcontext
from dataclasses import replace

from PySap2000.logger import get_logger
from .scene_geometry import DisplayIssue, DisplayOptions, _name_color, prepare_scene

_log = get_logger("visualization.rhino")


def _match_placements(host, old, previous, items, prepared, layer_name, routing):
    """Match the same layer occurrence first, then detect moves between layers."""
    signatures = [host.signature(item, prepared, layer_name, **routing) for item in items]
    available = defaultdict(list)
    for guid in previous:
        available[old[guid][3][:3]].append(guid)
    matches = []
    for signature in signatures:
        candidates = available[signature[:3]]
        prior = next((guid for guid in candidates if old[guid][3] == signature), None)
        if prior is None and candidates:
            prior = candidates[0]
        if prior is not None:
            candidates.remove(prior)
        matches.append(prior)
    remaining = defaultdict(list)
    for candidates in available.values():
        for guid in candidates:
            component, _, kind, geometry, _ = old[guid][3]
            remaining[component, kind, geometry].append(guid)
    for index, signature in enumerate(signatures):
        component, _, kind, geometry, _ = signature
        candidates = remaining[component, kind, geometry]
        if matches[index] is None and candidates:
            matches[index] = candidates.pop()
    return zip(matches, signatures)


class RhinoSceneBuilder:
    def __init__(self, document=None, *, _host=None):
        self.document = document
        self._host = _host
        self.created_guids = []
        self.layer_structure = {}

    def build_scene(
        self,
        scene,
        layer_name="SAP2000_Model",
        num_segments=None,
        organize_by_group=True,
        organize_by_type=True,
        create_solid=None,
        *,
        options=None,
        source_id=None,
        replace_existing=True,
        zoom=False,
        color_override=None,
        organize_by_geometry=False,
        organize_by_section=False,
        categories=None,
        incremental=False,
        require_complete=False,
        progress=None,
    ):
        """Import a scene into one owned layer tree.

        ``categories`` optionally maps typed scene identities to sequences of
        category layer names. Each name places a copy under the same root. An
        omitted identity has no placement. A complete, unfiltered refresh
        removes stale placements owned by the same model and root.
        Incremental imports retain matching Rhino objects and require a complete
        source read. Set require_complete to protect a forced rebuild as well.
        Optional ``progress(stage, completed, total)`` reports real stage counts.
        """
        from PySap2000.utils.progress import progress_reporter
        reporter = progress_reporter(progress)
        progress_options = {"progress": reporter} if progress is not None else {}
        reporter("Validating imported geometry")
        options = options or DisplayOptions(solid=True)
        changes = {}
        if create_solid is not None:
            changes["solid"] = create_solid
        if num_segments is not None:
            changes["num_segments"] = num_segments
        options = replace(options, **changes)
        if (incremental or require_complete) and not getattr(scene.metadata, "complete", True):
            issues = tuple(
                DisplayIssue((issue.object_kind or issue.kind, issue.name), "extract",
                             issue.reason, "incomplete_snapshot", "error", "retained_previous")
                for issue in scene.metadata.issues
            )
            self.created_guids = []
            return dict(status="failed", geometry_guids={}, guids=[], layers=[],
                        stats=dict(total=0, success=0, failed=len(issues), degraded=0, partial=0),
                        objects={}, issues=issues, source_id=source_id or scene.metadata.model_id,
                        partial=False, retained_objects={})
        prepared = prepare_scene(scene, options, source_id=source_id, **progress_options)
        reporter("Organizing Rhino layers")
        grouped = defaultdict(list)
        placements = None
        if categories is not None:
            placements = {}
            colors = {}
            for identity, names in categories.items():
                if isinstance(names, str):
                    raise ValueError("Category names must be a sequence of strings")
                names = tuple(names)
                if any(not isinstance(name, str) or not name.strip() for name in names):
                    raise ValueError("Category names must be non-empty strings")
                placements[identity] = tuple(dict.fromkeys(names))
                for name in placements[identity]:
                    if name not in colors:
                        colors[name] = _name_color(name)
        for item in prepared.items:
            if placements is None:
                grouped[item.identity].append(item)
            else:
                for name in placements.get(item.identity, ()):
                    grouped[item.identity].append(
                        replace(item, category=name, color=colors[name])
                    )
        if self._host is None:
            from .host import RhinoDocumentHost

            host = RhinoDocumentHost(self.document)
        else:
            host = self._host
        old = {}
        if replace_existing:
            reporter("Checking existing imported geometry")
            ownership = {"signatures": True} if incremental else {}
            old = host.owned_objects(prepared.source_id, layer_name, **ownership)
        routing = dict(organize_by_group=organize_by_group, organize_by_type=organize_by_type,
                       organize_by_geometry=organize_by_geometry, organize_by_section=organize_by_section)
        batch = getattr(host, "geometry_batch", nullcontext)
        builds_before = getattr(host, "geometry_builds", 0)
        counts_by_action = Counter()
        objects = {}
        retained_objects = {}
        partial = set()
        issues = list(prepared.issues)
        failed = set()
        geometry_guids = defaultdict(list)
        old_by_identity = defaultdict(list)
        for guid, value in old.items():
            old_by_identity[value[1]].append(guid)
        token = host.begin_edit()
        try:
            for identity, items in reporter.items("Writing Rhino geometry", grouped.items()):
                created, placed_guids = [], []
                previous = old_by_identity.get(identity, ())
                kept, modified, superseded = set(), set(), set()
                actions = Counter()
                try:
                    if color_override is not None:
                        items = [replace(item, color=tuple(color_override)) for item in items]
                    matches = (
                        _match_placements(host, old, previous, items, prepared, layer_name, routing)
                        if incremental else [(None, None)] * len(items)
                    )
                    updates = []
                    with batch():
                        for item, (prior, signature) in zip(items, matches):
                            if prior is not None and old[prior][3][3] == signature[3]:
                                kept.add(prior)
                                placed_guids.append(prior)
                                if old[prior][3] != signature:
                                    updates.append((prior, item))
                                else:
                                    actions["reused"] += 1
                                continue
                            guid = host.add(item, prepared, layer_name, **routing)
                            if not guid:
                                raise RuntimeError("Rhino did not create the object")
                            created.append(guid)
                            placed_guids.append(guid)
                            if prior is not None:
                                superseded.add(prior)
                            actions["updated" if prior is not None else "added"] += 1
                    for prior, item in updates:
                        host.update_attributes(prior, item, prepared, layer_name, **routing)
                        modified.add(prior)
                        actions["attributes_updated"] += 1
                except Exception as exc:
                    if modified:
                        partial.add(identity)
                        counts_by_action["attributes_updated"] += len(modified)
                    try:
                        host.delete(created)
                    except Exception as cleanup:
                        partial.add(identity)
                        objects[identity] = created
                        issues.append(
                            DisplayIssue(
                                identity,
                                "cleanup",
                                str(cleanup),
                                "cleanup_failed",
                                "error",
                                "verify_partial_write",
                            )
                        )
                    retained_objects[identity] = list(old_by_identity.get(identity, ()))
                    failed.add(identity)
                    issues.append(
                        DisplayIssue(
                            identity,
                            "import",
                            str(exc),
                            "object_import_failed",
                            "error",
                            "retained_previous"
                            if old_by_identity.get(identity)
                            else "skipped",
                        )
                    )
                    _log.warning("Rhino import failed for %s: %s", identity, exc)
                    continue
                counts_by_action.update(actions)
                objects[identity] = placed_guids
                for item, guid in zip(items, placed_guids):
                    geometry_guids[item.geometry].append(guid)
                obsolete = [guid for guid in previous if guid not in kept]
                try:
                    if obsolete:
                        host.delete(obsolete)
                    counts_by_action["deleted"] += len(obsolete) - len(superseded)
                except Exception as exc:
                    partial.add(identity)
                    retained_objects[identity] = obsolete
                    issues.append(
                        DisplayIssue(
                            identity,
                            "replace",
                            "New geometry created; old geometry could not be deleted: "
                            + str(exc),
                            "replacement_cleanup_failed",
                            "warning",
                            "verify_previous",
                        )
                    )
            if (
                replace_existing
                and not failed
                and getattr(scene.metadata, "complete", True)
                and not scene.metadata.scope
                and not (options.groups or options.sections or options.identities)
            ):
                stale = [
                    guid
                    for guid, value in old.items()
                    if value[1] not in grouped
                    and value[1][0] in options.kinds
                    and value[1][0] in scene.metadata.object_kinds
                ]
                for guid in reporter.items("Removing stale imported objects", stale):
                    try:
                        host.delete([guid])
                        counts_by_action["deleted"] += 1
                    except Exception as exc:
                        identity = old[guid][1]
                        partial.add(identity)
                        retained_objects.setdefault(identity, []).append(guid)
                        issues.append(
                            DisplayIssue(
                                identity,
                                "cleanup",
                                str(exc),
                                "stale_cleanup_failed",
                                "warning",
                                "retained_previous",
                            )
                        )
        finally:
            reporter("Refreshing Rhino views")
            host.end_edit(token)
        self.created_guids = [guid for values in objects.values() for guid in values]
        counts = Counter(key[0] for key in grouped)
        stats = dict(
            counts,
            total=len(grouped),
            success=len(set(objects) - failed),
            failed=len(failed),
            degraded=len(prepared.issues),
            partial=len(partial),
            geometry_builds=getattr(host, "geometry_builds", 0) - builds_before,
            **{action: counts_by_action[action] for action in (
                "added", "updated", "attributes_updated", "deleted", "reused",
            )},
        )
        if zoom and hasattr(host, "zoom_extents"):
            host.zoom_extents()
        mixed = bool(partial or (failed and objects))
        status = (
            "partial"
            if mixed
            else "failed"
            if failed
            else "degraded"
            if issues
            else "success"
        )
        _log.info(
            "Rhino import completed",
            extra={
                "event": "rhino_import_completed",
                "source_id": prepared.source_id,
                "status": status,
                "object_count": len(objects),
                "failed_count": len(failed),
            },
        )
        return {
            "status": status,
            "geometry_guids": dict(geometry_guids),
            "guids": self.created_guids,
            "layers": list(getattr(host, "layers", {layer_name})),
            "stats": stats,
            "objects": objects,
            "issues": tuple(issues),
            "source_id": prepared.source_id,
            "partial": mixed,
            "retained_objects": retained_objects,
        }


def import_scene(scene, **options):
    document = options.pop("document", None)
    return RhinoSceneBuilder(document).build_scene(scene, **options)


def clear_imported(
    *, document=None, layer_name="SAP2000_Model", source_id=None, include_children=False
):
    from .host import RhinoDocumentHost

    host = RhinoDocumentHost(document)
    objects = host.owned_objects(
        source_id, layer_name, include_children=include_children
    )
    token = host.begin_edit()
    try:
        host.delete(list(objects))
    finally:
        host.end_edit(token)
    return len(objects)
