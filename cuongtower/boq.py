"""Module tổng hợp khối lượng vật liệu (BOQ) cột thép đường dây 110kV–220kV.

Đồng bộ trực tiếp với định dạng BẢNG TỔNG HỢP VẬT LIỆU (LIST OF MATERIAL) trên bản vẽ CAD:
- Chi tiết từng quy cách thép góc (HL120x8, L100x7, L90x6, L65x5, L60x5, L50x4...)
- Thép tấm (bản mã, bản đế chân cột, sườn): mặc định 15.0% khối lượng thép góc
- Bulông (kèm đai ốc, vòng đệm): mặc định 7.0% khối lượng thép góc
- Mạ kẽm nhúng nóng (TCVN 5408:2007): mặc định 4.2% × (Thép góc + Thép tấm + Bulông)
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List

from .design_engine import MemberCheckResult


@dataclass(frozen=True)
class BOQFactors:
    """Hệ số ước tính phụ kiện & mạ kẽm (khớp chính xác bảng vật liệu CAD của dự án)."""

    plates_pct: float = 15.0       # % so với tổng thép góc
    bolts_pct: float = 7.0         # % so với tổng thép góc
    galvanize_pct: float = 4.2     # % so với (thép góc + thép tấm + bulông)
    length_allowance_pct: float = 0.0  # % bù chiều dài nối chồng / cắt chế tạo (mặc định 0% theo tim nút)


def compute_material_boq(
    results: Iterable[MemberCheckResult],
    factors: BOQFactors | None = None,
) -> Dict[str, object]:
    """Tính bảng tổng hợp vật liệu chi tiết gồm thép góc, thép tấm, bulông, mạ kẽm."""
    f = factors or BOQFactors()
    by_sec: Dict[str, float] = defaultdict(float)
    qty_by_sec: Dict[str, int] = defaultdict(int)
    len_by_sec: Dict[str, float] = defaultdict(float)

    mult = 1.0 + f.length_allowance_pct / 100.0
    for r in results:
        by_sec[r.section_name] += r.weight_kg * mult
        qty_by_sec[r.section_name] += 1
        len_by_sec[r.section_name] += r.length_m * mult

    def _sort_key(name: str):
        up = name.upper()
        is_hl = 0 if up.startswith("HL") else 1
        num_part = up.replace("HL", "").replace("L", "").split("X")
        try:
            b = float(num_part[0])
            t = float(num_part[1])
        except Exception:
            b, t = 0.0, 0.0
        return (is_hl, -b, -t, name)

    rows: List[Dict[str, object]] = []
    idx = 1
    for sec in sorted(by_sec.keys(), key=_sort_key):
        rows.append(
            {
                "STT": str(idx),
                "Quy cách (Section)": sec,
                "Số thanh": str(qty_by_sec[sec]),
                "Tổng dài (m)": f"{len_by_sec[sec]:.2f}",
                "Trọng lượng (kg)": round(by_sec[sec], 2),
            }
        )
        idx += 1

    angles_kg = sum(by_sec.values())
    plates_kg = angles_kg * (f.plates_pct / 100.0)
    bolts_kg = angles_kg * (f.bolts_pct / 100.0)
    sub_total_kg = angles_kg + plates_kg + bolts_kg
    galv_kg = sub_total_kg * (f.galvanize_pct / 100.0)
    grand_total_kg = sub_total_kg + galv_kg

    summary_rows = rows + [
        {
            "STT": "",
            "Quy cách (Section)": f"Tổng thép góc ({f.length_allowance_pct:.0f}% bù nối)" if f.length_allowance_pct > 0 else "Tổng thép góc - Angles",
            "Số thanh": str(sum(qty_by_sec.values())),
            "Tổng dài (m)": f"{sum(len_by_sec.values()):.2f}",
            "Trọng lượng (kg)": round(angles_kg, 2),
        },
        {
            "STT": "",
            "Quy cách (Section)": f"Thép tấm - Plates ({f.plates_pct:.1f}%)",
            "Số thanh": "-",
            "Tổng dài (m)": "-",
            "Trọng lượng (kg)": round(plates_kg, 2),
        },
        {
            "STT": "",
            "Quy cách (Section)": f"Bulông - Bolts ({f.bolts_pct:.1f}%)",
            "Số thanh": "-",
            "Tổng dài (m)": "-",
            "Trọng lượng (kg)": round(bolts_kg, 2),
        },
        {
            "STT": "",
            "Quy cách (Section)": f"Mạ kẽm - Galvanize ({f.galvanize_pct:.1f}%)",
            "Số thanh": "-",
            "Tổng dài (m)": "-",
            "Trọng lượng (kg)": round(galv_kg, 2),
        },
        {
            "STT": "",
            "Quy cách (Section)": "TỔNG CỘNG - TOTAL WEIGHT",
            "Số thanh": "",
            "Tổng dài (m)": "",
            "Trọng lượng (kg)": round(grand_total_kg, 2),
        },
    ]

    return {
        "rows": summary_rows,
        "angles_kg": round(angles_kg, 2),
        "plates_kg": round(plates_kg, 2),
        "bolts_kg": round(bolts_kg, 2),
        "galvanize_kg": round(galv_kg, 2),
        "total_kg": round(grand_total_kg, 2),
    }
