"""Module gán tải trọng đầu xà, gió thân cột và giải BAO NỘI LỰC (Envelope) theo mẫu D242-70new.

Đơn vị chuẩn:
- Lực: kN (1 tấn lực T ≈ 9.81 kN; 1 kN ≈ 101.97 kgf)
- Chiều dài: m
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

from .design_engine import MemberCheckResult, MemberInput, check_member
from .materials import get_steel_grade
from .sections import SectionLibrary
from .tower_3d import TowerModel3D, _body_half_width, _wind_kz
from .wind_tcvn2737 import (
    WindSpec2737,
    compute_wire_wind_kn,
    k_ze_tcvn2737,
    wind_pressure_kn_m2,
)


@dataclass
class ArmLoadInput:
    """Tải trọng tiêu chuẩn/tính toán tại 1 đầu xà (đơn vị kN)."""

    node_id: int
    label: str
    fx_wind_kn: float = 0.0       # Gió tác động lên dây (ngang tuyến +X)
    fz_vert_kn: float = -15.0     # Trọng lượng dây + sứ + phụ kiện (dấu âm hướng xuống)
    fy_broken_kn: float = 0.0     # Lực dọc tuyến khi đứt dây sự cố (+Y)
    gamma_f: float = 1.0          # Hệ số tải trọng (mặc định 1.0 nếu nhập lực tính toán)


@dataclass
class LoadComboSpec:
    """Cấu hình 1 tổ hợp tải trọng giống báo cáo D242-70new."""

    code: str                     # Ví dụ: "CB1"
    name: str                     # Ví dụ: "BT-90 (Bình thường, gió 90°)"
    enabled: bool = True
    gamma_tlbt: float = 1.05      # Hệ số trọng lượng bản thân
    gamma_wind: float = 1.20      # Hệ số gió thân cột & gió dây
    wx: float = 1.0               # Thành phần hướng gió theo X
    wy: float = 0.0               # Thành phần hướng gió theo Y
    broken_arm_label: str = ""    # Tên đầu xà bị đứt dây (để trống nếu bình thường)
    one_side_only: bool = False   # True nếu là tổ hợp căng dây 1 bên (CD1B-90)


@dataclass
class EnvelopeResult:
    """Kết quả bao nội lực toàn cột sau khi chạy nhiều tổ hợp CB."""

    combo_codes: List[str] = field(default_factory=list)
    member_checks: Dict[int, MemberCheckResult] = field(default_factory=dict)
    max_deflections_mm: Dict[str, float] = field(default_factory=dict)
    leg_reactions_envelope: List[Dict[str, object]] = field(default_factory=list)
    governing_combo_counts: Dict[str, int] = field(default_factory=dict)


def build_default_arm_loads(model: TowerModel3D) -> List[ArmLoadInput]:
    """Khởi tạo bảng tải đầu xà mặc định phù hợp với cấp điện áp và số xà của mô hình."""
    cfg = model.config
    rows: List[ArmLoadInput] = []
    for n in model.nodes:
        if not n.is_arm_tip:
            continue
        is_gw = n.label.startswith("GW") or n.label.startswith("1-1")
        if is_gw:
            fx = cfg.wire_wind_gw_kn
            fz = -cfg.wire_vert_gw_kn
            fy = round(cfg.wire_long_broken_kn * 0.55, 1)
        else:
            fx = cfg.wire_wind_phase_kn
            fz = -cfg.wire_vert_phase_kn
            fy = cfg.wire_long_broken_kn
        rows.append(
            ArmLoadInput(
                node_id=n.id,
                label=n.label,
                fx_wind_kn=round(fx, 1),
                fz_vert_kn=round(fz, 1),
                fy_broken_kn=round(fy, 1),
                gamma_f=1.0,
            )
        )
    return rows


def build_default_combinations(model: TowerModel3D) -> List[LoadComboSpec]:
    """Tạo đầy đủ tổ hợp tải chuẩn cột đỡ theo đúng báo cáo D242-70new:
    - Bình thường: BT-90, BT-45, BT-0
    - Sự cố đứt TỪNG dây chống sét: DCS1-90/45, DCS2-90/45, ...
    - Sự cố đứt TỪNG dây dẫn pha: DD1-90/45, DD2-90/45, ..., DDn-90/45
    - Lắp ráp / căng dây 1 bên: CD1B-90
    """
    arm_labels = [n.label for n in model.nodes if n.is_arm_tip]
    gw_arms = [lbl for lbl in arm_labels if lbl.startswith("GW") or lbl.startswith("1-1")]
    phase_arms = [lbl for lbl in arm_labels if lbl not in gw_arms]

    s2 = round(math.sqrt(0.5), 4)
    combos: List[LoadComboSpec] = [
        LoadComboSpec("CB1", "BT-90 (Bình thường, gió 90°)", True, 1.05, 1.20, 1.0, 0.0),
        LoadComboSpec("CB2", "BT-45 (Bình thường, gió 45°)", True, 1.05, 1.20, s2, s2),
        LoadComboSpec("CB3", "BT-0 (Bình thường, gió dọc tuyến)", True, 1.05, 1.20, 0.0, 1.0),
    ]

    idx = 4
    # Sự cố đứt TỪNG dây chống sét (gió 90° và 45°)
    for g_i, g_lbl in enumerate(gw_arms, start=1):
        combos.append(
            LoadComboSpec(
                f"CB{idx}",
                f"DCS{g_i}-90 (Đứt DCS {g_lbl}, gió 90°)",
                True, 1.05, 1.00, 1.0, 0.0, broken_arm_label=g_lbl,
            )
        )
        idx += 1
        combos.append(
            LoadComboSpec(
                f"CB{idx}",
                f"DCS{g_i}-45 (Đứt DCS {g_lbl}, gió 45°)",
                True, 1.05, 1.00, s2, s2, broken_arm_label=g_lbl,
            )
        )
        idx += 1

    # Sự cố đứt TỪNG dây dẫn pha (gió 90° và 45°)
    for p_i, p_lbl in enumerate(phase_arms, start=1):
        combos.append(
            LoadComboSpec(
                f"CB{idx}",
                f"DD{p_i}-90 (Đứt dây pha {p_lbl}, gió 90°)",
                True, 1.05, 1.00, 1.0, 0.0, broken_arm_label=p_lbl,
            )
        )
        idx += 1
        combos.append(
            LoadComboSpec(
                f"CB{idx}",
                f"DD{p_i}-45 (Đứt dây pha {p_lbl}, gió 45°)",
                True, 1.05, 1.00, s2, s2, broken_arm_label=p_lbl,
            )
        )
        idx += 1

    # Căng dây 1 bên (lắp ráp)
    combos.append(
        LoadComboSpec(f"CB{idx}", "CD1B-90 (Căng dây 1 bên, gió 90°)", True, 1.05, 1.00, 1.0, 0.0, one_side_only=True)
    )
    return combos


def _assemble_stiffness_matrix(
    model: TowerModel3D,
    lib: SectionLibrary,
) -> Tuple[np.ndarray, List[Tuple[int, float, float, float, float, float]], List[int]]:
    n_nodes = len(model.nodes)
    ndof = 3 * n_nodes
    K = np.zeros((ndof, ndof), dtype=float)
    elem_data = []

    for m in model.members:
        sec = lib.get(m.section_name)
        steel = get_steel_grade(sec.steel_grade)
        ea_kn = steel.e_mpa * sec.area_cm2 * 0.1
        ni, nj = model.nodes[m.node_i], model.nodes[m.node_j]
        dx, dy, dz = nj.x - ni.x, nj.y - ni.y, nj.z - ni.z
        L = math.sqrt(dx * dx + dy * dy + dz * dz)
        l, mc, n = dx / L, dy / L, dz / L
        k_val = ea_kn / L
        d = np.array([l, mc, n], dtype=float)
        block = k_val * np.outer(d, d)

        i3, j3 = 3 * m.node_i, 3 * m.node_j
        K[i3 : i3 + 3, i3 : i3 + 3] += block
        K[j3 : j3 + 3, j3 : j3 + 3] += block
        K[i3 : i3 + 3, j3 : j3 + 3] -= block
        K[j3 : j3 + 3, i3 : i3 + 3] -= block
        elem_data.append((m.id, ea_kn, L, l, mc, n))

    fixed_dofs = set()
    for nd in model.nodes:
        if nd.is_support:
            fixed_dofs.update((3 * nd.id, 3 * nd.id + 1, 3 * nd.id + 2))
    free_dofs = [i for i in range(ndof) if i not in fixed_dofs]
    return K, elem_data, free_dofs


def apply_wind_2737_to_arm_loads(
    model: TowerModel3D,
    arm_loads: List[ArmLoadInput],
    wind_spec: WindSpec2737,
) -> List[ArmLoadInput]:
    """Cập nhật lực gió Fx lên từng đầu xà theo TCVN 2737:2023 (dựa trên cao độ thực z của từng xà)."""
    updated: List[ArmLoadInput] = []
    for a in arm_loads:
        nd = model.nodes[a.node_id]
        is_gw = a.label.startswith("GW") or a.label.startswith("1-1")
        if is_gw:
            fx = compute_wire_wind_kn(nd.z, wind_spec.d_gw_mm, 1, wind_spec)
        else:
            fx = compute_wire_wind_kn(nd.z, wind_spec.d_phase_mm, wind_spec.n_bundle_phase, wind_spec)
        updated.append(
            ArmLoadInput(
                node_id=a.node_id,
                label=a.label,
                fx_wind_kn=round(fx, 2),
                fz_vert_kn=a.fz_vert_kn,
                fy_broken_kn=a.fy_broken_kn,
                gamma_f=a.gamma_f,
            )
        )
    return updated


def compute_panel_wind_table_2737(
    model: TowerModel3D,
    wind_spec: WindSpec2737,
) -> List[Dict[str, float]]:
    """Bảng tính chi tiết lực gió thân cột theo từng đốt (TCVN 2737:2023)."""
    cfg = model.config
    n_p = max(4, cfg.n_panels)
    dz = cfg.total_height_m / n_p
    rows: List[Dict[str, float]] = []
    for k in range(n_p):
        z_bot = k * dz
        z_top = (k + 1) * dz
        z_mid = 0.5 * (z_bot + z_top)
        w_avg = _body_half_width(z_mid, cfg) * 2.0
        a_panel = w_avg * dz * wind_spec.solidity_ratio
        kz = k_ze_tcvn2737(z_mid, wind_spec.terrain)
        w_tt = wind_pressure_kn_m2(z_mid, wind_spec)
        f_wind = w_tt * wind_spec.c_body * a_panel
        rows.append(
            {
                "Đốt": f"Đ{n_p - k}",
                "z_mid (m)": round(z_mid, 1),
                "k(z_e)": round(kz, 3),
                "W_tt (kPa)": round(w_tt, 3),
                "A_eff (m²)": round(a_panel, 2),
                "F_gió (kN)": round(f_wind, 2),
            }
        )
    return rows


def _build_nodal_force_vector(
    model: TowerModel3D,
    lib: SectionLibrary,
    arm_loads: Dict[int, ArmLoadInput],
    combo: LoadComboSpec,
    wind_spec: Optional[WindSpec2737] = None,
) -> np.ndarray:
    n_nodes = len(model.nodes)
    F = np.zeros(3 * n_nodes, dtype=float)
    cfg = model.config

    # 1. TLBT thực tế từ từng tiết diện thép
    for m in model.members:
        sec = lib.get(m.section_name)
        w_kn = sec.weight_kg_m * m.length_m * 0.00981 * combo.gamma_tlbt
        F[3 * m.node_i + 2] -= 0.5 * w_kn
        F[3 * m.node_j + 2] -= 0.5 * w_kn

    # 2. Gió thân cột theo từng đốt (ưu tiên công thức TCVN 2737:2023 nếu truyền wind_spec)
    n_p = max(4, cfg.n_panels)
    dz = cfg.total_height_m / n_p
    for k in range(n_p):
        z_top = (k + 1) * dz
        z_mid = (k + 0.5) * dz
        w_avg = _body_half_width(z_mid, cfg) * 2.0
        if wind_spec is not None:
            a_panel = w_avg * dz * wind_spec.solidity_ratio
            w_tt = wind_pressure_kn_m2(z_mid, wind_spec)
            # Khi tổ hợp sự cố có combo.gamma_wind < 1.2, quy đổi tỷ lệ tương ứng
            wind_ratio = combo.gamma_wind / 1.20 if combo.gamma_wind > 0 else 1.0
            f_wind = w_tt * wind_spec.c_body * a_panel * wind_ratio
        else:
            a_panel = w_avg * dz * 0.28
            kz = _wind_kz(z_mid)
            f_wind = combo.gamma_wind * cfg.w0_kpa * kz * 2.6 * a_panel
        fx_p = f_wind * combo.wx
        fy_p = f_wind * combo.wy

        top_nodes = [nd for nd in model.nodes if not nd.is_arm_tip and abs(nd.z - z_top) < max(0.35 * dz, 0.5)]
        if top_nodes:
            for nd in top_nodes:
                F[3 * nd.id] += fx_p / len(top_nodes)
                F[3 * nd.id + 1] += fy_p / len(top_nodes)

    # 3. Tải trọng đầu xà (Fx gió dây, Fz trọng lượng dây, Fy sự cố đứt dây)
    for nid, al in arm_loads.items():
        nd = model.nodes[nid]
        if combo.one_side_only and nd.x < 0:
            # Căng dây 1 bên: chỉ tải phía bên phải (+X)
            continue
        is_broken = bool(combo.broken_arm_label and al.label == combo.broken_arm_label)
        gf = al.gamma_f
        fz = al.fz_vert_kn * gf * (0.8 if is_broken else 1.0)
        # Nếu wind_spec được bật, fx_wind_kn đã tính theo TTGH cường độ (γ_f=2.1) của TCVN 2737:2023
        wind_ratio = (combo.gamma_wind / 1.20) if (wind_spec is not None and combo.gamma_wind > 0) else 1.0
        fx = al.fx_wind_kn * gf * combo.wx * wind_ratio * (0.7 if is_broken else 1.0)
        fy = al.fx_wind_kn * gf * combo.wy * wind_ratio * (0.7 if is_broken else 1.0)
        if is_broken:
            fy += al.fy_broken_kn * gf

        F[3 * nid] += fx
        F[3 * nid + 1] += fy
        F[3 * nid + 2] += fz

    return F


def run_envelope_analysis(
    model: TowerModel3D,
    lib: SectionLibrary,
    arm_loads: List[ArmLoadInput],
    combos: List[LoadComboSpec],
    bolt_grade: str = "5.6",
    curve: str = "b",
    wind_spec: Optional[WindSpec2737] = None,
) -> EnvelopeResult:
    """Giải FEM 3D cho TẤT CẢ tổ hợp đang bật và xuất bao nội lực (N_max, N_min) + phản lực móng."""
    active = [c for c in combos if c.enabled]
    if not active:
        raise ValueError("Cần bật ít nhất 1 tổ hợp tải trọng.")

    arm_map = {a.node_id: a for a in arm_loads}
    K, elem_data, free_dofs = _assemble_stiffness_matrix(model, lib)
    K_ff = K[np.ix_(free_dofs, free_dofs)]

    # Lưu cực trị từng thanh: {mem_id: (n_max, th_max, n_min, th_min)}
    mem_env: Dict[int, List[object]] = {m.id: [0.0, active[0].code, 0.0, active[0].code] for m in model.members}
    sup_nodes = [n for n in model.nodes if n.is_support]
    leg_env: Dict[int, Dict[str, object]] = {
        n.id: {
            "Chân móng": n.label,
            "Nén max (kN)": 0.0,
            "TH Nén": "",
            "Nhổ max (kN)": 0.0,
            "TH Nhổ": "",
            "Cắt ngang max (kN)": 0.0,
            "TH Cắt": "",
        }
        for n in sup_nodes
    }

    max_z = max(n.z for n in model.nodes)
    top_ids = [n.id for n in model.nodes if abs(n.z - max_z) < 0.05]

    result = EnvelopeResult(combo_codes=[c.code for c in active])

    # Cập nhật luôn tải trọng đầu vào hiển thị trên mô hình 3D (theo tổ hợp gió chính đầu tiên, thường là CB1)
    F_disp = _build_nodal_force_vector(model, lib, arm_map, active[0], wind_spec=wind_spec)
    model.nodal_loads_kn = {
        n.id: (round(float(F_disp[3 * n.id]), 2), round(float(F_disp[3 * n.id + 1]), 2), round(float(F_disp[3 * n.id + 2]), 2))
        for n in model.nodes
    }
    if wind_spec is not None:
        p_rows = compute_panel_wind_table_2737(model, wind_spec)
        model.panel_forces = [
            {
                "segment": r["Đốt"],
                "z_mid_m": r["z_mid (m)"],
                "f_wind_kn": r["F_gió (kN)"],
                "fx_kn": round(r["F_gió (kN)"] * active[0].wx, 2),
                "fy_kn": round(r["F_gió (kN)"] * active[0].wy, 2),
                "a_eff_m2": r["A_eff (m²)"],
                "kz": r["k(z_e)"],
            }
            for r in p_rows
        ]
    model.config.load_case = f"{active[0].code} ({active[0].name})"

    for combo in active:
        F = _build_nodal_force_vector(model, lib, arm_map, combo, wind_spec=wind_spec)
        F_f = F[free_dofs]
        u = np.zeros(len(F), dtype=float)
        try:
            u_f = np.linalg.solve(K_ff, F_f)
        except np.linalg.LinAlgError:
            u_f = np.linalg.lstsq(K_ff, F_f, rcond=None)[0]
        u[free_dofs] = u_f

        # Chuyển vị đỉnh lớn nhất cho tổ hợp này
        top_disp = max(
            math.hypot(u[3 * tid] * 1000.0, u[3 * tid + 1] * 1000.0) for tid in top_ids
        ) if top_ids else 0.0
        result.max_deflections_mm[combo.code] = round(top_disp, 1)

        # Phản lực móng
        R = K @ u - F
        for sn in sup_nodes:
            rx, ry, rz = float(R[3 * sn.id]), float(R[3 * sn.id + 1]), float(R[3 * sn.id + 2])
            rh = math.hypot(rx, ry)
            row = leg_env[sn.id]
            if rz > row["Nén max (kN)"]:
                row["Nén max (kN)"] = round(rz, 1)
                row["TH Nén"] = combo.code
            if rz < row["Nhổ max (kN)"]:
                row["Nhổ max (kN)"] = round(rz, 1)
                row["TH Nhổ"] = combo.code
            if rh > row["Cắt ngang max (kN)"]:
                row["Cắt ngang max (kN)"] = round(rh, 1)
                row["TH Cắt"] = combo.code

        # Lực dọc từng thanh
        for mid, ea_kn, L, l, mc, n in elem_data:
            m = model.members[mid]
            ui = u[3 * m.node_i : 3 * m.node_i + 3]
            uj = u[3 * m.node_j : 3 * m.node_j + 3]
            delta_l = (uj[0] - ui[0]) * l + (uj[1] - ui[1]) * mc + (uj[2] - ui[2]) * n
            axial_kn = float(ea_kn * delta_l / L)
            ev = mem_env[mid]
            if axial_kn > ev[0]:
                ev[0] = axial_kn
                ev[1] = combo.code
            if axial_kn < ev[2]:
                ev[2] = axial_kn
                ev[3] = combo.code

    # Chạy kiểm tra TCVN 5575:2024 bằng bao nội lực (N_max, N_min)
    gov_counts: Dict[str, int] = {}
    for m in model.members:
        n_max, th_max, n_min, th_min = mem_env[m.id]
        inp = MemberInput(
            group_id=m.segment,
            member_name=str(m.id),
            member_type=m.member_type,
            section_name=m.section_name,
            length_m=m.length_m,
            mu=m.mu,
            n_max_kn=float(n_max),
            n_min_kn=float(n_min),
            th_max=str(th_max),
            th_min=str(th_min),
            bolt_grade=bolt_grade,
            curve=curve,
        )
        chk = check_member(inp, lib)
        result.member_checks[m.id] = chk
        gov_code = str(th_max) if abs(chk.sigma_max_mpa) >= abs(chk.sigma_min_mpa) else str(th_min)
        gov_counts[gov_code] = gov_counts.get(gov_code, 0) + 1

    result.leg_reactions_envelope = list(leg_env.values())
    result.governing_combo_counts = gov_counts
    return result
