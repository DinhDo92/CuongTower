"""Gom nhóm tự động các thanh đồng dạng (đối xứng hình học 4 mặt quanh trục Z).

Quy ước giống PLS-TOWER / SGE TOWER / D242-70new mà kỹ sư thiết kế cột thép sử dụng:
- 4 thanh chính cùng đốt → 1 nhóm (4 thanh).
- 8 thanh xiên / thanh giằng biên đối xứng trên 4 mặt ở cùng cao độ → 1 nhóm (8 thanh).
- 4 thanh giằng mặt bằng đối xứng xoay 90° quanh trục đứng Z → 1 nhóm (4 thanh).
- Với mỗi nhóm, lấy bao nội lực nguy hiểm nhất (N_max, N_min âm nhất, M_tư max, HSUD max)
  để kiểm tra và thống nhất 1 tiết diện cho toàn bộ nhóm.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from .design_engine import MemberInput, auto_select_section
from .sections import SectionLibrary
from .tower_3d import Member3D, TowerModel3D, solve_tower_fem


@dataclass
class SymmetricGroup:
    group_code: str          # VD: "[1]", "[2]", ...
    group_no: int
    segment: str
    member_type: str
    section_name: str
    count: int
    member_ids: List[int]
    member_ids_str: str      # VD: "62-64-63-61-59-57-58-60"
    length_m: float
    total_length_m: float
    total_weight_kg: float
    governing_id: int
    n_max_kn: float
    n_min_kn: float
    m_tu_knm: float
    sigma_max_mpa: float
    sigma_min_mpa: float
    lambda_tt: float
    lambda_limit: float
    phi: float
    hsud: float
    bolts_m16: int
    bolts_m20: int
    bolts_m24: int
    status: str
    z_min_m: float = 0.0
    z_max_m: float = 0.0


def _member_symmetry_signature(
    model: TowerModel3D,
    m: Member3D,
    tol_m: float = 0.03,
) -> Tuple:
    """Chữ ký hình học bất biến theo phép xoay 90° và đối xứng gương qua mặt phẳng XZ / YZ."""
    ni, nj = model.nodes[m.node_i], model.nodes[m.node_j]
    z1, z2 = sorted((ni.z, nj.z))
    r1 = math.hypot(ni.x, ni.y)
    r2 = math.hypot(nj.x, nj.y)
    rs1, rs2 = sorted((r1, r2))

    # Góc dốc tuyệt đối theo chiều dài để phân biệt thanh chéo/đứng/ngang
    def q(v: float) -> int:
        return int(round(v / tol_m))

    return (
        m.segment,
        m.member_type,
        q(z1),
        q(z2),
        q(rs1),
        q(rs2),
        q(m.length_m),
    )


def _segment_sort_key(seg: str) -> int:
    s = seg.strip()
    if s.startswith("Đ") and s[1:].isdigit():
        return -int(s[1:])  # Đn (chân cột) trước → Đ1 (đỉnh cột)
    return 0


def build_symmetric_groups(
    model: TowerModel3D,
    tol_m: float = 0.03,
    member_group_overrides: Dict[int, str] | None = None,
) -> Tuple[List[SymmetricGroup], Dict[int, str]]:
    """Gom nhóm toàn bộ thanh đồng dạng trên mô hình 3D.

    - `member_group_overrides`: dict tùy chọn `{member_id: "[Mã nhóm]"}` khi kỹ sư tự sửa lại nhóm.
    Trả về:
    - danh sách `SymmetricGroup` đã đánh mã `[1]`, `[2]`, ...
    - dict ánh xạ `{member_id: "[1]"}` để gắn lên sơ đồ 3D / bảng kiểm tra / báo cáo.
    """
    buckets: Dict[Tuple, List[Member3D]] = {}
    for m in model.members:
        sig = _member_symmetry_signature(model, m, tol_m=tol_m)
        buckets.setdefault(sig, []).append(m)

    type_order = {
        "Thanh chính": 0,
        "Thanh xiên": 1,
        "Thanh xiên gối": 1,
        "Thanh phụ": 2,
        "Thanh xà nén": 3,
        "Thanh xà kéo": 4,
    }

    # Sắp xếp nhóm theo thứ tự từ chân lên đỉnh, sau đó theo loại thanh và cao độ
    sorted_items = sorted(
        buckets.items(),
        key=lambda kv: (
            _segment_sort_key(kv[0][0]),
            type_order.get(kv[0][1], 9),
            kv[0][2],
            kv[0][3],
            kv[0][6],
        ),
    )

    # Nếu có chỉnh sửa tay của kỹ sư, ánh xạ lại các thanh theo mã nhóm đích
    raw_groups: Dict[str, List[Member3D]] = {}
    order_codes: List[str] = []
    for idx, (_, mems) in enumerate(sorted_items, start=1):
        code = f"[{idx}]"
        order_codes.append(code)
        raw_groups[code] = []
        for m in mems:
            target_code = member_group_overrides.get(m.id, code) if member_group_overrides else code
            if target_code not in raw_groups:
                raw_groups[target_code] = []
                order_codes.append(target_code)
            raw_groups[target_code].append(m)

    groups: List[SymmetricGroup] = []
    member_to_group: Dict[int, str] = {}

    for idx, code in enumerate(order_codes, start=1):
        mems = raw_groups.get(code, [])
        if not mems:
            continue
        mems_sorted = sorted(mems, key=lambda x: x.id)
        ids = [m.id for m in mems_sorted]
        ids_str = "-".join(str(i) for i in ids)
        for i in ids:
            member_to_group[i] = code

        checked = [m for m in mems_sorted if m.check is not None]
        if checked:
            gov = max(checked, key=lambda m: m.check.hsud)
            n_max = max(m.check.n_max_kn for m in checked)
            n_min = min(m.check.n_min_kn for m in checked)
            m_tu = max(max(m.check.m_max_knm, m.check.m_min_knm) for m in checked)
            sig_max = max(m.check.sigma_max_mpa for m in checked)
            sig_min = min(m.check.sigma_min_mpa for m in checked)
            tot_w = sum(m.check.weight_kg for m in checked)
            lam_tt = gov.check.lambda_tt
            lam_lim = gov.check.lambda_limit
            phi = gov.check.phi
            hsud = gov.check.hsud
            b16 = max(m.check.bolts_m16 for m in checked)
            b20 = max(m.check.bolts_m20 for m in checked)
            b24 = max(m.check.bolts_m24 for m in checked)
            status = "ĐẠT" if all(m.check.status == "ĐẠT" for m in checked) else "KHÔNG ĐẠT"
            gov_id = gov.id
        else:
            n_max = max((max(m.axial_kn, 0.0) for m in mems_sorted), default=0.0)
            n_min = min((min(m.axial_kn, 0.0) for m in mems_sorted), default=0.0)
            m_tu = sig_max = sig_min = tot_w = lam_tt = lam_lim = phi = hsud = 0.0
            b16 = b20 = b24 = 0
            status = "CHƯA KIỂM"
            gov_id = ids[0]

        z_vals = [model.nodes[m.node_i].z for m in mems_sorted] + [model.nodes[m.node_j].z for m in mems_sorted]
        avg_len = sum(m.length_m for m in mems_sorted) / len(mems_sorted)
        sec_names = sorted(set(m.section_name for m in mems_sorted))
        sec_display = sec_names[0] if len(sec_names) == 1 else ", ".join(sec_names)
        seg_label = mems_sorted[0].segment
        type_label = mems_sorted[0].member_type

        groups.append(
            SymmetricGroup(
                group_code=code,
                group_no=idx,
                segment=seg_label,
                member_type=type_label,
                section_name=sec_display,
                count=len(mems_sorted),
                member_ids=ids,
                member_ids_str=ids_str,
                length_m=round(avg_len, 2),
                total_length_m=round(sum(m.length_m for m in mems_sorted), 2),
                total_weight_kg=round(tot_w, 1),
                governing_id=gov_id,
                n_max_kn=round(n_max, 1),
                n_min_kn=round(n_min, 1),
                m_tu_knm=round(m_tu, 3),
                sigma_max_mpa=round(sig_max, 2),
                sigma_min_mpa=round(sig_min, 2),
                lambda_tt=round(lam_tt, 1),
                lambda_limit=round(lam_lim, 0),
                phi=round(phi, 3),
                hsud=round(hsud, 3),
                bolts_m16=b16,
                bolts_m20=b20,
                bolts_m24=b24,
                status=status,
                z_min_m=round(min(z_vals), 2),
                z_max_m=round(max(z_vals), 2),
            )
        )

    return groups, member_to_group


def auto_select_symmetric_groups(
    model: TowerModel3D,
    lib: SectionLibrary,
    max_iters: int = 3,
    min_b_mm: float = 45.0,
    min_t_mm: float = 4.0,
    max_hsud: float = 0.95,
    bolt_grade: str = "5.6",
    curve: str = "b",
) -> Tuple[List[SymmetricGroup], List[str]]:
    """Tự động chọn 1 tiết diện nhẹ nhất & đạt chuẩn cho từng nhóm thanh đồng dạng.

    Với mỗi nhóm (cùng chiều dài, cùng vị trí đối xứng 4 mặt):
    - Lấy thanh nguy hiểm nhất trong nhóm (bao lực kéo N_max, nén N_min, mô-men M_tư max).
    - Chọn tiết diện đạt TCVN 5575:2024 + kích thước tối thiểu ngành điện (EVN).
    - Gán đồng nhất tiết diện đó cho toàn bộ thanh trong nhóm rồi giải lại FEM 3D.
    """
    evn_mins = {
        "Thanh chính": (max(min_b_mm, 90.0), max(min_t_mm, 6.0)),
        "Thanh xà nén": (max(min_b_mm, 65.0), max(min_t_mm, 5.0)),
        "Thanh xà kéo": (max(min_b_mm, 60.0), max(min_t_mm, 5.0)),
        "Thanh xiên gối": (max(min_b_mm, 50.0), max(min_t_mm, 4.0)),
        "Thanh xiên": (max(min_b_mm, 50.0), max(min_t_mm, 4.0)),
        "Thanh phụ": (min_b_mm, min_t_mm),
    }

    logs: List[str] = []
    groups: List[SymmetricGroup] = []
    mem_by_id = {m.id: m for m in model.members}

    for it in range(1, max_iters + 1):
        groups, _ = build_symmetric_groups(model)
        changed_groups = 0
        w_before = model.total_weight_kg

        for g in groups:
            gov_m = mem_by_id.get(g.governing_id)
            if gov_m is None:
                continue
            b_min, t_min = evn_mins.get(g.member_type, (min_b_mm, min_t_mm))
            rep = MemberInput(
                group_id=g.group_code,
                member_name=f"#{g.governing_id}",
                member_type=g.member_type,
                section_name=gov_m.section_name,
                length_m=g.length_m,
                mu=max(mem_by_id[i].mu for i in g.member_ids),
                n_max_kn=g.n_max_kn,
                n_min_kn=g.n_min_kn,
                m_max_knm=g.m_tu_knm,
                m_min_knm=g.m_tu_knm,
                bolt_grade=bolt_grade,
                curve=curve,
            )
            best, _ = auto_select_section(
                rep,
                lib,
                allowed_series=("L", "HL"),
                max_hsud=max_hsud,
                min_b_mm=b_min,
                min_t_mm=t_min,
            )
            if best is not None:
                new_sec = best.section_name
                if any(mem_by_id[i].section_name != new_sec for i in g.member_ids):
                    for i in g.member_ids:
                        mem_by_id[i].section_name = new_sec
                    changed_groups += 1

        solve_tower_fem(model, lib, bolt_grade=bolt_grade, curve=curve)
        w_after = model.total_weight_kg
        logs.append(f"Vòng {it}: cập nhật {changed_groups} nhóm đồng dạng | KL: {w_before:,.0f} → {w_after:,.0f} kg")
        if changed_groups == 0:
            break

    groups, _ = build_symmetric_groups(model)
    return groups, logs
