"""Bộ giải khung không gian 3D (6 bậc tự do/nút: ux, uy, uz, rx, ry, rz).

Hỗ trợ:
- Liên kết chân cột: **Ngàm (fixed)** (ux=uy=uz=rx=ry=rz=0, xuất đủ Rx, Ry, Rz, Mx, My, Mz)
  hoặc **Khớp (pinned)** (ux=uy=uz=0).
- Tự động tính **mô-men uốn tương ứng M_tư (kN·m)** cho từng thanh và cộng vào kiểm tra
  ứng suất kéo/nén đồng thời uốn: σ = N/(φA) ± M_tư/W theo TCVN 5575:2024.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np

from .design_engine import MemberInput, check_member
from .materials import get_steel_grade
from .sections import SectionLibrary
from .tower_3d import TowerModel3D


def _local_frame_matrix(dx: float, dy: float, dz: float, L: float) -> np.ndarray:
    """Ma trận xoay 3×3 từ hệ tọa độ tổng thể sang hệ địa phương của thanh (trục x dọc thanh)."""
    ex = np.array([dx / L, dy / L, dz / L], dtype=float)
    # Chọn vector tham chiếu không song song với ex
    if abs(ex[2]) < 0.99:
        ref = np.array([0.0, 0.0, 1.0], dtype=float)
    else:
        ref = np.array([1.0, 0.0, 0.0], dtype=float)
    ey = np.cross(ref, ex)
    ey /= np.linalg.norm(ey)
    ez = np.cross(ex, ey)
    ez /= np.linalg.norm(ez)
    return np.vstack((ex, ey, ez))


def _element_stiffness_local_12(
    e_kn_m2: float,
    g_kn_m2: float,
    area_m2: float,
    iy_m4: float,
    iz_m4: float,
    j_m4: float,
    L: float,
) -> np.ndarray:
    """Ma trận độ cứng phần tử khung không gian 12×12 (Euler-Bernoulli)."""
    k = np.zeros((12, 12), dtype=float)
    ea_l = e_kn_m2 * area_m2 / L
    gj_l = g_kn_m2 * j_m4 / L

    # Kéo / nén dọc trục
    k[0, 0] = k[6, 6] = ea_l
    k[0, 6] = k[6, 0] = -ea_l

    # Xoắn dọc trục
    k[3, 3] = k[9, 9] = gj_l
    k[3, 9] = k[9, 3] = -gj_l

    # Uốn quanh trục z địa phương (chuyển vị y, xoay rz)
    eiz = e_kn_m2 * iz_m4
    c1 = 12.0 * eiz / (L**3)
    c2 = 6.0 * eiz / (L**2)
    c3 = 4.0 * eiz / L
    c4 = 2.0 * eiz / L
    k[1, 1] = k[7, 7] = c1
    k[1, 7] = k[7, 1] = -c1
    k[1, 5] = k[5, 1] = k[1, 11] = k[11, 1] = c2
    k[7, 5] = k[5, 7] = k[7, 11] = k[11, 7] = -c2
    k[5, 5] = k[11, 11] = c3
    k[5, 11] = k[11, 5] = c4

    # Uốn quanh trục y địa phương (chuyển vị z, xoay ry)
    eiy = e_kn_m2 * iy_m4
    d1 = 12.0 * eiy / (L**3)
    d2 = 6.0 * eiy / (L**2)
    d3 = 4.0 * eiy / L
    d4 = 2.0 * eiy / L
    k[2, 2] = k[8, 8] = d1
    k[2, 8] = k[8, 2] = -d1
    k[2, 4] = k[4, 2] = k[2, 10] = k[10, 2] = -d2
    k[8, 4] = k[4, 8] = k[8, 10] = k[10, 8] = d2
    k[4, 4] = k[10, 10] = d3
    k[4, 10] = k[10, 4] = d4

    return k


def solve_tower_frame_3d(
    model: TowerModel3D,
    lib: SectionLibrary,
    support_type: str = "fixed",
    bolt_grade: str = "5.6",
    curve: str = "b",
    nodal_moments_knm: Dict[int, Tuple[float, float, float]] | None = None,
) -> Tuple[Dict[int, float], Dict[int, Tuple[float, float, float]]]:
    """Giải hệ khung không gian 3D (6 DOF/nút) có xét mô-men uốn M_tư và liên kết chân cột Ngàm/Khớp.

    Trả về:
    - member_moments_knm: {member_id: M_tư (kN·m)}
    - base_moments_knm: {support_node_id: (Mx, My, Mz) (kN·m)}
    """
    n_nodes = len(model.nodes)
    ndof = 6 * n_nodes
    K = np.zeros((ndof, ndof), dtype=float)
    F = np.zeros(ndof, dtype=float)

    for nid, (fx, fy, fz) in model.nodal_loads_kn.items():
        F[6 * nid : 6 * nid + 3] = (fx, fy, fz)
    if nodal_moments_knm:
        for nid, (mx, my, mz) in nodal_moments_knm.items():
            if 0 <= nid < n_nodes:
                F[6 * nid + 3 : 6 * nid + 6] = (mx, my, mz)

    elem_cache = []
    for m in model.members:
        sec = lib.get(m.section_name)
        steel = get_steel_grade(sec.steel_grade)
        # Quy đổi đơn vị sang kN và m
        e_kn_m2 = steel.e_mpa * 1000.0
        g_kn_m2 = steel.g_mpa * 1000.0
        area_m2 = sec.area_cm2 * 1e-4
        iy_m4 = sec.ix_cm4 * 1e-8
        iz_m4 = sec.ix_cm4 * 1e-8
        # Hằng số xoắn Saint-Venant gần đúng cho thép góc mỏng thành: J ≈ (2b - t)*t^3 / 3
        b_m = sec.b_mm / 1000.0
        t_m = sec.t_mm / 1000.0
        j_m4 = max(((2.0 * b_m - t_m) * (t_m**3)) / 3.0, 1e-12)

        ni, nj = model.nodes[m.node_i], model.nodes[m.node_j]
        dx, dy, dz = nj.x - ni.x, nj.y - ni.y, nj.z - ni.z
        L = math.sqrt(dx * dx + dy * dy + dz * dz)

        R3 = _local_frame_matrix(dx, dy, dz, L)
        T = np.zeros((12, 12), dtype=float)
        for blk in range(4):
            T[3 * blk : 3 * blk + 3, 3 * blk : 3 * blk + 3] = R3

        k_loc = _element_stiffness_local_12(e_kn_m2, g_kn_m2, area_m2, iy_m4, iz_m4, j_m4, L)
        k_glob = T.T @ k_loc @ T

        dofs = np.array(
            list(range(6 * m.node_i, 6 * m.node_i + 6))
            + list(range(6 * m.node_j, 6 * m.node_j + 6)),
            dtype=int,
        )
        K[np.ix_(dofs, dofs)] += k_glob
        elem_cache.append((m, k_loc, T, dofs))

    fixed_dofs = set()
    for nd in model.nodes:
        if nd.is_support:
            if support_type == "fixed":
                fixed_dofs.update(range(6 * nd.id, 6 * nd.id + 6))
            else:
                fixed_dofs.update(range(6 * nd.id, 6 * nd.id + 3))
    free_dofs = [i for i in range(ndof) if i not in fixed_dofs]

    K_ff = K[np.ix_(free_dofs, free_dofs)]
    F_f = F[free_dofs]

    u = np.zeros(ndof, dtype=float)
    try:
        u_f = np.linalg.solve(K_ff, F_f)
    except np.linalg.LinAlgError:
        u_f = np.linalg.lstsq(K_ff, F_f, rcond=None)[0]
    u[free_dofs] = u_f

    # Chuyển vị nút (mm)
    model.displacements_mm = {
        nid: (
            float(u[6 * nid] * 1000.0),
            float(u[6 * nid + 1] * 1000.0),
            float(u[6 * nid + 2] * 1000.0),
        )
        for nid in range(n_nodes)
    }

    # Phản lực gối (lực kN + mô-men kN·m tại chân cột nếu Ngàm)
    R = K @ u - F
    model.reactions_kn = {
        nd.id: (float(R[6 * nd.id]), float(R[6 * nd.id + 1]), float(R[6 * nd.id + 2]))
        for nd in model.nodes
        if nd.is_support
    }
    base_moments_knm: Dict[int, Tuple[float, float, float]] = {
        nd.id: (
            round(float(R[6 * nd.id + 3]), 3),
            round(float(R[6 * nd.id + 4]), 3),
            round(float(R[6 * nd.id + 5]), 3),
        )
        for nd in model.nodes
        if nd.is_support
    }

    # Nội lực từng thanh trong hệ địa phương (N và mô-men uốn M_tư)
    member_moments_knm: Dict[int, float] = {}
    for m, k_loc, T, dofs in elem_cache:
        u_loc = T @ u[dofs]
        f_loc = k_loc @ u_loc
        # f_loc[0] = -N_axial (đầu i kéo là âm theo quy ước nút); f_loc[6] = +N_axial
        axial_kn = float(f_loc[6])
        m_i = math.hypot(float(f_loc[4]), float(f_loc[5]))
        m_j = math.hypot(float(f_loc[10]), float(f_loc[11]))
        m_tu = max(m_i, m_j)

        m.axial_kn = round(axial_kn, 2)
        member_moments_knm[m.id] = round(m_tu, 3)

        n_max = axial_kn if axial_kn > 0 else 0.0
        n_min = axial_kn if axial_kn < 0 else 0.0
        inp = MemberInput(
            group_id=m.segment,
            member_name=str(m.id),
            member_type=m.member_type,
            section_name=m.section_name,
            length_m=m.length_m,
            mu=m.mu,
            n_max_kn=n_max,
            n_min_kn=n_min,
            m_max_knm=m_tu if n_max > 0 else 0.0,
            m_min_knm=m_tu if n_min < 0 else 0.0,
            th_max=model.config.load_case,
            th_min=model.config.load_case,
            bolt_grade=bolt_grade,
            curve=curve,
        )
        m.check = check_member(inp, lib)

    return member_moments_knm, base_moments_knm
