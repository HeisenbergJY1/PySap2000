"""Shared checks for SAP design summaries and pass/fail inventories."""
from PySap2000.com_helper import required_fields, valid_columns, valid_name
from PySap2000.exceptions import ResultError
from PySap2000.results._validation import result_count


def design_result_count(result, *, context, columns, numeric_columns):
    from .enums import ColumnDesignOption, RatioType
    enum_field = None
    if context.endswith(".GetSummaryResults"):
        enum_field = (3, RatioType)
    elif context.endswith(".GetSummaryResultsColumn"):
        enum_field = (2, ColumnDesignOption)
    indices = range(1, columns + 1)
    count = result_count(result, context=context, array_indices=indices,
                         string_indices=tuple(i for i in indices if i not in numeric_columns),
                         integer_indices=(enum_field[0],) if enum_field else ())
    if enum_field:
        index, enum = enum_field
        allowed = set(enum)
        for row in range(count):
            if result[index][row] not in allowed:
                raise ResultError("Unknown design option", details={
                    "operation": context, "context": context, "column": index, "row": row,
                    "native_return_code": 0, "value": result[index][row],
                })
    return count


def verify_passed(operation, callback):
    from .data_classes import VerifyPassedResult

    def valid(total, failed, unchecked, names):
        return (valid_columns(total, names) and all(map(valid_name, names or ()))
                and type(failed) is int and type(unchecked) is int and min(failed, unchecked) >= 0
                and failed + unchecked == total)

    total, failed, unchecked, names = required_fields(operation, "design", callback, 4, validate=valid)
    return VerifyPassedResult(total, failed, unchecked, list(names or ()))
