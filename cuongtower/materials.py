"""Thư viện vật liệu thép kết cấu và bu lông theo TCVN 5575:2024.

Đơn vị chuẩn trong nội bộ module:
- Ứng suất / cường độ: MPa (N/mm²) và quy đổi kèm kgf/cm² (1 MPa ≈ 10.19716 kgf/cm²).
- Chiều dài / đường kính: mm.
- Diện tích: cm² (và mm² khi tính chi tiết bu lông).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

MPA_TO_KGF_CM2 = 10.197162129779283
KGF_CM2_TO_MPA = 1.0 / MPA_TO_KGF_CM2


@dataclass(frozen=True)
class ThicknessBand:
    """Khoảng chiều dày áp dụng cho cường độ thiết kế (mm)."""

    t_max_mm: float
    fy_mpa: float   # Giới hạn chảy tiêu chuẩn f_y
    fu_mpa: float   # Giới hạn bền kéo đứt tiêu chuẩn f_u
    f_mpa: float    # Cường độ tính toán chịu kéo, nén, uốn f = f_y / gamma_M


@dataclass(frozen=True)
class SteelGrade:
    """Thông số mác thép kết cấu."""

    code: str
    standard: str
    description: str
    prefix: str                 # 'L' (thép thường) hoặc 'HL' (thép cường độ cao)
    e_mpa: float = 206_000.0    # Mô đun đàn hồi E (MPa)
    g_mpa: float = 79_000.0     # Mô đun trượt G (MPa)
    density_kg_m3: float = 7850.0
    bands: tuple[ThicknessBand, ...] = ()

    def get_band(self, t_mm: float) -> ThicknessBand:
        for band in self.bands:
            if t_mm <= band.t_max_mm:
                return band
        return self.bands[-1]

    def f_mpa(self, t_mm: float) -> float:
        return self.get_band(t_mm).f_mpa

    def fy_mpa(self, t_mm: float) -> float:
        return self.get_band(t_mm).fy_mpa

    def fu_mpa(self, t_mm: float) -> float:
        return self.get_band(t_mm).fu_mpa

    def f_kgf_cm2(self, t_mm: float) -> float:
        return self.f_mpa(t_mm) * MPA_TO_KGF_CM2


@dataclass(frozen=True)
class BoltGrade:
    """Thông số cấp bền bu lông theo TCVN 5575:2024 (Bảng 5 / Bảng 42)."""

    code: str
    fub_mpa: float    # Cường độ kéo đứt tiêu chuẩn
    fvb_mpa: float    # Cường độ tính toán chịu cắt
    ftb_mpa: float    # Cường độ tính toán chịu kéo


@dataclass(frozen=True)
class BoltSpec:
    """Đặc trưng hình học bu lông thường (M16, M20, M24, M27, M30)."""

    name: str
    diameter_mm: float        # d (đường kính thân)
    hole_diameter_mm: float   # d_l (đường kính lỗ tiêu chuẩn)
    area_mm2: float           # A = pi * d^2 / 4 (diện tích thân chịu cắt)
    net_area_mm2: float       # A_bn (diện tích tiết diện thực chịu kéo)
    min_edge_dist_mm: float   # Khoảng cách mép tối thiểu gợi ý
    min_pitch_mm: float       # Bước bu lông tối thiểu gợi ý

    def shear_capacity_kn(self, grade: BoltGrade, n_shear_planes: int = 1, gamma_b: float = 1.0) -> float:
        """Khả năng chịu cắt 1 bu lông (kN): N_vb = f_vb * gamma_b * A * n_v."""
        return grade.fvb_mpa * gamma_b * self.area_mm2 * n_shear_planes / 1000.0

    def bearing_capacity_kn(
        self,
        steel_fu_mpa: float,
        sum_t_mm: float,
        gamma_b: float = 1.0,
    ) -> float:
        """Khả năng chịu ép mặt gần đúng (kN): N_cb = f_cb * gamma_b * d * sum_t.

        Lưu ý: Theo TCVN 5575:2024, f_cb được xác định từ cường độ tính toán f_u / gamma_M
        và phụ thuộc loại liên kết (cấp chính xác). Giá trị này là hàm tính nhanh cơ bản;
        module thiết kế liên kết sẽ cho phép truyền f_cb chi tiết.
        """
        f_cb = 1.35 * steel_fu_mpa  # xấp xỉ bảo thủ cho bu lông thường, f_cb ~ 1.35 * f_u (tham khảo)
        return f_cb * gamma_b * self.diameter_mm * sum_t_mm / 1000.0


# --- MÁC THÉP PHỔ BIẾN CHO CỘT ĐIỆN 110kV - 220kV ---
# Ghi chú: Giá trị f = fy / gamma_M (gamma_M = 1.05 theo TCVN 5575:2024 cho thép cán nóng thông thường).
# Người thiết kế cần kiểm tra lại chứng chỉ thép (CO/CQ) và bảng vật liệu dự án trước khi xuất hồ sơ chính thức.

STEEL_GRADES: Dict[str, SteelGrade] = {
    "SS400": SteelGrade(
        code="SS400",
        standard="JIS G3101 / TCVN 5575:2024",
        description="Thép cacbon thông thường (tương đương CT3 / Q235) - dùng cho thanh thép L",
        prefix="L",
        e_mpa=206_000.0,
        bands=(
            ThicknessBand(t_max_mm=16.0, fy_mpa=245.0, fu_mpa=400.0, f_mpa=233.3),
            ThicknessBand(t_max_mm=40.0, fy_mpa=235.0, fu_mpa=400.0, f_mpa=223.8),
        ),
    ),
    "CCT38": SteelGrade(
        code="CCT38",
        standard="TCVN 1654 / TCVN 5575:2024",
        description="Thép kết cấu thường Việt Nam CCT38 - dùng cho thanh thép L",
        prefix="L",
        e_mpa=206_000.0,
        bands=(
            ThicknessBand(t_max_mm=20.0, fy_mpa=245.0, fu_mpa=380.0, f_mpa=233.3),
            ThicknessBand(t_max_mm=40.0, fy_mpa=235.0, fu_mpa=380.0, f_mpa=223.8),
        ),
    ),
    "Q235B": SteelGrade(
        code="Q235B",
        standard="GB/T 700 / TCVN 5575:2024",
        description="Thép thường Q235B - dùng cho thanh thép L",
        prefix="L",
        e_mpa=206_000.0,
        bands=(
            ThicknessBand(t_max_mm=16.0, fy_mpa=235.0, fu_mpa=370.0, f_mpa=223.8),
            ThicknessBand(t_max_mm=40.0, fy_mpa=225.0, fu_mpa=370.0, f_mpa=214.3),
        ),
    ),
    "S235": SteelGrade(
        code="S235",
        standard="EN 10025 / TCVN 5575:2024",
        description="Thép thường S235 - dùng cho thanh thép L",
        prefix="L",
        e_mpa=206_000.0,
        bands=(
            ThicknessBand(t_max_mm=16.0, fy_mpa=235.0, fu_mpa=360.0, f_mpa=223.8),
            ThicknessBand(t_max_mm=40.0, fy_mpa=225.0, fu_mpa=360.0, f_mpa=214.3),
        ),
    ),
    "Q345B": SteelGrade(
        code="Q345B",
        standard="GB/T 1591 / TCVN 5575:2024",
        description="Thép hợp kim thấp cường độ cao Q345B (tương đương S355 / Q355B) - dùng cho thanh thép HL",
        prefix="HL",
        e_mpa=206_000.0,
        bands=(
            ThicknessBand(t_max_mm=16.0, fy_mpa=345.0, fu_mpa=470.0, f_mpa=328.6),
            ThicknessBand(t_max_mm=35.0, fy_mpa=325.0, fu_mpa=470.0, f_mpa=309.5),
            ThicknessBand(t_max_mm=50.0, fy_mpa=315.0, fu_mpa=470.0, f_mpa=300.0),
        ),
    ),
    "Q355B": SteelGrade(
        code="Q355B",
        standard="GB/T 1591-2018 / TCVN 5575:2024",
        description="Thép hợp kim thấp cường độ cao Q355B - dùng cho thanh thép HL",
        prefix="HL",
        e_mpa=206_000.0,
        bands=(
            ThicknessBand(t_max_mm=16.0, fy_mpa=355.0, fu_mpa=470.0, f_mpa=338.1),
            ThicknessBand(t_max_mm=40.0, fy_mpa=345.0, fu_mpa=470.0, f_mpa=328.6),
        ),
    ),
    "S355": SteelGrade(
        code="S355",
        standard="EN 10025 / TCVN 5575:2024",
        description="Thép cường độ cao S355 - dùng cho thanh thép HL",
        prefix="HL",
        e_mpa=206_000.0,
        bands=(
            ThicknessBand(t_max_mm=16.0, fy_mpa=355.0, fu_mpa=490.0, f_mpa=338.1),
            ThicknessBand(t_max_mm=40.0, fy_mpa=345.0, fu_mpa=490.0, f_mpa=328.6),
        ),
    ),
    "SS540": SteelGrade(
        code="SS540",
        standard="JIS G3101 / TCVN 5575:2024",
        description="Thép cường độ cao SS540 - dùng cho thanh thép HL",
        prefix="HL",
        e_mpa=206_000.0,
        bands=(
            ThicknessBand(t_max_mm=16.0, fy_mpa=400.0, fu_mpa=540.0, f_mpa=381.0),
            ThicknessBand(t_max_mm=40.0, fy_mpa=390.0, fu_mpa=540.0, f_mpa=371.4),
        ),
    ),
    "Q420B": SteelGrade(
        code="Q420B",
        standard="GB/T 1591 / TCVN 5575:2024",
        description="Thép siêu cường độ cao Q420B (thanh chính cột 220kV/500kV tải lớn) - dùng cho thanh HL",
        prefix="HL",
        e_mpa=206_000.0,
        bands=(
            ThicknessBand(t_max_mm=16.0, fy_mpa=420.0, fu_mpa=520.0, f_mpa=400.0),
            ThicknessBand(t_max_mm=35.0, fy_mpa=400.0, fu_mpa=520.0, f_mpa=381.0),
        ),
    ),
}


# --- CẤP BỀN BU LÔNG PHỔ BIẾN (TCVN 5575:2024) ---
BOLT_GRADES: Dict[str, BoltGrade] = {
    "4.6": BoltGrade(code="4.6", fub_mpa=400.0, fvb_mpa=150.0, ftb_mpa=170.0),
    "4.8": BoltGrade(code="4.8", fub_mpa=400.0, fvb_mpa=160.0, ftb_mpa=170.0),
    "5.6": BoltGrade(code="5.6", fub_mpa=500.0, fvb_mpa=210.0, ftb_mpa=210.0),
    "5.8": BoltGrade(code="5.8", fub_mpa=500.0, fvb_mpa=200.0, ftb_mpa=210.0),
    "6.6": BoltGrade(code="6.6", fub_mpa=600.0, fvb_mpa=250.0, ftb_mpa=250.0),
    "8.8": BoltGrade(code="8.8", fub_mpa=800.0, fvb_mpa=320.0, ftb_mpa=400.0),
    "10.9": BoltGrade(code="10.9", fub_mpa=1000.0, fvb_mpa=400.0, ftb_mpa=500.0),
}


# --- KÍCH THƯỚC BU LÔNG TIÊU CHUẨN ---
BOLT_SPECS: Dict[str, BoltSpec] = {
    "M12": BoltSpec("M12", 12.0, 13.5, 113.1, 84.3, 20.0, 35.0),
    "M16": BoltSpec("M16", 16.0, 17.5, 201.1, 156.7, 25.0, 45.0),
    "M20": BoltSpec("M20", 20.0, 21.5, 314.2, 244.8, 30.0, 55.0),
    "M24": BoltSpec("M24", 24.0, 26.0, 452.4, 352.5, 40.0, 65.0),
    "M27": BoltSpec("M27", 27.0, 29.0, 572.6, 459.4, 45.0, 75.0),
    "M30": BoltSpec("M30", 30.0, 32.0, 706.9, 560.6, 50.0, 85.0),
}


def get_steel_grade(code: str) -> SteelGrade:
    key = code.strip().upper()
    if key not in STEEL_GRADES:
        available = ", ".join(STEEL_GRADES.keys())
        raise KeyError(f"Không tìm thấy mác thép '{code}'. Có sẵn: {available}")
    return STEEL_GRADES[key]


def get_bolt_grade(code: str) -> BoltGrade:
    key = code.strip()
    if key not in BOLT_GRADES:
        available = ", ".join(BOLT_GRADES.keys())
        raise KeyError(f"Không tìm thấy cấp bu lông '{code}'. Có sẵn: {available}")
    return BOLT_GRADES[key]


def get_bolt_spec(name: str) -> BoltSpec:
    key = name.strip().upper()
    if key not in BOLT_SPECS:
        available = ", ".join(BOLT_SPECS.keys())
        raise KeyError(f"Không tìm thấy bu lông '{name}'. Có sẵn: {available}")
    return BOLT_SPECS[key]
