"""Nhập / xuất file CAD (.DXF) và dựng nhanh mô hình cột 26m theo bản vẽ mẫu của kỹ sư."""

from __future__ import annotations

import io
import math
import os
import tempfile
from typing import Dict, List, Optional, Tuple

import ezdxf
from ezdxf import recover

from .tower_3d import Member3D, Node3D, TowerConfig, TowerModel3D


LAYER_MEMBER_MAP = {
    "THANH_CHINH": ("Thanh chính", "HL120x8", 1.0),
    "LEG": ("Thanh chính", "HL120x8", 1.0),
    "MAIN": ("Thanh chính", "HL120x8", 1.0),
    "CHINH": ("Thanh chính", "HL120x8", 1.0),
    "THANH_XIEN": ("Thanh xiên", "L60x5", 0.75),
    "DIAG": ("Thanh xiên", "L60x5", 0.75),
    "XIEN": ("Thanh xiên", "L60x5", 0.75),
    "BRACING": ("Thanh xiên", "L60x5", 0.75),
    "THANH_PHU": ("Thanh phụ", "L50x4", 0.90),
    "GIRT": ("Thanh phụ", "L50x4", 0.90),
    "PHU": ("Thanh phụ", "L50x4", 0.90),
    "XA_NEN": ("Thanh xà nén", "L65x5", 0.95),
    "XA_KEO": ("Thanh xà kéo", "L60x5", 0.95),
    "ARM": ("Thanh xà nén", "L65x5", 0.95),
    "CROSSARM": ("Thanh xà nén", "L65x5", 0.95),
}


def _guess_member_info(layer_name: str, z_i: float, z_j: float, dz_total: float) -> Tuple[str, str, float]:
    up = layer_name.strip().upper()
    for key, val in LAYER_MEMBER_MAP.items():
        if key in up:
            return val
    # Nếu layer không đặt tên chuẩn -> đoán theo hình học thanh
    dz = abs(z_j - z_i)
    length = max(dz, 1e-4)
    if dz < 0.08:
        return ("Thanh phụ", "L50x4", 0.90)
    if dz / length > 0.85:
        return ("Thanh chính", "L100x7", 1.0)
    return ("Thanh xiên", "L60x5", 0.75)


def export_tower_to_dxf_bytes(model: TowerModel3D, unit_mm: bool = True) -> bytes:
    """Xuất mô hình 3D CuongTower ra file AutoCAD .DXF theo đúng layer kết cấu."""
    doc = ezdxf.new(dxfversion="R2010")
    msp = doc.modelspace()

    layer_colors = {
        "THANH_CHINH": 2,   # Vàng
        "THANH_XIEN": 3,    # Xanh lá
        "THANH_PHU": 4,     # Cyan
        "XA_NEN": 1,        # Đỏ
        "XA_KEO": 6,        # Tím
    }
    for lname, color in layer_colors.items():
        if lname not in doc.layers:
            doc.layers.add(lname, color=color)

    type_to_layer = {
        "Thanh chính": "THANH_CHINH",
        "Thanh xiên": "THANH_XIEN",
        "Thanh phụ": "THANH_PHU",
        "Thanh xà nén": "XA_NEN",
        "Thanh xà kéo": "XA_KEO",
    }

    scale = 1000.0 if unit_mm else 1.0
    for m in model.members:
        ni = model.nodes[m.node_i]
        nj = model.nodes[m.node_j]
        layer = type_to_layer.get(m.member_type, "THANH_XIEN")
        msp.add_line(
            (ni.x * scale, ni.y * scale, ni.z * scale),
            (nj.x * scale, nj.y * scale, nj.z * scale),
            dxfattribs={"layer": layer},
        )

    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


def import_tower_from_dxf_bytes(
    dxf_bytes: bytes,
    auto_scale: bool = True,
    manual_scale: float = 1.0,
    merge_tol_m: float = 0.03,
    n_segments: int = 8,
    load_case: str = "90° - Gió vuông góc tuyến",
    w0_kpa: float = 0.85,
) -> Tuple[TowerModel3D, Dict[str, object]]:
    """Đọc file .DXF (3D LINE / POLYLINE) thành mô hình TowerModel3D sẵn sàng giải FEM."""
    # Lưu ra file tạm để ezdxf tự nhận diện Binary DXF / ASCII DXF / bảng mã (CP1252/UTF-8)
    # và tự động phục hồi (ezdxf.recover) nếu file AutoCAD chứa dữ liệu nhị phân / proxy lỗi nhẹ.
    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tf:
            tf.write(dxf_bytes)
            tmp_path = tf.name
        try:
            doc = ezdxf.readfile(tmp_path)
        except Exception:
            doc, _auditor = recover.readfile(tmp_path)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
    msp = doc.modelspace()

    raw_segs: List[Tuple[Tuple[float, float, float], Tuple[float, float, float], str]] = []
    for entity in msp:
        etype = entity.dxftype()
        layer = entity.dxf.layer if hasattr(entity.dxf, "layer") else "0"
        if etype == "LINE":
            s = entity.dxf.start
            e = entity.dxf.end
            raw_segs.append(((float(s.x), float(s.y), float(s.z)), (float(e.x), float(e.y), float(e.z)), layer))
        elif etype == "POLYLINE":
            pts = [(float(v.dxf.location.x), float(v.dxf.location.y), float(v.dxf.location.z)) for v in entity.vertices]
            for a, b in zip(pts, pts[1:]):
                raw_segs.append((a, b, layer))
        elif etype == "LWPOLYLINE":
            pts = [(float(p[0]), float(p[1]), float(entity.dxf.elevation or 0.0)) for p in entity.get_points()]
            for a, b in zip(pts, pts[1:]):
                raw_segs.append((a, b, layer))

    if not raw_segs:
        raise ValueError("Không tìm thấy đối tượng LINE / POLYLINE nào trong file DXF.")

    # Xác định hệ số đơn vị (mm -> m nếu kích thước lớn > 150)
    all_pts = [p for seg in raw_segs for p in (seg[0], seg[1])]
    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    zs = [p[2] for p in all_pts]
    span_x = max(xs) - min(xs)
    span_y = max(ys) - min(ys)
    span_z = max(zs) - min(zs)
    max_span = max(span_x, span_y, span_z)

    # Kiểm tra DXF 2D (nếu nằm phẳng trên XY -> xoay Y thành Z đứng)
    is_2d_xy = span_z < 1e-4 and span_y > 1e-4
    scale = (0.001 if max_span > 150.0 else 1.0) if auto_scale else manual_scale

    def transform_pt(p: Tuple[float, float, float]) -> Tuple[float, float, float]:
        if is_2d_xy:
            return (p[0] * scale, 0.0, p[1] * scale)
        return (p[0] * scale, p[1] * scale, p[2] * scale)

    t_segs = [(transform_pt(a), transform_pt(b), lay) for a, b, lay in raw_segs]
    t_pts = [p for seg in t_segs for p in (seg[0], seg[1])]
    z_min = min(p[2] for p in t_pts)
    z_max = max(p[2] for p in t_pts)
    total_h = max(z_max - z_min, 1.0)
    cx = 0.5 * (min(p[0] for p in t_pts) + max(p[0] for p in t_pts))
    cy = 0.5 * (min(p[1] for p in t_pts) + max(p[1] for p in t_pts))

    # Gộp nút trùng theo tolerance
    nodes: List[Node3D] = []

    def get_or_add_node(pt: Tuple[float, float, float]) -> int:
        px, py, pz = pt[0] - cx, pt[1] - cy, pt[2] - z_min
        for n in nodes:
            if math.sqrt((n.x - px) ** 2 + (n.y - py) ** 2 + (n.z - pz) ** 2) <= merge_tol_m:
                return n.id
        nid = len(nodes)
        is_sup = pz <= 0.05
        seg_idx = max(1, min(n_segments, n_segments - int((pz / total_h) * n_segments)))
        nodes.append(
            Node3D(
                id=nid,
                x=round(px, 4),
                y=round(py, 4),
                z=round(pz, 4),
                label=f"N{nid}",
                segment=f"Đ{seg_idx}",
                is_support=is_sup,
            )
        )
        return nid

    members: List[Member3D] = []
    seen_pairs = set()
    for a, b, lay in t_segs:
        ni = get_or_add_node(a)
        nj = get_or_add_node(b)
        if ni == nj:
            continue
        pair = (min(ni, nj), max(ni, nj))
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        p1, p2 = nodes[ni], nodes[nj]
        length = math.sqrt((p2.x - p1.x) ** 2 + (p2.y - p1.y) ** 2 + (p2.z - p1.z) ** 2)
        if length < 0.05:
            continue
        mtype, sec, mu = _guess_member_info(lay, p1.z, p2.z, total_h)
        z_mid = 0.5 * (p1.z + p2.z)
        seg_idx = max(1, min(n_segments, n_segments - int((z_mid / total_h) * n_segments)))
        members.append(
            Member3D(
                id=len(members),
                node_i=ni,
                node_j=nj,
                member_type=mtype,
                segment=f"Đ{seg_idx}",
                section_name=sec,
                length_m=length,
                mu=mu,
            )
        )

    sup_xs = [n.x for n in nodes if n.is_support]
    base_w = (max(sup_xs) - min(sup_xs)) if len(sup_xs) >= 2 else 3.0

    cfg = TowerConfig(
        preset_name="DXF Import",
        voltage_kv=110,
        circuits=1,
        total_height_m=round(total_h, 2),
        base_width_m=round(max(base_w, 1.0), 2),
        waist_width_m=round(max(base_w * 0.4, 0.8), 2),
        top_width_m=round(max(base_w * 0.35, 0.8), 2),
        n_panels=n_segments,
        w0_kpa=w0_kpa,
        load_case=load_case,
    )
    model = TowerModel3D(config=cfg, nodes=nodes, members=members)
    info = {
        "raw_lines": len(raw_segs),
        "nodes": len(nodes),
        "members": len(members),
        "supports": sum(1 for n in nodes if n.is_support),
        "is_2d_xy": is_2d_xy,
        "scale_used": scale,
        "height_m": round(total_h, 2),
    }
    return model, info


def build_cad_26m_tower_model(
    w0_kpa: float = 0.85,
    load_case: str = "90° - Gió vuông góc tuyến",
    bolt_grade: str = "5.6",
    curve: str = "b",
) -> TowerModel3D:
    """Dựng CHÍNH XÁC mô hình cột thép 110kV cao 26m theo bản vẽ CAD người dùng gửi:
    - Chiều cao: 11m (HL120x8) + 8m (L100x7) + 4m (L90x6) + 3m (L90x6) = 26m
    - Chân đế (4-4): 2.8m × 2.8m | Eo/Đỉnh (19m..26m): 1.0m × 1.0m
    - Xà 1-1 (z=26m): Trái 2.5m + Phải 2.5m (L60x5)
    - Xà 2-2 (z=23m): Phải 2.5m (L65x5)
    - Xà 3-3 (z=19m): Trái 2.5m + Phải 2.5m (L65x5)
    """
    cfg = TowerConfig(
        preset_name="110kV - Theo bản vẽ CAD (26m)",
        voltage_kv=110,
        circuits=1,
        total_height_m=26.0,
        base_width_m=2.8,
        waist_width_m=1.0,
        top_width_m=1.0,
        n_panels=12,
        gw_arm_m=2.5,
        phase_arm_m=2.5,
        w0_kpa=w0_kpa,
        wire_vert_gw_kn=7.0,
        wire_vert_phase_kn=15.0,
        wire_wind_gw_kn=6.0,
        wire_wind_phase_kn=12.0,
        wire_long_broken_kn=28.0,
        load_case=load_case,
        bolt_grade=bolt_grade,
        curve=curve,
    )
    model = TowerModel3D(config=cfg)

    # Cao độ từng tầng (m) khớp chính xác kích thước 11000 / 8000 / 4000 / 3000 mm
    levels = [
        0.0, 2.2, 4.4, 6.6, 8.8, 11.0,   # Đoạn 11m (HL120x8)
        13.0, 15.0, 17.0, 19.0,          # Đoạn 8m (L100x7)
        21.0, 23.0,                      # Đoạn 4m (L90x6)
        24.5, 26.0,                      # Đoạn 3m (L90x6)
    ]

    def hw_at(z: float) -> float:
        if z >= 19.0:
            return 0.5  # rộng 1000mm
        t = z / 19.0
        return (2.8 + (1.0 - 2.8) * t) / 2.0

    ring_ids: List[List[int]] = []
    for k, z in enumerate(levels):
        hw = hw_at(z)
        seg = f"Đ{max(1, len(levels) - 1 - k)}" if k < len(levels) - 1 else "Đ1"
        is_sup = k == 0
        ring = []
        for c_idx, (sx, sy) in enumerate([(-1, -1), (1, -1), (1, 1), (-1, 1)]):
            nid = len(model.nodes)
            model.nodes.append(
                Node3D(nid, round(sx * hw, 4), round(sy * hw, 4), round(z, 4), f"B{k}_{c_idx}", seg, is_support=is_sup)
            )
            ring.append(nid)
        ring_ids.append(ring)

    def add_m(ni: int, nj: int, mtype: str, seg: str, sec: str, mu: float) -> None:
        a, b = model.nodes[ni], model.nodes[nj]
        length = math.sqrt((b.x - a.x) ** 2 + (b.y - a.y) ** 2 + (b.z - a.z) ** 2)
        if length < 1e-4:
            return
        model.members.append(Member3D(len(model.members), ni, nj, mtype, seg, sec, length, mu))

    for k in range(len(levels) - 1):
        bot, top = ring_ids[k], ring_ids[k + 1]
        z_mid = 0.5 * (levels[k] + levels[k + 1])
        seg = f"Đ{len(levels) - 1 - k}"
        if z_mid <= 11.0:
            leg_sec, diag_sec, girt_sec = "HL120x8", "L60x5", "L50x4"
        elif z_mid <= 19.0:
            leg_sec, diag_sec, girt_sec = "L100x7", "L60x5", "L50x4"
        else:
            leg_sec, diag_sec, girt_sec = "L90x6", "L50x4", "L50x4"

        for i in range(4):
            j = (i + 1) % 4
            add_m(bot[i], top[i], "Thanh chính", seg, leg_sec, 1.0)
            add_m(bot[i], top[j], "Thanh xiên", seg, diag_sec, 0.75)
            add_m(bot[j], top[i], "Thanh xiên", seg, diag_sec, 0.75)
            add_m(top[i], top[j], "Thanh phụ", seg, girt_sec, 0.90)
        # Giằng chéo mặt bằng kiểu 4-4
        if k in (0, 5, 9, 11, 12):
            add_m(top[0], top[2], "Thanh phụ", seg, girt_sec, 0.85)
            add_m(top[1], top[3], "Thanh phụ", seg, girt_sec, 0.85)

    # Thêm 3 tầng xà đúng hình dạng & mặt cắt 1-1, 2-2, 3-3 trong bản vẽ CAD
    # Bao gồm đầy đủ thanh giằng phụ màu xanh lá (thanh đứng + thanh xiên + giằng ngang giữa xà)
    def add_arm(
        idx_bot: int,
        idx_top: int,
        side: int,
        reach_m: float,
        label: str,
        sec_comp: str,
        sec_tens: str,
        flat_edge: str = "bottom",
        sec_brace: str = "L50x4",
    ) -> None:
        bot = ring_ids[idx_bot]
        top = ring_ids[idx_top]
        # 1-1 (đỉnh): mép TRÊN phẳng tại z_top, thanh dưới xiên lên.
        # 2-2 và 3-3 (xà pha): mép DƯỚI phẳng tại z_bot, thanh trên xiên xuống (đúng bản vẽ CAD!).
        z_tip = levels[idx_top] if flat_edge == "top" else levels[idx_bot]
        hw_ref = hw_at(z_tip)
        x_tip = side * (hw_ref + reach_m)
        tip_id = len(model.nodes)
        seg = f"Đ{max(1, len(levels) - 1 - idx_bot)}"
        model.nodes.append(
            Node3D(tip_id, round(x_tip, 4), 0.0, round(z_tip, 4), label=label, segment=seg, is_arm_tip=True)
        )

        b1, b2 = (bot[1], bot[2]) if side > 0 else (bot[0], bot[3])
        t1, t2 = (top[1], top[2]) if side > 0 else (top[0], top[3])

        # Chia đôi nhịp xà để thêm hệ thanh giằng đứng + xiên + giằng ngang (đúng chi tiết CAD)
        def mid_node(n_start: int, n_end: int, suffix: str) -> int:
            a, b = model.nodes[n_start], model.nodes[n_end]
            nid = len(model.nodes)
            model.nodes.append(
                Node3D(
                    nid,
                    round(0.5 * (a.x + b.x), 4),
                    round(0.5 * (a.y + b.y), 4),
                    round(0.5 * (a.z + b.z), 4),
                    label=f"{label}_{suffix}",
                    segment=seg,
                )
            )
            return nid

        mb1 = mid_node(b1, tip_id, "mb1")
        mb2 = mid_node(b2, tip_id, "mb2")
        mt1 = mid_node(t1, tip_id, "mt1")
        mt2 = mid_node(t2, tip_id, "mt2")

        # 1. Thanh biên dưới (2 đoạn nối tiếp, đúng độ dài thực)
        add_m(b1, mb1, "Thanh xà nén", seg, sec_comp, 0.90)
        add_m(mb1, tip_id, "Thanh xà nén", seg, sec_comp, 0.90)
        add_m(b2, mb2, "Thanh xà nén", seg, sec_comp, 0.90)
        add_m(mb2, tip_id, "Thanh xà nén", seg, sec_comp, 0.90)

        # 2. Thanh biên trên (2 đoạn nối tiếp)
        add_m(t1, mt1, "Thanh xà kéo", seg, sec_tens, 0.90)
        add_m(mt1, tip_id, "Thanh xà kéo", seg, sec_tens, 0.90)
        add_m(t2, mt2, "Thanh xà kéo", seg, sec_tens, 0.90)
        add_m(mt2, tip_id, "Thanh xà kéo", seg, sec_tens, 0.90)

        # 3. Thanh giằng đứng giữa xà (2 mặt trước/sau)
        add_m(mb1, mt1, "Thanh phụ", seg, sec_brace, 0.95)
        add_m(mb2, mt2, "Thanh phụ", seg, sec_brace, 0.95)

        # 4. Thanh giằng xiên trong mặt đứng xà (đúng chiều trong bản vẽ CAD)
        if flat_edge == "top":
            # Xà 1-1: xiên từ góc phẳng trên thân cột (t1/t2) xuống giữa thanh biên dưới (mb1/mb2)
            add_m(t1, mb1, "Thanh xiên", seg, sec_brace, 0.85)
            add_m(t2, mb2, "Thanh xiên", seg, sec_brace, 0.85)
        else:
            # Xà 2-2, 3-3: xiên từ góc phẳng dưới thân cột (b1/b2) lên giữa thanh biên trên (mt1/mt2)
            add_m(b1, mt1, "Thanh xiên", seg, sec_brace, 0.85)
            add_m(b2, mt2, "Thanh xiên", seg, sec_brace, 0.85)

        # 5. Thanh giằng ngang & chéo mặt bằng (theo đúng mặt cắt 1-1, 2-2, 3-3, đảm bảo ổn định 3D)
        add_m(mb1, mb2, "Thanh phụ", seg, sec_brace, 0.90)
        add_m(mt1, mt2, "Thanh phụ", seg, sec_brace, 0.90)
        add_m(b1, mb2, "Thanh phụ", seg, sec_brace, 0.85)
        add_m(t1, mt2, "Thanh phụ", seg, sec_brace, 0.85)
        add_m(mb1, mt2, "Thanh phụ", seg, sec_brace, 0.85)

    # 1-1 (z = 26m): mép trên phẳng tại 26.0m, thanh dưới xiên từ 24.5m lên đầu xà
    add_arm(12, 13, -1, 2.5, "1-1 (Trái)", "L60x5", "L60x5", flat_edge="top", sec_brace="L50x4")
    add_arm(12, 13, +1, 2.5, "1-1 (Phải)", "L60x5", "L60x5", flat_edge="top", sec_brace="L50x4")
    # 2-2 (z = 23m): mép dưới phẳng tại 23.0m, thanh trên xiên từ 24.5m xuống đầu xà
    add_arm(11, 12, +1, 2.5, "2-2 (Phải)", "L65x5", "L60x5", flat_edge="bottom", sec_brace="L50x4")
    # 3-3 (z = 19m): mép dưới phẳng tại 19.0m, thanh trên xiên từ 21.0m xuống đầu xà
    add_arm(9, 10, -1, 2.5, "3-3 (Trái)", "L65x5", "L60x5", flat_edge="bottom", sec_brace="L50x4")
    add_arm(9, 10, +1, 2.5, "3-3 (Phải)", "L65x5", "L60x5", flat_edge="bottom", sec_brace="L50x4")

    return model
