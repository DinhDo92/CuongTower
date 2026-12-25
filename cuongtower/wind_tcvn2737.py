"""Module tính toán tải trọng gió theo TCVN 2737:2023 cho cột thép đường dây 110kV–220kV.

Tham chiếu:
- TCVN 2737:2023 (Mục 10 - Tải trọng gió, Bảng 7 - Vùng gió, Bảng 8 - Hệ số k(z_e))
- Áp lực gió cơ bản W_0 (kPa = kN/m²), 3 giây, chu kỳ lặp 20 năm.
- Công thức k(z_e) = 2.01 * (z_e / z_g)^(2 / α), với z_e = max(z, z_min).
- Lưu ý: Khi áp dụng cho dự án chính thức, kỹ sư cần đối chiếu đúng quận/huyện theo QCVN 02:2022/BXD.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple


# Bảng áp lực gió cơ bản W_0 (kPa) và vận tốc gió 3s chu kỳ 20 năm theo Vùng gió TCVN 2737:2023
WIND_ZONES: Dict[str, Dict[str, object]] = {
    "I": {"w0_kpa": 0.65, "v3s_ms": 27.6, "note": "Vùng I — Nội địa, cao nguyên, miền núi ít bão"},
    "II": {"w0_kpa": 0.95, "v3s_ms": 33.5, "note": "Vùng II — Đồng bằng, trung du, đô thị phổ biến"},
    "III": {"w0_kpa": 1.25, "v3s_ms": 38.4, "note": "Vùng III — Ven biển, vùng ảnh hưởng bão mạnh"},
    "IV": {"w0_kpa": 1.55, "v3s_ms": 42.8, "note": "Vùng IV — Ven biển bão rất mạnh"},
    "V": {"w0_kpa": 1.85, "v3s_ms": 46.8, "note": "Vùng V — Hải đảo, vùng gió cực mạnh"},
}

# Thông số dạng địa hình A / B / C theo TCVN 2737:2023 (Bảng 8)
TERRAIN_PARAMS: Dict[str, Dict[str, object]] = {
    "A": {
        "zg_m": 213.36,
        "alpha": 11.5,
        "zmin_m": 2.13,
        "desc": "A — Trống trải, bờ biển, hồ lớn, đảo",
    },
    "B": {
        "zg_m": 274.32,
        "alpha": 9.5,
        "zmin_m": 4.57,
        "desc": "B — Tương đối trống trải, đồng ruộng, ngoại ô (phổ biến tuyến ĐD)",
    },
    "C": {
        "zg_m": 365.76,
        "alpha": 7.0,
        "zmin_m": 9.14,
        "desc": "C — Bị che chắn mạnh, đô thị dày đặc",
    },
}

# Danh mục ĐẦY ĐỦ 63 tỉnh / thành phố Việt Nam (ánh xạ sang Vùng gió đại diện theo QCVN 02:2022/BXD & TCVN 2737:2023).
# Ghi chú: Một số tỉnh ven biển / miền núi có nhiều vùng gió theo quận/huyện; khi lập hồ sơ chính thức,
# kỹ sư cần đối chiếu chi tiết danh mục huyện/xã trong Phụ lục QCVN 02:2022/BXD.
LOCATION_PRESETS: Dict[str, Tuple[str, str, str]] = {
    "An Giang": ("II", "B", "QCVN 02:2022 — Vùng II (đa số huyện)"),
    "Bà Rịa - Vũng Tàu": ("II", "A", "QCVN 02:2022 — Vùng II (địa hình ven biển A; kiểm tra Côn Đảo nếu có)"),
    "Bạc Liêu": ("II", "A", "QCVN 02:2022 — Vùng II (ven biển trống trải)"),
    "Bắc Giang": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Bắc Kạn": ("I", "B", "QCVN 02:2022 — Vùng I (miền núi)"),
    "Bắc Ninh": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Bến Tre": ("II", "A", "QCVN 02:2022 — Vùng II (ven biển)"),
    "Bình Dương": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Bình Định": ("III", "B", "QCVN 02:2022 — Vùng III (kiểm tra huyện nội địa II)"),
    "Bình Phước": ("I", "B", "QCVN 02:2022 — Vùng I"),
    "Bình Thuận": ("II", "A", "QCVN 02:2022 — Vùng II (kiểm tra huyện đảo Phú Quý)"),
    "Cà Mau": ("II", "A", "QCVN 02:2022 — Vùng II (ven biển trống trải)"),
    "Cao Bằng": ("I", "B", "QCVN 02:2022 — Vùng I (miền núi)"),
    "Cần Thơ": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Đà Nẵng": ("III", "B", "QCVN 02:2022 — Vùng III (kiểm tra Hoàng Sa vùng IV–V)"),
    "Đắk Lắk": ("I", "B", "QCVN 02:2022 — Vùng I (Tây Nguyên)"),
    "Đắk Nông": ("I", "B", "QCVN 02:2022 — Vùng I (Tây Nguyên)"),
    "Điện Biên": ("I", "B", "QCVN 02:2022 — Vùng I (miền núi)"),
    "Đồng Nai": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Đồng Tháp": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Gia Lai": ("I", "B", "QCVN 02:2022 — Vùng I (Tây Nguyên)"),
    "Hà Giang": ("I", "B", "QCVN 02:2022 — Vùng I (miền núi)"),
    "Hà Nam": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Hà Nội": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Hà Tĩnh": ("IV", "B", "QCVN 02:2022 — Vùng IV (kiểm tra huyện miền núi III)"),
    "Hải Dương": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Hải Phòng": ("III", "B", "QCVN 02:2022 — Vùng III (kiểm tra Bạch Long Vĩ vùng V)"),
    "Hậu Giang": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Hòa Bình": ("I", "B", "QCVN 02:2022 — Vùng I (kiểm tra vùng giáp đồng bằng II)"),
    "Hưng Yên": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Khánh Hòa": ("III", "B", "QCVN 02:2022 — Vùng III (kiểm tra Trường Sa vùng V)"),
    "Kiên Giang": ("II", "A", "QCVN 02:2022 — Vùng II (kiểm tra đảo Phú Quốc)"),
    "Kon Tum": ("I", "B", "QCVN 02:2022 — Vùng I (Tây Nguyên)"),
    "Lai Châu": ("I", "B", "QCVN 02:2022 — Vùng I (miền núi)"),
    "Lâm Đồng": ("I", "B", "QCVN 02:2022 — Vùng I (Tây Nguyên)"),
    "Lạng Sơn": ("II", "B", "QCVN 02:2022 — Vùng II (kiểm tra huyện vùng I)"),
    "Lào Cai": ("I", "B", "QCVN 02:2022 — Vùng I (miền núi)"),
    "Long An": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Nam Định": ("IV", "A", "QCVN 02:2022 — Vùng IV (huyện ven biển; nội địa III)"),
    "Nghệ An": ("III", "B", "QCVN 02:2022 — Vùng III (ven biển có thể IV)"),
    "Ninh Bình": ("III", "B", "QCVN 02:2022 — Vùng III (kiểm tra huyện II)"),
    "Ninh Thuận": ("II", "A", "QCVN 02:2022 — Vùng II (ven biển)"),
    "Phú Thọ": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Phú Yên": ("III", "B", "QCVN 02:2022 — Vùng III"),
    "Quảng Bình": ("IV", "B", "QCVN 02:2022 — Vùng IV (miền núi III)"),
    "Quảng Nam": ("III", "B", "QCVN 02:2022 — Vùng III (miền núi II)"),
    "Quảng Ngãi": ("III", "B", "QCVN 02:2022 — Vùng III (kiểm tra Lý Sơn IV)"),
    "Quảng Ninh": ("IV", "A", "QCVN 02:2022 — Vùng IV (kiểm tra Cô Tô vùng V)"),
    "Quảng Trị": ("III", "B", "QCVN 02:2022 — Vùng III (kiểm tra Cồn Cỏ IV)"),
    "Sóc Trăng": ("II", "A", "QCVN 02:2022 — Vùng II (ven biển)"),
    "Sơn La": ("I", "B", "QCVN 02:2022 — Vùng I (miền núi)"),
    "Tây Ninh": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Thái Bình": ("IV", "A", "QCVN 02:2022 — Vùng IV (ven biển; nội địa III)"),
    "Thái Nguyên": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Thanh Hóa": ("III", "B", "QCVN 02:2022 — Vùng III (miền núi II / ven biển IV)"),
    "Thừa Thiên Huế": ("III", "B", "QCVN 02:2022 — Vùng III"),
    "Tiền Giang": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "TP. Hồ Chí Minh": ("II", "B", "QCVN 02:2022 — Vùng II (nội thành có thể xét địa hình C)"),
    "Trà Vinh": ("II", "A", "QCVN 02:2022 — Vùng II (ven biển)"),
    "Tuyên Quang": ("I", "B", "QCVN 02:2022 — Vùng I"),
    "Vĩnh Long": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Vĩnh Phúc": ("II", "B", "QCVN 02:2022 — Vùng II"),
    "Yên Bái": ("I", "B", "QCVN 02:2022 — Vùng I"),
    "Tự chọn vùng gió": ("II", "B", "Nhập thủ công vùng gió & địa hình"),
}


@dataclass
class WindSpec2737:
    """Thông số tính toán gió theo TCVN 2737:2023."""

    location: str = "TP. Hồ Chí Minh"
    zone: str = "II"
    terrain: str = "B"
    w0_kpa: float = 0.95
    gamma_f: float = 2.1       # Hệ số độ tin cậy tải trọng gió (20 năm → TTGH cường độ)
    gf: float = 0.85           # Hệ số hiệu ứng giật G_f (kết cấu cứng/tháp thép)
    c_body: float = 2.6        # Hệ số khí động tổng thể 2 mặt giàn thép (đón + khuất)
    solidity_ratio: float = 0.28  # Độ đặc Ai / Ac thân cột
    # Thông số tính gió lên dây dẫn & dây chống sét
    wind_span_m: float = 350.0
    d_gw_mm: float = 11.4      # Dây chống sét / OPGW ~11–14mm
    d_phase_mm: float = 21.6   # Dây ACSR 240/32 ~21.6mm (110kV/220kV)
    n_bundle_phase: int = 1    # 1 dây/pha (110kV) hoặc 2 dây/pha (220kV)
    c_wire: float = 1.1        # Hệ số khí động dây dẫn (1.0–1.2)
    alpha_sp: float = 0.75     # Hệ số không đều dọc khoảng cột (IEC/TCVN)


def k_ze_tcvn2737(z_m: float, terrain: str = "B") -> float:
    """Hệ số k(z_e) kể đến sự thay đổi áp lực gió theo độ cao & dạng địa hình (TCVN 2737:2023)."""
    p = TERRAIN_PARAMS.get(terrain.upper(), TERRAIN_PARAMS["B"])
    ze = max(float(z_m), float(p["zmin_m"]))
    zg = float(p["zg_m"])
    alpha = float(p["alpha"])
    return 2.01 * (ze / zg) ** (2.0 / alpha)


def wind_pressure_kn_m2(z_m: float, spec: WindSpec2737) -> float:
    """Áp lực gió tính toán tại độ cao z (kPa = kN/m²): W_tt = γ_f * W_0 * k(z_e) * G_f."""
    return spec.gamma_f * spec.w0_kpa * k_ze_tcvn2737(z_m, spec.terrain) * spec.gf


def compute_wire_wind_kn(z_m: float, diameter_mm: float, n_bundle: int, spec: WindSpec2737) -> float:
    """Lực gió tính toán lên 1 dây dẫn / dây chống sét tại độ cao z (kN)."""
    w_tt = wind_pressure_kn_m2(z_m, spec)
    d_m = diameter_mm / 1000.0
    area_m2 = d_m * spec.wind_span_m * n_bundle
    return w_tt * spec.c_wire * spec.alpha_sp * area_m2
