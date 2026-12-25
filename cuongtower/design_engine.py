"""Lõi tính toán kiểm tra & chọn tiết diện thanh thép cột điện theo TCVN 5575:2024.

Đơn vị chuẩn nội bộ và hiển thị chính:
- Lực: kN (đơn vị phụ: kgf, 1 kN = 101.97162 kgf)
- Ứng suất: MPa = N/mm² (đơn vị phụ: kgf/cm², 1 MPa = 10.19716 kgf/cm²)
- Chiều dài thanh: m (và quy đổi cm khi tính độ mảnh L_tt / r_min)
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Dict, Iterable, List, Optional, Tuple

from .materials import (
    MPA_TO_KGF_CM2,
    get_bolt_grade,
    get_bolt_spec,
    get_steel_grade,
)
from .sections import Section, SectionLibrary

KN_TO_KGF = 101.97162129779283
KGF_TO_KN = 1.0 / KN_TO_KGF
KNM_TO_KGCM = 10197.162129779283  # 1 kN·m = 101.9716 kgf × 100 cm

# Giới hạn độ mảnh [λ_gh] mặc định theo loại thanh cột điện (TCVN 5575:2024 & thực hành D242-70new)
MEMBER_TYPE_SLENDERNESS: Dict[str, float] = {
    "Thanh chính": 120.0,
    "Thanh xà nén": 120.0,
    "Thanh xiên gối": 180.0,
    "Thanh xiên": 200.0,
    "Thanh xà kéo": 250.0,
    "Thanh giằng phụ": 250.0,
    "Thanh phụ": 350.0,
}

# Đường cong ổn định uốn dọc (TCVN 5575:2024 - Bảng 7)
BUCKLING_CURVES: Dict[str, Tuple[float, float]] = {
    "a": (0.03, 0.06),
    "b": (0.04, 0.09),
    "c": (0.04, 0.14),
}


def compute_phi_tcvn5575(
    slenderness: float,
    f_mpa: float,
    e_mpa: float = 206_000.0,
    curve: str = "b",
) -> float:
    """Tính hệ số uốn dọc φ theo TCVN 5575:2024 (nén đúng tâm).

    λ̄ = λ * sqrt(f / E)
    - Với λ̄ <= 0.6: φ = 1.0
    - Với 0.6 < λ̄ <= 4.0:
        δ = 9.87 * (1 - α + β * λ̄) + λ̄²
        φ = 0.5 * (δ - sqrt(δ² - 39.48 * λ̄²)) / λ̄²
    - Với λ̄ > 4.0:
        φ = 7.6 / λ̄²
    """
    if slenderness <= 0:
        return 1.0

    alpha, beta = BUCKLING_CURVES.get(curve, BUCKLING_CURVES["b"])
    lam_bar = slenderness * math.sqrt(f_mpa / e_mpa)

    if lam_bar <= 0.6:
        return 1.0

    if lam_bar > 4.0:
        phi = 7.6 / (lam_bar**2)
        return round(min(phi, 1.0), 4)

    delta = 9.87 * (1.0 - alpha + beta * lam_bar) + lam_bar**2
    disc = max(delta**2 - 39.48 * lam_bar**2, 0.0)
    phi = 0.5 * (delta - math.sqrt(disc)) / (lam_bar**2)

    # Giới hạn kiểm tra phía trên khi λ̄ lớn
    if lam_bar > 3.8:
        phi = min(phi, 7.6 / (lam_bar**2))

    return round(max(min(phi, 1.0), 0.001), 4)


@dataclass
class MemberInput:
    """Thông số đầu vào của 1 thanh (hoặc nhóm thanh) cần kiểm tra."""

    group_id: str
    member_name: str
    member_type: str                 # "Thanh chính", "Thanh xiên gối", "Thanh xà nén", ...
    section_name: str                # Ví dụ: "L65x5", "HL200x20"
    length_m: float                  # Chiều dài hình học L (m)
    mu: float = 1.0                  # Hệ số chiều dài tính toán μ (L_tt = μ * L)
    n_max_kn: float = 0.0            # Lực kéo lớn nhất (kN, >= 0)
    n_min_kn: float = 0.0            # Lực nén lớn nhất (kN, <= 0)
    th_max: str = "CB1"              # Tổ hợp tải gây kéo lớn nhất
    th_min: str = "CB5"              # Tổ hợp tải gây nén lớn nhất
    steel_grade_override: str = ""   # Để trống sẽ dùng mác mặc định của tiết diện
    gamma_c: float = 1.0             # Hệ số điều kiện làm việc γ_c
    bolt_grade: str = "5.6"          # Cấp bền bu lông
    curve: str = "b"                 # Đường cong ổn định ("a", "b", "c")
    slenderness_limit: Optional[float] = None
    m_max_knm: float = 0.0           # Mô-men uốn tương ứng N_max (kN·m)
    m_min_knm: float = 0.0           # Mô-men uốn tương ứng N_min (kN·m)


@dataclass
class MemberCheckResult:
    """Kết quả kiểm tra 1 thanh - đơn vị chính kN & MPa, phụ kgf & kgf/cm²."""

    group_id: str
    member_name: str
    member_type: str
    section_name: str
    series: str
    steel_grade: str
    area_cm2: float
    rmin_cm: float
    weight_kg: float
    length_m: float
    mu: float
    l_tt_cm: float
    lambda_tt: float
    lambda_limit: float
    phi: float
    f_mpa: float
    f_allow_mpa: float
    # Lực chính (kN)
    n_max_kn: float
    n_min_kn: float
    # Lực phụ (kgf)
    n_max_kgf: float
    n_min_kgf: float
    # Mô-men tương ứng chính (kN·m) & phụ (kg·cm)
    m_max_knm: float
    m_min_knm: float
    m_max_kgcm: float
    m_min_kgcm: float
    w_cm3: float
    # Ứng suất chính (MPa)
    sigma_max_mpa: float
    sigma_min_mpa: float
    # Ứng suất phụ (kgf/cm²)
    sigma_max_kgf_cm2: float
    sigma_min_kgf_cm2: float
    th_max: str
    th_min: str
    # Hệ số sử dụng
    hsud_stress: float
    hsud_slender: float
    hsud: float
    # Bu lông
    bolt_grade: str
    bolts_m16: int
    bolts_m20: int
    bolts_m24: int
    status: str       # "ĐẠT" hoặc "KHÔNG ĐẠT"
    note: str = ""

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def _required_bolts(force_kn: float, bolt_name: str, bolt_grade_code: str, steel_fu_mpa: float, t_mm: float) -> int:
    """Tính số lượng bu lông tối thiểu (1 mặt cắt) xét đồng thời chịu cắt và ép mặt."""
    abs_f = abs(force_kn)
    if abs_f <= 1e-6:
        return 1
    spec = get_bolt_spec(bolt_name)
    grade = get_bolt_grade(bolt_grade_code)
    n_vb = spec.shear_capacity_kn(grade, n_shear_planes=1, gamma_b=1.0)
    n_cb = spec.bearing_capacity_kn(steel_fu_mpa, sum_t_mm=t_mm, gamma_b=1.0)
    cap = min(n_vb, n_cb)
    return max(1, math.ceil(abs_f / cap))


def check_member(inp: MemberInput, lib: SectionLibrary) -> MemberCheckResult:
    """Kiểm tra 1 thanh thép góc đều cạnh theo TCVN 5575:2024."""
    sec: Section = lib.get(inp.section_name)
    grade_code = inp.steel_grade_override.strip().upper() or sec.steel_grade
    steel = get_steel_grade(grade_code)

    f_mpa = steel.f_mpa(sec.t_mm)
    fu_mpa = steel.fu_mpa(sec.t_mm)
    f_allow_mpa = f_mpa * inp.gamma_c

    l_tt_cm = inp.length_m * 100.0 * inp.mu
    lambda_tt = l_tt_cm / sec.rmin_cm
    lambda_limit = (
        inp.slenderness_limit
        if inp.slenderness_limit is not None
        else MEMBER_TYPE_SLENDERNESS.get(inp.member_type, 200.0)
    )

    phi = compute_phi_tcvn5575(lambda_tt, f_mpa=f_mpa, e_mpa=steel.e_mpa, curve=inp.curve)

    # Mô-men kháng uốn đàn hồi quanh trục song song cánh (cm³)
    y_max_cm = max(sec.b_mm / 10.0 - sec.z0_cm, sec.z0_cm, 0.1)
    w_cm3 = sec.ix_cm4 / y_max_cm

    # Quy đổi ứng suất:
    # - Lực dọc: N (kN) / A (cm²) * 10 = MPa
    # - Mô-men:  M (kN·m) / W (cm³) * 1000 = MPa
    sig_m_max = abs(inp.m_max_knm) * 1000.0 / w_cm3 if abs(inp.m_max_knm) > 1e-6 else 0.0
    sig_m_min = abs(inp.m_min_knm) * 1000.0 / w_cm3 if abs(inp.m_min_knm) > 1e-6 else 0.0
    sigma_max_mpa = ((inp.n_max_kn * 10.0 / sec.area_cm2) if inp.n_max_kn > 0 else 0.0) + sig_m_max
    sigma_min_mpa = ((inp.n_min_kn * 10.0 / (phi * sec.area_cm2)) if inp.n_min_kn < 0 else 0.0) - sig_m_min

    hsud_tens = abs(sigma_max_mpa) / f_allow_mpa if f_allow_mpa > 0 else 0.0
    hsud_comp = abs(sigma_min_mpa) / f_allow_mpa if f_allow_mpa > 0 else 0.0
    hsud_stress = max(hsud_tens, hsud_comp)
    hsud_slender = lambda_tt / lambda_limit if lambda_limit > 0 else 0.0
    hsud = hsud_stress

    gov_force_kn = max(abs(inp.n_max_kn), abs(inp.n_min_kn))
    b16 = _required_bolts(gov_force_kn, "M16", inp.bolt_grade, fu_mpa, sec.t_mm)
    b20 = _required_bolts(gov_force_kn, "M20", inp.bolt_grade, fu_mpa, sec.t_mm)
    b24 = _required_bolts(gov_force_kn, "M24", inp.bolt_grade, fu_mpa, sec.t_mm)

    reasons: List[str] = []
    if hsud_stress > 1.0:
        reasons.append(f"Quá ứng suất (HSUD={hsud_stress:.3f})")
    if hsud_slender > 1.0:
        reasons.append(f"Quá độ mảnh ({lambda_tt:.1f}>{lambda_limit:.0f})")

    status = "ĐẠT" if not reasons else "KHÔNG ĐẠT"
    weight_kg = sec.weight_kg_m * inp.length_m

    return MemberCheckResult(
        group_id=inp.group_id,
        member_name=inp.member_name,
        member_type=inp.member_type,
        section_name=sec.name,
        series=sec.series,
        steel_grade=grade_code,
        area_cm2=round(sec.area_cm2, 2),
        rmin_cm=round(sec.rmin_cm, 2),
        weight_kg=round(weight_kg, 2),
        length_m=round(inp.length_m, 3),
        mu=round(inp.mu, 2),
        l_tt_cm=round(l_tt_cm, 2),
        lambda_tt=round(lambda_tt, 2),
        lambda_limit=round(lambda_limit, 0),
        phi=round(phi, 3),
        f_mpa=round(f_mpa, 1),
        f_allow_mpa=round(f_allow_mpa, 1),
        n_max_kn=round(inp.n_max_kn, 2),
        n_min_kn=round(inp.n_min_kn, 2),
        n_max_kgf=round(inp.n_max_kn * KN_TO_KGF, 0),
        n_min_kgf=round(inp.n_min_kn * KN_TO_KGF, 0),
        m_max_knm=round(inp.m_max_knm, 3),
        m_min_knm=round(inp.m_min_knm, 3),
        m_max_kgcm=round(inp.m_max_knm * KNM_TO_KGCM, 0),
        m_min_kgcm=round(inp.m_min_knm * KNM_TO_KGCM, 0),
        w_cm3=round(w_cm3, 2),
        sigma_max_mpa=round(sigma_max_mpa, 2),
        sigma_min_mpa=round(sigma_min_mpa, 2),
        sigma_max_kgf_cm2=round(sigma_max_mpa * MPA_TO_KGF_CM2, 1),
        sigma_min_kgf_cm2=round(sigma_min_mpa * MPA_TO_KGF_CM2, 1),
        th_max=inp.th_max,
        th_min=inp.th_min,
        hsud_stress=round(hsud_stress, 3),
        hsud_slender=round(hsud_slender, 3),
        hsud=round(hsud, 3),
        bolt_grade=inp.bolt_grade,
        bolts_m16=b16,
        bolts_m20=b20,
        bolts_m24=b24,
        status=status,
        note="; ".join(reasons) if reasons else "OK",
    )


def auto_select_section(
    inp: MemberInput,
    lib: SectionLibrary,
    allowed_series: Tuple[str, ...] = ("L", "HL"),
    max_hsud: float = 0.98,
    min_b_mm: float = 0.0,
    min_t_mm: float = 0.0,
) -> Tuple[Optional[MemberCheckResult], List[MemberCheckResult]]:
    """Tự động chọn tiết diện nhẹ nhất (L hoặc HL) đạt cả độ bền, độ mảnh và kích thước tối thiểu."""
    candidates: List[MemberCheckResult] = []
    for ser in allowed_series:
        for sec in lib.all(series=ser):
            if sec.b_mm < min_b_mm or sec.t_mm < min_t_mm:
                continue
            trial = MemberInput(
                group_id=inp.group_id,
                member_name=inp.member_name,
                member_type=inp.member_type,
                section_name=sec.name,
                length_m=inp.length_m,
                mu=inp.mu,
                n_max_kn=inp.n_max_kn,
                n_min_kn=inp.n_min_kn,
                th_max=inp.th_max,
                th_min=inp.th_min,
                steel_grade_override="",
                gamma_c=inp.gamma_c,
                bolt_grade=inp.bolt_grade,
                curve=inp.curve,
                slenderness_limit=inp.slenderness_limit,
            )
            res = check_member(trial, lib)
            if res.status == "ĐẠT" and res.hsud_stress <= max_hsud:
                candidates.append(res)

    candidates.sort(key=lambda r: (r.weight_kg, r.hsud_stress))
    best = candidates[0] if candidates else None
    return best, candidates[:5]


def check_batch(items: Iterable[MemberInput], lib: SectionLibrary) -> List[MemberCheckResult]:
    return [check_member(item, lib) for item in items]


def get_sample_d242_members() -> List[MemberInput]:
    """Bộ dữ liệu mẫu lấy từ báo cáo D242-70new (đã quy đổi chuẩn sang đơn vị kN)."""
    return [
        MemberInput("1", "1", "Thanh chính", "L70x5", 1.92, 1.00, 14.0, -21.5, "CB5", "CB5"),
        MemberInput("2", "2", "Thanh xiên gối", "L65x5", 2.33, 1.00, 9.7, -14.8, "CB5", "CB12"),
        MemberInput("3", "5", "Thanh xiên", "L50x4", 2.39, 0.78, 3.3, -12.6, "CB5", "CB10"),
        MemberInput("4", "13", "Thanh phụ", "L45x4", 1.90, 0.85, 0.8, -0.7, "CB5", "CB12"),
        MemberInput("6", "33", "Thanh chính", "HL200x25", 1.96, 1.00, 1400.0, -2030.0, "CB5", "CB5"),
        MemberInput("9", "126", "Thanh xiên", "L65x5", 2.37, 0.75, 1.9, -6.5, "CB5", "CB10"),
        MemberInput("20", "129", "Thanh chính", "HL200x25", 1.44, 1.00, 1398.0, -1967.0, "CB5", "CB5"),
        MemberInput("25", "169", "Thanh chính", "HL200x25", 1.41, 1.00, 1402.0, -2016.0, "CB5", "CB5"),
        MemberInput("46", "301", "Thanh chính", "HL200x25", 1.40, 1.00, 1409.0, -1820.0, "CB5", "CB5"),
        MemberInput("166", "1031", "Thanh chính", "HL200x20", 1.52, 1.00, 1377.0, -1761.0, "CB5", "CB5"),
        MemberInput("158", "1014", "Thanh xà kéo", "L65x5", 1.69, 0.95, 74.6, 0.0, "CB9", "CB9"),
        MemberInput("149", "997", "Thanh xà nén", "L90x6", 1.56, 0.90, 27.7, -85.7, "CB10", "CB9"),
    ]
