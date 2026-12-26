"""Deterministic minimum-cost assignment, with explicit unmatched options."""

from __future__ import annotations

import math


def assignment(cost: list[list[float]]) -> list[int]:
    """Return a unique column per row, minimizing total cost in O(rows^2 * cols).

    Shortest augmenting paths maintain dual potentials on a rectangular matrix.
    Zero is a sentinel, and real indices start at one until the final conversion.
    """
    n = len(cost)
    if not n:
        return []
    m = len(cost[0])
    if n > m or any(len(row) != m or not all(map(math.isfinite, row)) for row in cost):
        raise ValueError("Expected a finite rectangular assignment with rows <= columns")
    u, v, owner, parent = [0.0] * (n + 1), [0.0] * (m + 1), [0] * (m + 1), [0] * (m + 1)
    for row in range(1, n + 1):
        owner[0] = row
        j = 0
        used = [False] * (m + 1)
        slack = [math.inf] * (m + 1)
        while owner[j]:
            used[j] = True
            i = owner[j]
            delta = math.inf
            best = 0
            for k in range(1, m + 1):
                if used[k]:
                    continue
                reduced = cost[i - 1][k - 1] - u[i] - v[k]
                if reduced < slack[k]:
                    slack[k] = reduced
                    parent[k] = j
                if slack[k] < delta:
                    best, delta = k, slack[k]
            for k in range(m + 1):
                if used[k]:
                    u[owner[k]] += delta
                    v[k] -= delta
                else:
                    slack[k] -= delta
            j = best
        while j:
            parent_col = parent[j]
            owner[j] = owner[parent_col]
            j = parent_col
    result = [-1] * n
    for k, i in enumerate(owner[1:]):
        if i:
            result[i - 1] = k
    return result


def match(cost: list[list[float | None]], *, miss: float) -> dict[int, int]:
    """None means forbidden. A distinct dummy column lets each row opt out."""
    if not cost or not cost[0]:
        return {}
    n = len(cost)
    m = len(cost[0])
    matrix = [[x if x is not None else miss + 1 for x in row] + [miss] * n for row in cost]
    return {
        i: j
        for i, j in enumerate(assignment(matrix))
        if j < m and cost[i][j] is not None and cost[i][j] < miss
    }
