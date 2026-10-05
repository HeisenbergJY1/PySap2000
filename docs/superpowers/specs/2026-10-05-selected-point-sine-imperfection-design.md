# Selected-Point Sine Imperfection Design

## Goal

Add an executable example under `examples/Project` that applies a global out-of-plane initial geometric imperfection to the currently selected SAP2000 point objects. The example must change only each selected point's global `Y` coordinate.

## Geometry

1. Read the selected point names and their global Cartesian coordinates.
2. Sort the points by increasing `X` coordinate.
3. Define the span as `L = X_last - X_first`.
4. Ask for or accept a positive denominator `n`, then set `f = L / n`.
5. For each point, use `s = X - X_first` and apply:

   `Y_new = Y_old + f * sin(pi * s / L)`

   `X` and `Z` remain unchanged. The first and last points have zero sine offset.

The positive sign corresponds to increasing global `Y`; an optional sign argument may support the opposite side without changing the default behavior.

## Interface and flow

- The script is runnable directly from the repository and imports `Application` using the same path setup as existing examples.
- `--denominator`/`--ratio` accepts `n`; if omitted, an interactive prompt requests it.
- `--dry-run` prints the selected points, span, amplitude, and target coordinates without editing SAP2000.
- In normal mode, edits run inside `Application.begin_modification()` / `finish_modification()` and use the existing point coordinate edit helper or the equivalent SAP2000 COM call.
- After any successful geometry change, stale SAP2000 analysis results are deleted unless an explicit keep-results option is supplied.

## Validation and errors

- Fewer than two selected points: report an error and make no edits.
- Non-finite or non-positive denominator: report an error and make no edits.
- Zero or near-zero `X` span: report an error and make no edits.
- Coordinate read or coordinate update failure: report the point and return a non-zero exit status.

## Testing

Pure helper functions will be covered without SAP2000 by testing point sorting, span/amplitude calculation, sine offsets, endpoint preservation, and invalid inputs. SAP2000-dependent execution remains an integration workflow requiring a running Windows SAP2000 instance.

