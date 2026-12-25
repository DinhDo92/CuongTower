"""Phân tích dao động riêng 3D (Modal Analysis) cho cột thép đường dây 110kV–220kV.

Giải bài toán trị riêng tổng quát trên ma trận độ cứng giàn không gian K và
ma trận khối lượng tập trung M (lumped mass, gồm khối lượng thép góc + bản mã/bulông):
    K_ff · φ = ω² · M_ff · φ

Quy đổi bằng ma trận chéo M_ff^(-1/2) → bài toán trị riêng đối xứng chuẩn dùng
`numpy.linalg.eigh` (nhanh < 5 ms, không cần SciPy).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

import numpy as np

from .materials import get_steel_grade
from .sections import SectionLibrary
from .tower_3d import TowerModel3D


@dataclass
class ModalMode:
    mode_no: int
    omega_rad_s: float
    freq_hz: float
    period_s: float
    part_x_pct: float
    part_y_pct: float
    part_z_pct: float
    torsion_index: float
    dominant_type: str
    # Vector chuyển vị dạng dao động đã chuẩn hóa cực đại = 1.0 cho từng nút {node_id: (ux, uy, uz)}
    mode_shape: Dict[int, Tuple[float, float, float]] = field(default_factory=dict)


@dataclass
class ModalAnalysisResult:
    modes: List[ModalMode]
    total_mass_kg: float
    extra_mass_pct: float
    arm_extra_mass_kg: float
    sum_part_x_pct: float
    sum_part_y_pct: float
    sum_part_z_pct: float
    warnings: List[str] = field(default_factory=list)


def _classify_mode(px: float, py: float, pz: float, torsion_idx: float) -> str:
    """Phân loại sơ bộ dạng dao động: Uốn X, Uốn Y, Xoắn, Dọc trục Z hoặc Hỗn hợp."""
    if torsion_idx >= 0.45 and max(px, py) < 25.0:
        return "Xoắn (Torsion)"
    if px >= 1.5 * py and px >= 1.5 * pz and px >= 10.0:
        return "Uốn X (Ngang tuyến)"
    if py >= 1.5 * px and py >= 1.5 * pz and py >= 10.0:
        return "Uốn Y (Dọc tuyến)"
    if pz >= 1.5 * px and pz >= 1.5 * py and pz >= 10.0:
        return "Dọc trục Z"
    if torsion_idx >= 0.35:
        return "Xoắn / Kết hợp"
    return "Kết hợp (X–Y)"


def run_modal_analysis(
    model: TowerModel3D,
    lib: SectionLibrary,
    n_modes: int = 10,
    extra_mass_pct: float = 22.0,
    arm_extra_mass_kg: float = 0.0,
) -> ModalAnalysisResult:
    """Tính n_modes tần số dao động riêng đầu tiên (f_1..f_10) và dạng dao động 3D.

    - extra_mass_pct: Phần trăm khối lượng bổ sung cho bản mã (15%) + bulông (7%) = 22% mặc định.
    - arm_extra_mass_kg: Khối lượng phụ thêm (kg) gán vào mỗi nút đầu xà (sứ, tạ, dây...).
    """
    n_nodes = len(model.nodes)
    ndof = 3 * n_nodes
    K = np.zeros((ndof, ndof), dtype=float)
    m_diag = np.zeros(ndof, dtype=float)  # kg

    mass_factor = 1.0 + max(extra_mass_pct, 0.0) / 100.0

    for mem in model.members:
        sec = lib.get(mem.section_name)
        steel = get_steel_grade(sec.steel_grade)
        # Quy đổi đơn vị hệ SI: N và m để ω² = K / M có đơn vị (rad/s)² chính xác
        e_pa = steel.e_mpa * 1e6
        area_m2 = sec.area_cm2 * 1e-4

        ni, nj = model.nodes[mem.node_i], model.nodes[mem.node_j]
        dx, dy, dz = nj.x - ni.x, nj.y - ni.y, nj.z - ni.z
        L = math.sqrt(dx * dx + dy * dy + dz * dz)
        if L < 1e-6:
            continue

        c = np.array([dx / L, dy / L, dz / L], dtype=float)
        cc = np.outer(c, c) * (e_pa * area_m2 / L)  # N/m

        i0, j0 = 3 * mem.node_i, 3 * mem.node_j
        K[i0 : i0 + 3, i0 : i0 + 3] += cc
        K[j0 : j0 + 3, j0 : j0 + 3] += cc
        K[i0 : i0 + 3, j0 : j0 + 3] -= cc
        K[j0 : j0 + 3, i0 : i0 + 3] -= cc

        # Khối lượng tập trung (lumped mass) chia đều 2 đầu thanh
        mem_mass_kg = sec.weight_kg_m * L * mass_factor
        half_m = 0.5 * mem_mass_kg
        m_diag[i0 : i0 + 3] += half_m
        m_diag[j0 : j0 + 3] += half_m

    # Khối lượng phụ tại đầu xà (sứ, chuỗi cách điện, tạ chống rung...)
    if arm_extra_mass_kg > 0.0:
        for nd in model.nodes:
            if nd.is_arm_tip:
                i0 = 3 * nd.id
                m_diag[i0 : i0 + 3] += arm_extra_mass_kg

    # Khóa các nút chân móng (gối khớp)
    fixed_dofs = set()
    for nd in model.nodes:
        if nd.is_support:
            fixed_dofs.update((3 * nd.id, 3 * nd.id + 1, 3 * nd.id + 2))

    # Chỉ giữ bậc tự do không bị ngàm và có khối lượng > 0
    free_dofs = [i for i in range(ndof) if i not in fixed_dofs and m_diag[i] > 1e-9]
    if not free_dofs:
        return ModalAnalysisResult([], 0.0, extra_mass_pct, arm_extra_mass_kg, 0.0, 0.0, 0.0, ["Không có bậc tự do khả dụng."])

    K_ff = K[np.ix_(free_dofs, free_dofs)]
    m_f = m_diag[free_dofs]
    inv_sqrt_m = 1.0 / np.sqrt(m_f)

    # Đối xứng hóa nhẹ để tránh sai số số học
    K_ff = 0.5 * (K_ff + K_ff.T)
    A = (K_ff * inv_sqrt_m[:, None]) * inv_sqrt_m[None, :]
    A = 0.5 * (A + A.T)

    eigvals, eigvecs = np.linalg.eigh(A)

    # Tổng khối lượng dao động tự do theo mỗi phương (bằng nhau = sum(m_f)/3)
    rx = np.array([1.0 if (dof % 3 == 0) else 0.0 for dof in free_dofs], dtype=float)
    ry = np.array([1.0 if (dof % 3 == 1) else 0.0 for dof in free_dofs], dtype=float)
    rz = np.array([1.0 if (dof % 3 == 2) else 0.0 for dof in free_dofs], dtype=float)

    total_mass_kg = float(np.sum(m_f * rx))
    warnings: List[str] = []

    # Lọc các mode thực (bỏ qua mode suy biến ≈ 0 nếu có cơ cấu thanh thừa)
    k_take = min(max(1, n_modes), len(eigvals))
    modes: List[ModalMode] = []
    # Tọa độ để ước lượng chỉ số xoắn quanh trục Z đi qua (0, 0)
    node_xy = {nd.id: (nd.x, nd.y) for nd in model.nodes}

    for idx in range(k_take):
        lam = float(eigvals[idx])
        if lam <= 1e-6:
            warnings.append(f"Mode {idx + 1}: phát hiện độ cứng ≈ 0 (kiểm tra liên kết thanh thừa/nút tự do).")
            omega = 0.0
            freq = 0.0
            period = float("inf")
        else:
            omega = math.sqrt(lam)
            freq = omega / (2.0 * math.pi)
            period = 1.0 / freq

        phi_f = eigvecs[:, idx] * inv_sqrt_m
        # Chuẩn hóa khối lượng mô hình φ^T M φ = 1
        gen_m = float(np.sum(m_f * phi_f * phi_f))
        if gen_m > 0:
            phi_f = phi_f / math.sqrt(gen_m)

        lx = float(np.sum(m_f * phi_f * rx))
        ly = float(np.sum(m_f * phi_f * ry))
        lz = float(np.sum(m_f * phi_f * rz))

        px = (lx * lx / total_mass_kg * 100.0) if total_mass_kg > 0 else 0.0
        py = (ly * ly / total_mass_kg * 100.0) if total_mass_kg > 0 else 0.0
        pz = (lz * lz / total_mass_kg * 100.0) if total_mass_kg > 0 else 0.0

        # Đưa vào vector đầy đủ và chuẩn hóa cực đại chuyển vị nút = 1.0
        u_full = np.zeros(ndof, dtype=float)
        u_full[free_dofs] = phi_f
        max_disp = float(np.max(np.abs(u_full))) or 1.0

        mode_shape: Dict[int, Tuple[float, float, float]] = {}
        tangential_energy = 0.0
        total_hor_energy = 0.0
        for nd in model.nodes:
            ux = float(u_full[3 * nd.id]) / max_disp
            uy = float(u_full[3 * nd.id + 1]) / max_disp
            uz = float(u_full[3 * nd.id + 2]) / max_disp
            mode_shape[nd.id] = (ux, uy, uz)

            x, y = node_xy[nd.id]
            r = math.hypot(x, y)
            if r > 0.1:
                tx, ty = -y / r, x / r
                v_tan = ux * tx + uy * ty
                tangential_energy += v_tan * v_tan
                total_hor_energy += ux * ux + uy * uy

        torsion_idx = (tangential_energy / total_hor_energy) if total_hor_energy > 1e-9 else 0.0
        dom_type = _classify_mode(px, py, pz, torsion_idx)

        modes.append(
            ModalMode(
                mode_no=idx + 1,
                omega_rad_s=round(omega, 3),
                freq_hz=round(freq, 3),
                period_s=round(period, 4) if math.isfinite(period) else 0.0,
                part_x_pct=round(px, 2),
                part_y_pct=round(py, 2),
                part_z_pct=round(pz, 2),
                torsion_index=round(torsion_idx, 3),
                dominant_type=dom_type,
                mode_shape=mode_shape,
            )
        )

    return ModalAnalysisResult(
        modes=modes,
        total_mass_kg=round(total_mass_kg, 1),
        extra_mass_pct=extra_mass_pct,
        arm_extra_mass_kg=arm_extra_mass_kg,
        sum_part_x_pct=round(sum(m.part_x_pct for m in modes), 2),
        sum_part_y_pct=round(sum(m.part_y_pct for m in modes), 2),
        sum_part_z_pct=round(sum(m.part_z_pct for m in modes), 2),
        warnings=warnings,
    )
