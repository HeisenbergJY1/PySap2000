"""Explicit invalidation hooks used immediately before native model mutations."""


def invalidate_table_metadata(model) -> None:
    """Expire active read metadata without affecting creation-name snapshots."""
    from .database_tables.tables import DatabaseTables

    DatabaseTables.clear_table_cache(model)


def invalidate_creation_names(model) -> None:
    """Expire operation-local names before entity-changing native writes."""
    from ._creation import invalidate_creation_names as invalidate_names

    invalidate_names(model)
