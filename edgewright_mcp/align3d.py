"""Pure-Python 3D rigid-body Kabsch alignment for STEP/enclosure coordinate pairs."""

from __future__ import annotations

import math
from typing import Any


def _mat3_mul(A: list[list[float]], B: list[list[float]]) -> list[list[float]]:
    return [
        [sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)]
        for i in range(3)
    ]


def _mat3_T(A: list[list[float]]) -> list[list[float]]:
    return [[A[j][i] for j in range(3)] for i in range(3)]


def _mat3_vec(A: list[list[float]], v: list[float]) -> list[float]:
    return [sum(A[i][k] * v[k] for k in range(3)) for i in range(3)]


def _det3(A: list[list[float]]) -> float:
    return (
        A[0][0] * (A[1][1] * A[2][2] - A[1][2] * A[2][1])
        - A[0][1] * (A[1][0] * A[2][2] - A[1][2] * A[2][0])
        + A[0][2] * (A[1][0] * A[2][1] - A[1][1] * A[2][0])
    )


def _jacobi_eigen_sym3(S: list[list[float]]) -> tuple[list[float], list[list[float]]]:
    """Symmetric 3x3 eigendecomposition via Jacobi rotations: S = V * diag(w) * V^T."""
    A = [row[:] for row in S]
    V = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
    for _ in range(40):
        # Find largest off-diagonal element
        p, q = 0, 1
        best = abs(A[0][1])
        for i, j in ((0, 2), (1, 2)):
            if abs(A[i][j]) > best:
                best = abs(A[i][j])
                p, q = i, j
        if best < 1e-14:
            break
        diff = A[q][q] - A[p][p]
        if abs(diff) < 1e-15:
            theta = math.pi / 4.0
        else:
            theta = 0.5 * math.atan2(2.0 * A[p][q], diff)
        c = math.cos(theta)
        s = math.sin(theta)
        app = c * c * A[p][p] - 2.0 * s * c * A[p][q] + s * s * A[q][q]
        aqq = s * s * A[p][p] + 2.0 * s * c * A[p][q] + c * c * A[q][q]
        A[p][q] = A[q][p] = 0.0
        A[p][p] = app
        A[q][q] = aqq
        r = 3 - p - q
        apr = c * A[p][r] - s * A[q][r]
        aqr = s * A[p][r] + c * A[q][r]
        A[p][r] = A[r][p] = apr
        A[q][r] = A[r][q] = aqr
        for k in range(3):
            vkp = c * V[k][p] - s * V[k][q]
            vkq = s * V[k][p] + c * V[k][q]
            V[k][p] = vkp
            V[k][q] = vkq
    vals = [A[0][0], A[1][1], A[2][2]]
    order = sorted(range(3), key=lambda idx: vals[idx], reverse=True)
    sorted_vals = [vals[i] for i in order]
    sorted_V = [[V[row][col] for col in order] for row in range(3)]
    if _det3(sorted_V) < 0:
        for row in range(3):
            sorted_V[row][2] = -sorted_V[row][2]
    return sorted_vals, sorted_V


def _cross(a: list[float], b: list[float]) -> list[float]:
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


def _norm(v: list[float]) -> float:
    return math.sqrt(sum(x * x for x in v))


def _non_collinear(pts: list[list[float]]) -> bool:
    p0 = pts[0]
    rels = [[p[k] - p0[k] for k in range(3)] for p in pts[1:]]
    for i in range(len(rels)):
        for j in range(i + 1, len(rels)):
            if _norm(_cross(rels[i], rels[j])) > 1e-6:
                return True
    return False


def kabsch_pure(P: list[list[float]], Q: list[list[float]]) -> tuple[list[list[float]], list[float]]:
    """Compute rigid rotation R and shift t mapping P -> Q (minimizing sum ||R*p_i + t - q_i||^2)."""
    n = len(P)
    cp = [sum(p[k] for p in P) / n for k in range(3)]
    cq = [sum(q[k] for q in Q) / n for k in range(3)]
    Pc = [[p[k] - cp[k] for k in range(3)] for p in P]
    Qc = [[q[k] - cq[k] for k in range(3)] for q in Q]

    # Covariance H = Pc^T @ Qc
    H = [[sum(Pc[idx][i] * Qc[idx][j] for idx in range(n)) for j in range(3)] for i in range(3)]
    HtH = _mat3_mul(_mat3_T(H), H)
    eigvals, V = _jacobi_eigen_sym3(HtH)

    # Compute U columns u_j = H * v_j / sigma_j for non-zero singular values
    U_cols: list[list[float]] = []
    for col in range(2):
        sigma = math.sqrt(max(0.0, eigvals[col]))
        vj = [V[row][col] for row in range(3)]
        hv = _mat3_vec(H, vj)
        nrm = _norm(hv)
        if sigma > 1e-12 and nrm > 1e-12:
            uj = [x / nrm for x in hv]
        else:
            uj = [1.0 if k == col else 0.0 for k in range(3)]
        # Gram-Schmidt orthogonalize against previous U columns
        for prev in U_cols:
            dot = sum(uj[k] * prev[k] for k in range(3))
            uj = [uj[k] - dot * prev[k] for k in range(3)]
        nrm2 = _norm(uj)
        U_cols.append([x / nrm2 for x in uj])

    # Third column completes right-handed orthonormal basis
    u2 = _cross(U_cols[0], U_cols[1])
    U_cols.append([x / (_norm(u2) or 1.0) for x in u2])
    U = [[U_cols[col][row] for col in range(3)] for row in range(3)]

    # R = V^T? Wait: H = Pc^T @ Qc = U * Sigma * V^T => optimal R mapping p -> q is V * diag(1,1,d) * U^T
    Ut = _mat3_T(U)
    R = _mat3_mul(V, Ut)
    if _det3(R) < 0:
        V_adj = [row[:] for row in V]
        for row in range(3):
            V_adj[row][2] = -V_adj[row][2]
        R = _mat3_mul(V_adj, Ut)

    rcp = _mat3_vec(R, cp)
    shift = [cq[k] - rcp[k] for k in range(3)]
    return R, shift


def align_coordinate_pairs(
    pairs: dict[str, list[list[float]]],
    anchors: list[str] | None = None,
) -> dict[str, Any]:
    """
    Align new PCB/STEP XYZ positions against enclosure baseline XYZ positions using stationary anchors.
    Matches the exact semantics of `skills/assembly-check/scripts/align_by_refdes.py`.
    """
    if not isinstance(pairs, dict) or not pairs:
        raise ValueError("expected non-empty coordinate pairs keyed by reference")

    validated: dict[str, tuple[list[float], list[float]]] = {}
    for ref, item in pairs.items():
        if not isinstance(ref, str) or not ref.strip():
            raise ValueError(f"invalid reference {ref!r}")
        if not isinstance(item, list) or len(item) != 2:
            raise ValueError(f"{ref}: expected [new_xyz, enclosure_xyz]")
        src, dst = item
        if (
            not isinstance(src, list)
            or not isinstance(dst, list)
            or len(src) != 3
            or len(dst) != 3
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in (*src, *dst))
        ):
            raise ValueError(f"{ref}: each position must be 3 finite numbers in mm")
        validated[ref] = ([float(v) for v in src], [float(v) for v in dst])

    anchor_list = list(anchors) if anchors else list(validated.keys())
    if len(anchor_list) < 3 or len(set(anchor_list)) != len(anchor_list):
        raise ValueError("select at least three distinct anchors")
    missing = sorted(set(anchor_list) - validated.keys())
    if missing:
        raise ValueError(f"unknown anchors: {missing}")

    src_anchors = [validated[a][0] for a in anchor_list]
    dst_anchors = [validated[a][1] for a in anchor_list]
    if not _non_collinear(src_anchors) or not _non_collinear(dst_anchors):
        raise ValueError("anchor positions must be non-collinear in both frames")

    R, shift = kabsch_pure(src_anchors, dst_anchors)
    matrix_4x4 = [
        [round(R[0][0], 6), round(R[0][1], 6), round(R[0][2], 6), round(shift[0], 6)],
        [round(R[1][0], 6), round(R[1][1], 6), round(R[1][2], 6), round(shift[1], 6)],
        [round(R[2][0], 6), round(R[2][1], 6), round(R[2][2], 6), round(shift[2], 6)],
        [0.0, 0.0, 0.0, 1.0],
    ]

    anchor_set = set(anchor_list)
    residuals: dict[str, dict[str, Any]] = {}
    max_anchor_residual = 0.0
    moved_checks: list[str] = []

    for ref, (src, dst) in validated.items():
        aligned = [sum(R[i][k] * src[k] for k in range(3)) + shift[i] for i in range(3)]
        delta = [aligned[i] - dst[i] for i in range(3)]
        dist = _norm(delta)
        role = "anchor" if ref in anchor_set else "check"
        if role == "anchor":
            max_anchor_residual = max(max_anchor_residual, dist)
        elif dist > 0.05:
            moved_checks.append(ref)
        residuals[ref] = {
            "role": role,
            "dx_mm": round(delta[0], 4),
            "dy_mm": round(delta[1], 4),
            "dz_mm": round(delta[2], 4),
            "residual_mm": round(dist, 4),
        }

    return {
        "anchors": anchor_list,
        "matrix_new_to_enclosure": matrix_4x4,
        "max_anchor_residual_mm": round(max_anchor_residual, 4),
        "moved_check_refs": moved_checks,
        "parts": residuals,
    }
