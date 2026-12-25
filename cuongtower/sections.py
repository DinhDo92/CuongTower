"""Thư viện tiết diện thép góc đều cạnh (L và HL) cho cột thép điện 110kV - 220kV.

Quy ước trong CuongTower (đồng bộ với báo cáo mẫu D242-70new / SGE TOWER):
- Tiền tố `L`:  Thép góc đều cạnh thép thường (mặc định SS400 / Q235B / CCT38).
- Tiền tố `HL`: Thép góc đều cạnh thép cường độ cao (mặc định Q345B / S355 / SS540).
- Công thức đặc trưng hình học mặc định dùng biên dạng góc vuông lý thuyết (không trừ góc lượn),
  trùng khớp hoàn toàn với diện tích A và bán kính quán tính r_min trong bảng kiểm tra mẫu:
    A   = t * (2b - t)
    w_m = A * 7850 kg/m³
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple


def compute_equal_angle_properties(b_mm: float, t_mm: float) -> Dict[str, float]:
    """Tính đặc trưng hình học chính xác cho thép góc đều cạnh góc vuông (b x b x t).

    Trả về đơn vị thực hành thiết kế kết cấu thép:
    - area_cm2: Diện tích A (cm²)
    - weight_kg_m: Khối lượng đơn vị (kg/m)
    - z0_cm: Khoảng cách từ mép ngoài cánh đến trọng tâm (cm)
    - ix_cm4: Mô men quán tính quanh trục song song cánh I_x = I_y (cm⁴)
    - ixy_cm4: Mô men quán tính ly tâm I_xy (cm⁴)
    - imax_cm4: Mô men quán tính chính cực đại I_max (cm⁴)
    - imin_cm4: Mô men quán tính chính cực tiểu I_min (cm⁴)
    - rx_cm: Bán kính quán tính r_x = r_y (cm)
    - rmax_cm: Bán kính quán tính cực đại r_max (cm)
    - rmin_cm: Bán kính quán tính cực tiểu r_min (cm)
    """
    if b_mm <= 0 or t_mm <= 0 or t_mm >= b_mm:
        raise ValueError(f"Kích thước không hợp lệ: b={b_mm} mm, t={t_mm} mm")

    b = b_mm / 10.0  # cm
    t = t_mm / 10.0  # cm

    # Chia tiết diện chữ L thành 2 hình chữ nhật:
    # HCN 1 (cánh nằm ngang): b x t
    # HCN 2 (cánh đứng phía trên): t x (b - t)
    a1 = b * t
    x1, y1 = b / 2.0, t / 2.0

    a2 = t * (b - t)
    x2, y2 = t / 2.0, t + (b - t) / 2.0

    area = a1 + a2
    z0 = (a1 * x1 + a2 * x2) / area  # = y0 vì đối xứng

    # Mô men quán tính quanh trục trọng tâm song song cánh (x, y)
    ix1 = (b * t**3) / 12.0 + a1 * (y1 - z0) ** 2
    ix2 = (t * (b - t) ** 3) / 12.0 + a2 * (y2 - z0) ** 2
    ix = ix1 + ix2

    # Mô men quán tính ly tâm quanh trục trọng tâm (hệ tọa độ x phải, y lên)
    ixy1 = a1 * (x1 - z0) * (y1 - z0)
    ixy2 = a2 * (x2 - z0) * (y2 - z0)
    ixy = ixy1 + ixy2  # âm khi góc nằm góc phần tư thứ I (mở lên-phải)

    # Đối với tiết diện đều cạnh (I_x == I_y):
    # I_max = I_x + |I_xy|, I_min = I_x - |I_xy|
    imax = ix + abs(ixy)
    imin = ix - abs(ixy)

    rx = math.sqrt(ix / area)
    rmax = math.sqrt(imax / area)
    rmin = math.sqrt(imin / area)

    # Khối lượng thép (kg/m): 7850 kg/m³ = 0.785 kg/(cm²·m)
    weight_kg_m = area * 0.785

    return {
        "area_cm2": round(area, 4),
        "weight_kg_m": round(weight_kg_m, 4),
        "z0_cm": round(z0, 4),
        "ix_cm4": round(ix, 4),
        "ixy_cm4": round(ixy, 4),
        "imax_cm4": round(imax, 4),
        "imin_cm4": round(imin, 4),
        "rx_cm": round(rx, 4),
        "rmax_cm": round(rmax, 4),
        "rmin_cm": round(rmin, 4),
    }


@dataclass(frozen=True)
class Section:
    """Bản ghi 1 tiết diện thép góc đều cạnh."""

    name: str              # Ví dụ: "L65x5", "HL200x25"
    series: str            # "L" (thép thường) hoặc "HL" (thép cường độ cao)
    steel_grade: str       # Mặc định: "SS400" cho L, "Q345B" cho HL
    b_mm: float            # Bề rộng cánh (mm)
    t_mm: float            # Chiều dày cánh (mm)
    area_cm2: float        # Diện tích A (cm²)
    weight_kg_m: float     # Khối lượng đơn vị (kg/m)
    z0_cm: float           # Trọng tâm z0 = y0 (cm)
    ix_cm4: float          # I_x = I_y (cm⁴)
    ixy_cm4: float         # I_xy (cm⁴)
    imax_cm4: float        # I_max (cm⁴)
    imin_cm4: float        # I_min (cm⁴)
    rx_cm: float           # r_x = r_y (cm)
    rmax_cm: float         # r_max (cm)
    rmin_cm: float         # r_min (cm)
    note: str = ""

    @classmethod
    def from_angle(
        cls,
        series: str,
        b_mm: float,
        t_mm: float,
        steel_grade: Optional[str] = None,
        note: str = "",
    ) -> "Section":
        s = series.strip().upper()
        if s not in ("L", "HL"):
            raise ValueError(f"Series phải là 'L' hoặc 'HL', nhận được: '{series}'")
        grade = steel_grade or ("SS400" if s == "L" else "Q345B")
        b_str = int(b_mm) if float(b_mm).is_integer() else b_mm
        t_str = int(t_mm) if float(t_mm).is_integer() else t_mm
        name = f"{s}{b_str}x{t_str}"
        props = compute_equal_angle_properties(b_mm, t_mm)
        return cls(
            name=name,
            series=s,
            steel_grade=grade,
            b_mm=float(b_mm),
            t_mm=float(t_mm),
            note=note,
            **props,
        )

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


class SectionLibrary:
    """Quản lý thư viện tiết diện thép L và HL."""

    def __init__(self, sections: Iterable[Section] = ()):
        self._items: Dict[str, Section] = {}
        for sec in sections:
            self.add(sec)

    def add(self, section: Section) -> None:
        self._items[section.name.upper()] = section

    def remove(self, name: str) -> bool:
        """Xóa 1 tiết diện khỏi thư viện. Trả về True nếu đã xóa."""
        key = name.strip().upper()
        if key in self._items:
            del self._items[key]
            return True
        return False

    def get(self, name: str) -> Section:
        key = name.strip().upper()
        if key not in self._items:
            raise KeyError(f"Không tìm thấy tiết diện '{name}' trong thư viện CuongTower.")
        return self._items[key]

    def __len__(self) -> int:
        return len(self._items)

    def __contains__(self, name: str) -> bool:
        return name.strip().upper() in self._items

    def all(self, series: Optional[str] = None) -> List[Section]:
        """Lấy toàn bộ tiết diện, lọc theo 'L' / 'HL' nếu truyền series."""
        items = list(self._items.values())
        if series:
            s = series.strip().upper()
            items = [x for x in items if x.series == s]
        return sorted(items, key=lambda x: (x.series, x.b_mm, x.t_mm))

    def filter_by_area(
        self,
        min_area_cm2: float = 0.0,
        max_area_cm2: float = float("inf"),
        series: Optional[str] = None,
    ) -> List[Section]:
        return [
            x
            for x in self.all(series=series)
            if min_area_cm2 <= x.area_cm2 <= max_area_cm2
        ]

    def suggest_smallest(
        self,
        min_area_cm2: float,
        min_rmin_cm: float = 0.0,
        series: Optional[str] = None,
    ) -> Optional[Section]:
        """Gợi ý tiết diện nhẹ nhất thỏa mãn diện tích tối thiểu và r_min tối thiểu."""
        candidates = [
            x
            for x in self.all(series=series)
            if x.area_cm2 >= min_area_cm2 and x.rmin_cm >= min_rmin_cm
        ]
        if not candidates:
            return None
        return min(candidates, key=lambda x: (x.weight_kg_m, x.b_mm, x.t_mm))

    def save_json(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "software": "CuongTower",
            "description": "Thư viện tiết diện thép góc đều cạnh L (thép thường) và HL (thép cường độ cao)",
            "unit_system": {
                "b_mm": "mm",
                "t_mm": "mm",
                "area_cm2": "cm^2",
                "weight_kg_m": "kg/m",
                "inertia": "cm^4",
                "radius_of_gyration": "cm",
            },
            "count": len(self._items),
            "sections": [sec.to_dict() for sec in self.all()],
        }
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return p

    @classmethod
    def load_json(cls, path: str | Path) -> "SectionLibrary":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        sections = [Section(**item) for item in data["sections"]]
        return cls(sections)


# Dải tiết diện tiêu chuẩn dùng thực tế trong thiết kế cột thép 110kV - 220kV - 500kV ở Việt Nam
# Định dạng: (b_mm, t_mm, ghi chú ngắn)
DEFAULT_L_SIZES: Tuple[Tuple[float, float, str], ...] = (
    (30, 3, "Thanh giằng phụ nhẹ"),
    (35, 3, "Thanh giằng phụ nhẹ"),
    (40, 3, "Thanh giằng phụ"),
    (40, 4, "Thanh giằng phụ"),
    (45, 4, "Phổ biến - thanh giằng phụ / D242-70new"),
    (45, 5, "Thanh giằng phụ"),
    (50, 4, "Phổ biến - thanh xiên / D242-70new"),
    (50, 5, "Thanh xiên / giằng"),
    (56, 4, "Thanh xiên"),
    (56, 5, "Thanh xiên"),
    (60, 4, "Phổ biến - thanh xiên / D242-70new"),
    (60, 5, "Thanh xiên"),
    (60, 6, "Thanh xiên"),
    (63, 5, "Thanh xiên (tiêu chuẩn Nga/TCVN)"),
    (63, 6, "Thanh xiên (tiêu chuẩn Nga/TCVN)"),
    (65, 5, "Phổ biến - thanh xà/xiên / D242-70new"),
    (65, 6, "Thanh xà/xiên"),
    (70, 5, "Thanh xà/xiên"),
    (70, 6, "Phổ biến - thanh chính xà / D242-70new"),
    (70, 7, "Thanh xà/xiên"),
    (75, 5, "Thanh xà/xiên"),
    (75, 6, "Phổ biến - thanh chính xà / D242-70new"),
    (75, 7, "Thanh xà/xiên"),
    (75, 8, "Thanh xà/xiên"),
    (80, 6, "Phổ biến - thanh xà / D242-70new"),
    (80, 7, "Thanh xà/xiên"),
    (80, 8, "Thanh xà/xiên"),
    (90, 6, "Phổ biến - thanh chính xà / D242-70new"),
    (90, 7, "Thanh chính xà / thân"),
    (90, 8, "Thanh chính xà / thân"),
    (90, 9, "Thanh chính thân"),
    (100, 7, "Phổ biến - thanh chính xà/thân / D242-70new"),
    (100, 8, "Thanh chính thân"),
    (100, 10, "Thanh chính thân"),
    (110, 7, "Thanh chính thân"),
    (110, 8, "Thanh chính thân"),
    (110, 10, "Thanh chính thân"),
    (120, 8, "Phổ biến - thanh chính thân / D242-70new"),
    (120, 10, "Thanh chính thân"),
    (120, 12, "Thanh chính thân"),
    (125, 8, "Thanh chính thân"),
    (125, 10, "Thanh chính thân"),
    (125, 12, "Thanh chính thân"),
    (140, 10, "Thanh chính thân cột lớn"),
    (140, 12, "Thanh chính thân cột lớn"),
    (150, 10, "Thanh chính thân cột lớn"),
    (150, 12, "Thanh chính thân cột lớn"),
    (150, 15, "Thanh chính thân cột lớn"),
    (160, 12, "Thanh chính thân cột lớn"),
    (160, 14, "Thanh chính thân cột lớn"),
    (160, 16, "Thanh chính thân cột lớn"),
    (175, 12, "Thanh chính thân cột 220kV"),
    (175, 15, "Thanh chính thân cột 220kV"),
    (180, 12, "Thanh chính thân cột 220kV"),
    (180, 14, "Thanh chính thân cột 220kV"),
    (180, 16, "Thanh chính thân cột 220kV"),
    (200, 14, "Thanh chính thân cột 220kV"),
    (200, 16, "Thanh chính thân cột 220kV"),
    (200, 18, "Thanh chính thân cột 220kV"),
    (200, 20, "Thanh chính thân cột 220kV"),
    (200, 24, "Thanh chính thân cột 220kV"),
    (200, 25, "Thanh chính thân cột 220kV"),
)

DEFAULT_HL_SIZES: Tuple[Tuple[float, float, str], ...] = (
    (65, 5, "HL - thanh xiên chịu lực cao"),
    (70, 6, "HL - thanh xiên/xà chịu lực cao"),
    (75, 6, "HL - thanh xiên/xà chịu lực cao"),
    (80, 6, "HL - thanh xà/thân chịu lực cao"),
    (80, 8, "HL - thanh xà/thân chịu lực cao"),
    (90, 7, "HL - thanh chính xà/thân"),
    (90, 8, "HL - thanh chính xà/thân"),
    (100, 7, "HL - thanh chính xà/thân"),
    (100, 8, "HL - thanh chính xà/thân"),
    (100, 10, "HL - thanh chính thân"),
    (110, 8, "HL - thanh chính thân"),
    (110, 10, "HL - thanh chính thân"),
    (120, 8, "Phổ biến - D242-70new (thanh chính)"),
    (120, 10, "HL - thanh chính thân"),
    (120, 12, "HL - thanh chính thân"),
    (125, 8, "HL - thanh chính thân"),
    (125, 10, "HL - thanh chính thân"),
    (125, 12, "HL - thanh chính thân"),
    (140, 10, "HL - thanh chính thân"),
    (140, 12, "HL - thanh chính thân"),
    (140, 14, "HL - thanh chính thân"),
    (150, 10, "Phổ biến - D242-70new (thanh chính)"),
    (150, 12, "HL - thanh chính thân"),
    (150, 15, "HL - thanh chính thân"),
    (160, 12, "HL - thanh chính thân"),
    (160, 14, "HL - thanh chính thân"),
    (160, 16, "HL - thanh chính thân"),
    (175, 12, "HL - thanh chính thân cột 220kV"),
    (175, 15, "Phổ biến - D242-70new (thanh chính)"),
    (175, 18, "HL - thanh chính thân cột 220kV"),
    (180, 14, "HL - thanh chính thân cột 220kV"),
    (180, 16, "HL - thanh chính thân cột 220kV"),
    (180, 18, "HL - thanh chính thân cột 220kV"),
    (200, 16, "HL - thanh chính thân cột 220kV"),
    (200, 18, "HL - thanh chính thân cột 220kV"),
    (200, 20, "Phổ biến - D242-70new (thanh chính)"),
    (200, 24, "HL - thanh chính thân cột 220kV"),
    (200, 25, "Phổ biến - D242-70new (thanh chính)"),
    (220, 18, "HL - thanh chính cột lớn / vượt sông"),
    (220, 20, "HL - thanh chính cột lớn / vượt sông"),
    (220, 24, "HL - thanh chính cột lớn / vượt sông"),
    (250, 20, "HL - thanh chính cột đặc biệt / 500kV"),
    (250, 25, "HL - thanh chính cột đặc biệt / 500kV"),
    (250, 28, "HL - thanh chính cột đặc biệt / 500kV"),
)


def build_default_library(
    l_grade: str = "SS400",
    hl_grade: str = "Q345B",
) -> SectionLibrary:
    """Khởi tạo thư viện mặc định gồm đầy đủ thép L (thép thường) và HL (thép cường độ cao)."""
    sections: List[Section] = []
    for b, t, note in DEFAULT_L_SIZES:
        sections.append(Section.from_angle("L", b, t, steel_grade=l_grade, note=note))
    for b, t, note in DEFAULT_HL_SIZES:
        sections.append(Section.from_angle("HL", b, t, steel_grade=hl_grade, note=note))
    return SectionLibrary(sections)


CUSTOM_CATALOG_PATH = Path(__file__).parent / "data" / "custom_sections.json"


def _read_custom_overrides(path: Path = CUSTOM_CATALOG_PATH) -> Dict[str, object]:
    if not path.exists():
        return {"upsert": [], "deleted": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {
            "upsert": list(data.get("upsert", [])),
            "deleted": [str(x).strip().upper() for x in data.get("deleted", [])],
        }
    except Exception:
        return {"upsert": [], "deleted": []}


def _write_custom_overrides(data: Dict[str, object], path: Path = CUSTOM_CATALOG_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def save_custom_section(section: Section, path: Path = CUSTOM_CATALOG_PATH) -> Path:
    """Lưu hoặc cập nhật 1 tiết diện tùy chỉnh vào file JSON bền vững."""
    data = _read_custom_overrides(path)
    key = section.name.upper()
    upsert = [item for item in data["upsert"] if str(item.get("name", "")).upper() != key]
    upsert.append(section.to_dict())
    deleted = [d for d in data["deleted"] if d != key]
    return _write_custom_overrides({"upsert": upsert, "deleted": deleted}, path)


def delete_custom_section(name: str, path: Path = CUSTOM_CATALOG_PATH) -> Path:
    """Đánh dấu xóa 1 tiết diện khỏi thư viện (cả mặc định lẫn tùy chỉnh)."""
    data = _read_custom_overrides(path)
    key = name.strip().upper()
    upsert = [item for item in data["upsert"] if str(item.get("name", "")).upper() != key]
    deleted = sorted(set(data["deleted"] + [key]))
    return _write_custom_overrides({"upsert": upsert, "deleted": deleted}, path)


def reset_custom_sections(path: Path = CUSTOM_CATALOG_PATH) -> None:
    """Xóa toàn bộ tùy chỉnh để khôi phục thư viện thép mặc định."""
    if path.exists():
        path.unlink()


def build_library_with_custom(
    l_grade: str = "SS400",
    hl_grade: str = "Q345B",
    path: Path = CUSTOM_CATALOG_PATH,
) -> SectionLibrary:
    """Khởi tạo thư viện mặc định và áp dụng các tiết diện do người dùng thêm/sửa/xóa."""
    lib = build_default_library(l_grade=l_grade, hl_grade=hl_grade)
    data = _read_custom_overrides(path)
    for del_name in data["deleted"]:
        lib.remove(del_name)
    for item in data["upsert"]:
        lib.add(Section(**item))
    return lib
