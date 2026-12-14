"""Validated one-row-per-object projections for bulk object and quantity reads."""

from PySap2000.com_helper import valid_name
from PySap2000.exceptions import COMError

from .tables import DatabaseTables


def object_rows(model, key, identifier, required, names, *, optional=()):
    """Return complete requested rows, keeping native order and optional columns."""
    wanted = set(names)
    fields = [identifier, *required]
    table = DatabaseTables.get_table_for_display(model, key, [*fields, *optional], required=True)
    details = {
        "operation": "DatabaseTables.GetTableForDisplayArray",
        "table_key": key,
        "return_code": 0,
        "object": key,
    }
    missing = set(fields) - set(table.field_keys)
    if missing:
        raise COMError("Required table fields unavailable", details={**details, "fields": sorted(missing)})
    result = {}
    projection = fields + [field for field in optional if field in table.field_keys]
    for row in table.iter_dicts(projection):
        name = row[identifier]
        if name not in wanted:
            continue
        if name in result or not all(valid_name(row[field]) for field in fields):
            raise COMError("Duplicate or incomplete table row", details={**details, "object": name})
        result[name] = row
    if wanted - result.keys():
        raise COMError(
            "Missing required table rows", details={**details, "object": sorted(wanted - result.keys())}
        )
    return result
