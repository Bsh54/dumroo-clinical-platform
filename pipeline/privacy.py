"""Small-cell suppression, complementary suppression and a simple attacker.

These are the proven statistical-disclosure-control ideas behind the query
API: primary suppression hides small cells, complementary suppression hides a
second cell so a published total cannot be used to recover the first one, and
the attacker check tries to recover hidden cells by subtraction.
"""

from __future__ import annotations


def suppress_partition(
    counts: dict[str, int], total: int | None, min_cell: int = 10
) -> dict[str, dict]:
    """Primary + complementary suppression for a one-way partition.

    If a published total and all but one part are known, the hidden part is one
    subtraction away.  So when one part is suppressed, we suppress the
    smallest other part too.
    """
    suppressed = {k for k, v in counts.items() if v < min_cell}
    if total is not None and len(suppressed) == 1:
        others = [(v, k) for k, v in counts.items() if k not in suppressed]
        if others:
            suppressed.add(min(others)[1])
    out = {}
    for k, v in counts.items():
        is_sup = k in suppressed
        out[k] = {
            "count": None if is_sup else v,
            "suppressed": is_sup,
            "reason": (f"count below {min_cell}" if v < min_cell else "complementary suppression")
            if is_sup
            else None,
        }
    return out


def recover_by_differencing(
    matrix: list[list[int | None]],
    row_totals: list[int | None] | None = None,
    col_totals: list[int | None] | None = None,
    grand_total: int | None = None,
) -> list[tuple[int, int, int]]:
    """Try to recover hidden cells by iterative row/column subtraction.

    ``None`` means a suppressed cell.  Returns the list of recovered cells as
    ``(row, col, value)``.  This is a direct-recovery check, not a full LP
    attacker: it is fast and catches the common subtraction leak.
    """
    n_rows = len(matrix)
    n_cols = len(matrix[0]) if n_rows else 0
    work = [row[:] for row in matrix]
    recovered: list[tuple[int, int, int]] = []

    def fill_row(r: int) -> bool:
        if row_totals is None or row_totals[r] is None:
            return False
        unknown = [c for c in range(n_cols) if work[r][c] is None]
        if len(unknown) != 1:
            return False
        c = unknown[0]
        known = sum(work[r][j] or 0 for j in range(n_cols) if j != c)
        value = row_totals[r] - known
        if value < 0:
            return False
        work[r][c] = value
        recovered.append((r, c, value))
        return True

    def fill_col(c: int) -> bool:
        if col_totals is None or col_totals[c] is None:
            return False
        unknown = [r for r in range(n_rows) if work[r][c] is None]
        if len(unknown) != 1:
            return False
        r = unknown[0]
        known = sum(work[i][c] or 0 for i in range(n_rows) if i != r)
        value = col_totals[c] - known
        if value < 0:
            return False
        work[r][c] = value
        recovered.append((r, c, value))
        return True

    changed = True
    while changed:
        changed = False
        for r in range(n_rows):
            if fill_row(r):
                changed = True
        for c in range(n_cols):
            if fill_col(c):
                changed = True
        # Grand total can also fill a single remaining unknown in the whole table.
        if grand_total is not None:
            unknown = [(r, c) for r in range(n_rows) for c in range(n_cols) if work[r][c] is None]
            if len(unknown) == 1:
                r, c = unknown[0]
                known = sum(work[i][j] or 0 for i in range(n_rows) for j in range(n_cols) if (i, j) != (r, c))
                value = grand_total - known
                if value >= 0:
                    work[r][c] = value
                    recovered.append((r, c, value))
                    changed = True
    return recovered


def differencing_risk(base: int, part: int, min_cell: int = 10) -> dict:
    """If base and part are published, the complement is base - part."""
    complement = base - part
    return {"base": base, "part": part, "complement": complement, "risky": complement < min_cell}


def k_anonymity_report(rows: list[dict], key_fields: list[str], k: int = 5) -> dict:
    """Group records by quasi-identifiers and report the equivalence classes.

    A record is k-anonymous if its class has at least k records.  This is the
    classic Sweeney definition; it is a useful check before releasing record
    level data, even when the API only releases counts.
    """
    from collections import Counter

    classes = Counter(tuple(r.get(f) for f in key_fields) for r in rows)
    sizes = sorted(classes.values())
    return {
        "quasi_identifiers": key_fields,
        "records": len(rows),
        "classes": len(classes),
        "min_class_size": sizes[0] if sizes else 0,
        "classes_below_k": sum(1 for v in sizes if v < k),
        "k": k,
        "class_sizes": sizes,
    }
