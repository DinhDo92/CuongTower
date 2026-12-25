"""Trực quan hóa mô hình cột thép 3D kiểu CAD (Plotly) giống quy trình TowerCAD-VN."""

from __future__ import annotations

from typing import List

import plotly.graph_objects as go

from .tower_3d import TowerModel3D, hsud_color


def build_tower_3d_figure(
    model: TowerModel3D,
    highlight_segment: str = "Tất cả",
    show_deformed: bool = False,
    deform_scale: float = 30.0,
    show_loads: bool = True,
    show_labels: bool = True,
    dark_mode: bool = True,
    color_mode: str = "HSUD",
    show_member_ids: bool = False,
    member_group_map: dict | None = None,
    label_mode: str = "id",
    highlight_group: str = "Tất cả",
) -> go.Figure:
    """Vẽ sơ đồ tính 3D cột thép giàn không gian tô màu theo HSUD hoặc ứng suất kéo/nén (MPa)."""
    fig = go.Figure()

    if color_mode == "Ứng suất (MPa)":
        buckets = {
            "Nén mạnh (σ < -150 MPa)": ("#2563eb", [], [], [], []),
            "Nén nhẹ (-150 ≤ σ < 0)": ("#38bdf8", [], [], [], []),
            "Kéo nhẹ (0 ≤ σ ≤ 150 MPa)": ("#f59e0b", [], [], [], []),
            "Kéo mạnh (σ > 150 MPa)": ("#ef4444", [], [], [], []),
        }
    else:
        buckets = {
            "<60% (Đạt tốt)": ("#22c55e", [], [], [], []),
            "60–80% (An toàn)": ("#eab308", [], [], [], []),
            "80–100% (Tối ưu)": ("#f97316", [], [], [], []),
            ">100% (Không đạt)": ("#ef4444", [], [], [], []),
        }
    dim_x, dim_y, dim_z = [], [], []

    def get_coord(nid: int, deformed: bool = False):
        n = model.nodes[nid]
        if not deformed or nid not in model.displacements_mm:
            return n.x, n.y, n.z
        ux, uy, uz = model.displacements_mm[nid]
        return (
            n.x + ux * deform_scale / 1000.0,
            n.y + uy * deform_scale / 1000.0,
            n.z + uz * deform_scale / 1000.0,
        )

    def_x, def_y, def_z = [], [], []
    id_x, id_y, id_z, id_text, id_hover = [], [], [], [], []
    grp_x, grp_y, grp_z, grp_text = [], [], [], []

    for m in model.members:
        xi, yi, zi = get_coord(m.node_i)
        xj, yj, zj = get_coord(m.node_j)
        g_code = member_group_map.get(m.id, "") if member_group_map else ""

        in_seg = highlight_segment == "Tất cả" or m.segment == highlight_segment
        in_grp = highlight_group == "Tất cả" or g_code == highlight_group

        if not in_seg or (highlight_group != "Tất cả" and not in_grp):
            dim_x.extend([xi, xj, None])
            dim_y.extend([yi, yj, None])
            dim_z.extend([zi, zj, None])
            continue

        hsud = m.check.hsud if m.check else 0.0
        status = m.check.status if m.check else "ĐẠT"
        smax = m.check.sigma_max_mpa if m.check else 0.0
        smin = m.check.sigma_min_mpa if m.check else 0.0
        smax_kg = m.check.sigma_max_kgf_cm2 if m.check else 0.0
        smin_kg = m.check.sigma_min_kgf_cm2 if m.check else 0.0
        lam_tt = m.check.lambda_tt if m.check else 0.0
        lam_lim = m.check.lambda_limit if m.check else 200.0
        phi_v = m.check.phi if m.check else 1.0
        f_mpa = m.check.f_mpa if m.check else 0.0
        m_tu_knm = max(m.check.m_max_knm, m.check.m_min_knm) if m.check else 0.0
        m_tu_kgcm = max(m.check.m_max_kgcm, m.check.m_min_kgcm) if m.check else 0.0

        if color_mode == "Ứng suất (MPa)":
            # Thanh chịu nén chiếm ưu thế nếu |smin| > smax
            gov_sig = smin if abs(smin) > smax else smax
            if gov_sig < -150.0:
                key = "Nén mạnh (σ < -150 MPa)"
            elif gov_sig < 0.0:
                key = "Nén nhẹ (-150 ≤ σ < 0)"
            elif gov_sig <= 150.0:
                key = "Kéo nhẹ (0 ≤ σ ≤ 150 MPa)"
            else:
                key = "Kéo mạnh (σ > 150 MPa)"
        else:
            color = hsud_color(hsud, status)
            if color == "#ef4444":
                key = ">100% (Không đạt)"
            elif color == "#f97316":
                key = "80–100% (Tối ưu)"
            elif color == "#eab308":
                key = "60–80% (An toàn)"
            else:
                key = "<60% (Đạt tốt)"

        grp_line = f"Nhóm đồng dạng: <b>{g_code}</b> | " if g_code else ""
        tip_text = (
            f"<b>Thanh #{m.id} ({m.segment})</b><br>"
            f"{grp_line}Loại: {m.member_type} | {m.section_name}<br>"
            f"L = {m.length_m:.2f} m | N = {m.axial_kn:+.1f} kN | M_tư = {m_tu_knm:.3f} kN·m ({m_tu_kgcm:.0f} kg·cm)<br>"
            f"σ_max = {smax:.1f} MPa ({smax_kg:.0f} kgf/cm²)<br>"
            f"σ_min = {smin:.1f} MPa ({smin_kg:.0f} kgf/cm²)<br>"
            f"f = {f_mpa:.1f} MPa | λ = {lam_tt:.1f}/{lam_lim:.0f} | φ = {phi_v:.3f}<br>"
            f"HSUD = {hsud:.3f} ({status})"
        )
        if highlight_group != "Tất cả" and g_code == highlight_group:
            grp_x.extend([xi, xj, None])
            grp_y.extend([yi, yj, None])
            grp_z.extend([zi, zj, None])
            grp_text.extend([tip_text, tip_text, ""])
        else:
            b = buckets[key]
            b[1].extend([xi, xj, None])
            b[2].extend([yi, yj, None])
            b[3].extend([zi, zj, None])
            b[4].extend([tip_text, tip_text, ""])

        if show_member_ids:
            id_x.append(0.5 * (xi + xj))
            id_y.append(0.5 * (yi + yj))
            id_z.append(0.5 * (zi + zj))
            if label_mode == "group" and g_code:
                id_text.append(g_code)
            elif label_mode == "both" and g_code:
                id_text.append(f"{m.id}{g_code}")
            else:
                id_text.append(str(m.id))
            id_hover.append(tip_text)

        if show_deformed:
            dxi, dyi, dzi = get_coord(m.node_i, deformed=True)
            dxj, dyj, dzj = get_coord(m.node_j, deformed=True)
            def_x.extend([dxi, dxj, None])
            def_y.extend([dyi, dyj, None])
            def_z.extend([dzi, dzj, None])

    # Các thanh ngoài đoạn đang chọn (mờ nền)
    if dim_x:
        fig.add_trace(
            go.Scatter3d(
                x=dim_x,
                y=dim_y,
                z=dim_z,
                mode="lines",
                line=dict(color="rgba(148,163,184,0.22)", width=1.5),
                name="Đoạn khác",
                hoverinfo="skip",
            )
        )

    # Vẽ 4 nhóm màu HSUD
    for label, (color, xs, ys, zs, texts) in buckets.items():
        if not xs:
            continue
        fig.add_trace(
            go.Scatter3d(
                x=xs,
                y=ys,
                z=zs,
                mode="lines",
                line=dict(color=color, width=4.0),
                name=label,
                text=texts,
                hovertemplate="%{text}<extra></extra>",
            )
        )

    # Đường biến dạng phóng đại (nếu bật)
    if show_deformed and def_x:
        fig.add_trace(
            go.Scatter3d(
                x=def_x,
                y=def_y,
                z=def_z,
                mode="lines",
                line=dict(color="#38bdf8", width=2.0, dash="dash"),
                name=f"Biến dạng (×{deform_scale:.0f})",
                hoverinfo="skip",
            )
        )

    # Nhóm đồng dạng đang được soi nổi bật
    if grp_x:
        fig.add_trace(
            go.Scatter3d(
                x=grp_x,
                y=grp_y,
                z=grp_z,
                mode="lines",
                line=dict(color="#22d3ee", width=7.0),
                name=f"Nhóm {highlight_group}",
                text=grp_text,
                hovertemplate="%{text}<extra></extra>",
            )
        )

    # Nhãn số hiệu từng thanh / mã nhóm tại trung điểm (giống sơ đồ thanh D242-70new)
    if show_member_ids and id_x:
        fig.add_trace(
            go.Scatter3d(
                x=id_x,
                y=id_y,
                z=id_z,
                mode="text",
                text=id_text,
                textposition="middle center",
                textfont=dict(
                    color="#f8fafc" if dark_mode else "#0f172a",
                    size=9 if highlight_segment == "Tất cả" else 11,
                ),
                name="Số hiệu thanh",
                hovertext=id_hover,
                hovertemplate="%{hovertext}<extra></extra>",
            )
        )

    # 4 chân móng (hình tam giác / marker lớn)
    sup_nodes = [n for n in model.nodes if n.is_support]
    fig.add_trace(
        go.Scatter3d(
            x=[n.x for n in sup_nodes],
            y=[n.y for n in sup_nodes],
            z=[n.z for n in sup_nodes],
            mode="markers",
            marker=dict(size=7, color="#38bdf8", symbol="square"),
            name="Chân móng (gối khớp)",
            text=[
                f"Móng {n.label}: Rx={model.reactions_kn.get(n.id,(0,0,0))[0]:.1f} kN, "
                f"Ry={model.reactions_kn.get(n.id,(0,0,0))[1]:.1f} kN, "
                f"Rz={model.reactions_kn.get(n.id,(0,0,0))[2]:.1f} kN"
                for n in sup_nodes
            ],
            hovertemplate="%{text}<extra></extra>",
        )
    )

    # Nhãn đầu xà GW1, GW2, L1, L2, L3
    if show_labels:
        arm_nodes = [n for n in model.nodes if n.is_arm_tip]
        fig.add_trace(
            go.Scatter3d(
                x=[n.x for n in arm_nodes],
                y=[n.y for n in arm_nodes],
                z=[n.z for n in arm_nodes],
                mode="markers+text",
                marker=dict(size=4.5, color="#facc15"),
                text=[n.label for n in arm_nodes],
                textposition="top center",
                textfont=dict(color="#f8fafc" if dark_mode else "#0f172a", size=11),
                name="Đầu xà dây dẫn / DCS",
                hovertemplate="%{text}<extra></extra>",
            )
        )

    # Mũi tên hướng tải gió + nhãn GIÁ TRỊ LỰC (kN) ngay trên sơ đồ FEM 3D
    if show_loads:
        arrow_x, arrow_y, arrow_z = [], [], []
        lbl_x, lbl_y, lbl_z, lbl_text, lbl_hover = [], [], [], [], []
        for n in model.nodes:
            fx, fy, fz = model.nodal_loads_kn.get(n.id, (0.0, 0.0, 0.0))
            fh = (fx * fx + fy * fy) ** 0.5
            if fh < 0.8 and (not n.is_arm_tip or abs(fz) < 0.5):
                continue
            scale = 0.075 if n.is_arm_tip else 0.055
            # Vẽ vector lực ngang trỏ vào nút
            if fh >= 0.8:
                xs = n.x - fx * scale
                ys = n.y - fy * scale
                arrow_x.extend([xs, n.x, None])
                arrow_y.extend([ys, n.y, None])
                arrow_z.extend([n.z, n.z, None])
                # Hiện nhãn giá trị lực tại mọi đầu xà (và các nút thân có gió đáng kể)
                if n.is_arm_tip or fh >= 3.0:
                    lbl_x.append(xs)
                    lbl_y.append(ys)
                    lbl_z.append(n.z + (0.35 if n.is_arm_tip else 0.0))
                    if n.is_arm_tip:
                        parts = []
                        if abs(fx) >= 0.1:
                            parts.append(f"Fx={fx:.1f}")
                        if abs(fy) >= 0.1:
                            parts.append(f"Fy={fy:.1f}")
                        if abs(fz) >= 0.1:
                            parts.append(f"Fz={fz:.1f}")
                        lbl_text.append(" ".join(parts) + " kN")
                    else:
                        lbl_text.append(f"{fh:.1f} kN")
                    lbl_hover.append(
                        f"<b>Nút {n.label} ({n.segment})</b><br>"
                        f"Fx = {fx:.2f} kN<br>Fy = {fy:.2f} kN<br>Fz = {fz:.2f} kN"
                    )
        if arrow_x:
            fig.add_trace(
                go.Scatter3d(
                    x=arrow_x,
                    y=arrow_y,
                    z=arrow_z,
                    mode="lines",
                    line=dict(color="#a78bfa", width=3.5),
                    name=f"Lực gió & dây ({model.config.load_case.split(' ')[0]})",
                    hoverinfo="skip",
                )
            )
        if lbl_x:
            fig.add_trace(
                go.Scatter3d(
                    x=lbl_x,
                    y=lbl_y,
                    z=lbl_z,
                    mode="markers+text",
                    marker=dict(size=3.5, color="#c4b5fd"),
                    text=lbl_text,
                    textposition="top center",
                    textfont=dict(color="#ddd6fe" if dark_mode else "#4c1d95", size=9.5),
                    name="Giá trị lực (kN)",
                    hovertext=lbl_hover,
                    hovertemplate="%{hovertext}<extra></extra>",
                )
            )

    bg_color = "#0f172a" if dark_mode else "#ffffff"
    grid_color = "#334155" if dark_mode else "#cbd5e1"
    font_color = "#e2e8f0" if dark_mode else "#1e293b"

    fig.update_layout(
        paper_bgcolor=bg_color,
        plot_bgcolor=bg_color,
        font=dict(color=font_color, size=11),
        margin=dict(l=0, r=0, t=42, b=0),
        height=640,
        title=dict(
            text=f"Sơ đồ 3D {model.config.preset_name} (H={model.config.total_height_m:.0f}m) — {model.config.load_case}",
            x=0.02,
            y=0.97,
            font=dict(size=13, color=font_color),
        ),
        legend=dict(
            bgcolor="rgba(15,23,42,0.72)" if dark_mode else "rgba(255,255,255,0.85)",
            bordercolor=grid_color,
            borderwidth=1,
            x=0.01,
            y=0.92,
            font=dict(size=10, color=font_color),
        ),
        scene=dict(
            aspectmode="data",
            bgcolor=bg_color,
            xaxis=dict(title="X (m) - Ngang tuyến", gridcolor=grid_color, zerolinecolor=grid_color, showbackground=False),
            yaxis=dict(title="Y (m) - Dọc tuyến", gridcolor=grid_color, zerolinecolor=grid_color, showbackground=False),
            zaxis=dict(title="Z (m) - Chiều cao", gridcolor=grid_color, zerolinecolor=grid_color, showbackground=False),
            camera=dict(eye=dict(x=2.35, y=-2.45, z=1.15)),
        ),
    )
    return fig


def build_force_profile_figure(model: TowerModel3D) -> go.Figure:
    """Biểu đồ phân bố lực gió tác động theo chiều cao cột (giống video TowerCAD-VN)."""
    pf: List[dict] = model.panel_forces
    segs = [f"{p['segment']} ({p['z_mid_m']}m)" for p in pf]
    f_vals = [p["f_wind_kn"] for p in pf]

    fig = go.Figure(
        go.Bar(
            y=segs,
            x=f_vals,
            orientation="h",
            marker=dict(color="#2B5B84"),
            text=[f"{v:.1f} kN" for v in f_vals],
            textposition="auto",
        )
    )
    fig.update_layout(
        title="Phân bố lực gió thân cột theo từng đốt (kN)",
        xaxis_title="Lực gió tính toán (kN)",
        yaxis_title="Đốt / Cao độ giữa (m)",
        height=340,
        margin=dict(l=10, r=20, t=40, b=35),
    )
    return fig


def build_mode_shape_3d_figure(
    model: TowerModel3D,
    mode_shape: dict,
    mode_no: int,
    freq_hz: float,
    period_s: float,
    dominant_type: str,
    scale_m: float = 2.0,
    dark_mode: bool = True,
) -> go.Figure:
    """Vẽ dạng dao động riêng 3D (Mode i) so với sơ đồ gốc chưa biến dạng."""
    bg_color = "#0b1220" if dark_mode else "#ffffff"
    grid_color = "#1e293b" if dark_mode else "#cbd5e1"
    font_color = "#e2e8f0" if dark_mode else "#1e293b"

    ux_map = {nid: v for nid, v in mode_shape.items()}
    ox, oy, oz = [], [], []
    dx, dy, dz = [], [], []
    for m in model.members:
        ni, nj = model.nodes[m.node_i], model.nodes[m.node_j]
        ox.extend([ni.x, nj.x, None])
        oy.extend([ni.y, nj.y, None])
        oz.extend([ni.z, nj.z, None])

        di = ux_map.get(m.node_i, (0.0, 0.0, 0.0))
        dj = ux_map.get(m.node_j, (0.0, 0.0, 0.0))
        dx.extend([ni.x + di[0] * scale_m, nj.x + dj[0] * scale_m, None])
        dy.extend([ni.y + di[1] * scale_m, nj.y + dj[1] * scale_m, None])
        dz.extend([ni.z + di[2] * scale_m, nj.z + dj[2] * scale_m, None])

    fig = go.Figure()
    fig.add_trace(
        go.Scatter3d(
            x=ox, y=oy, z=oz, mode="lines",
            line=dict(color="#64748b" if dark_mode else "#94a3b8", width=1.5, dash="dot"),
            name="Sơ đồ gốc",
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter3d(
            x=dx, y=dy, z=dz, mode="lines",
            line=dict(color="#38bdf8" if dark_mode else "#0284c7", width=3.5),
            name=f"Mode {mode_no} ({dominant_type})",
            hoverinfo="skip",
        )
    )
    fig.update_layout(
        height=560,
        margin=dict(l=0, r=0, t=40, b=0),
        paper_bgcolor=bg_color,
        font=dict(color=font_color),
        title=dict(
            text=f"Dạng dao động Mode {mode_no}: f={freq_hz:.3f} Hz | T={period_s:.4f} s — {dominant_type}",
            x=0.02, y=0.97, font=dict(size=13, color=font_color),
        ),
        legend=dict(
            bgcolor="rgba(15,23,42,0.72)" if dark_mode else "rgba(255,255,255,0.85)",
            bordercolor=grid_color, borderwidth=1, x=0.01, y=0.92,
            font=dict(size=10, color=font_color),
        ),
        scene=dict(
            aspectmode="data",
            bgcolor=bg_color,
            xaxis=dict(title="X (m)", gridcolor=grid_color, zerolinecolor=grid_color, showbackground=False),
            yaxis=dict(title="Y (m)", gridcolor=grid_color, zerolinecolor=grid_color, showbackground=False),
            zaxis=dict(title="Z (m)", gridcolor=grid_color, zerolinecolor=grid_color, showbackground=False),
            camera=dict(eye=dict(x=2.35, y=-2.45, z=1.15)),
        ),
    )
    return fig


def build_group_preview_3d_figure(
    model: TowerModel3D,
    group_code: str,
    member_ids: List[int],
    governing_id: int,
    section_name: str,
    dark_mode: bool = True,
) -> go.Figure:
    """Vẽ mô hình 3D soi riêng 1 nhóm đồng dạng kế bên bảng (nền mờ + thanh nhóm sáng + thanh nguy hiểm màu cam)."""
    bg_color = "#0b1220" if dark_mode else "#ffffff"
    grid_color = "#1e293b" if dark_mode else "#cbd5e1"
    font_color = "#e2e8f0" if dark_mode else "#1e293b"
    id_set = set(member_ids)

    bg_x, bg_y, bg_z = [], [], []
    gx, gy, gz, gtxt = [], [], [], []
    ox, oy, oz, otxt = [], [], [], []
    lx, ly, lz, ltxt = [], [], [], []

    for m in model.members:
        ni, nj = model.nodes[m.node_i], model.nodes[m.node_j]
        if m.id not in id_set:
            bg_x.extend([ni.x, nj.x, None])
            bg_y.extend([ni.y, nj.y, None])
            bg_z.extend([ni.z, nj.z, None])
            continue

        tip = (
            f"<b>Thanh #{m.id} ({group_code})</b><br>"
            f"{m.member_type} | {m.section_name} | L={m.length_m:.2f}m<br>"
            f"N = {m.axial_kn:+.1f} kN"
            + (f" | HSUD={m.check.hsud:.3f}" if m.check else "")
        )
        lx.append(0.5 * (ni.x + nj.x))
        ly.append(0.5 * (ni.y + nj.y))
        lz.append(0.5 * (ni.z + nj.z))
        ltxt.append(f"#{m.id}")

        if m.id == governing_id:
            ox.extend([ni.x, nj.x, None])
            oy.extend([ni.y, nj.y, None])
            oz.extend([ni.z, nj.z, None])
            otxt.extend([tip, tip, ""])
        else:
            gx.extend([ni.x, nj.x, None])
            gy.extend([ni.y, nj.y, None])
            gz.extend([ni.z, nj.z, None])
            gtxt.extend([tip, tip, ""])

    fig = go.Figure()
    if bg_x:
        fig.add_trace(
            go.Scatter3d(
                x=bg_x, y=bg_y, z=bg_z, mode="lines",
                line=dict(color="rgba(148,163,184,0.18)", width=1.2),
                name="Thân cột nền",
                hoverinfo="skip",
            )
        )
    if gx:
        fig.add_trace(
            go.Scatter3d(
                x=gx, y=gy, z=gz, mode="lines",
                line=dict(color="#22d3ee", width=6.5),
                name=f"Nhóm {group_code} ({len(member_ids)} thanh)",
                text=gtxt,
                hovertemplate="%{text}<extra></extra>",
            )
        )
    if ox:
        fig.add_trace(
            go.Scatter3d(
                x=ox, y=oy, z=oz, mode="lines",
                line=dict(color="#f97316", width=8.0),
                name=f"Thanh nguy hiểm #{governing_id}",
                text=otxt,
                hovertemplate="%{text}<extra></extra>",
            )
        )
    if lx:
        fig.add_trace(
            go.Scatter3d(
                x=lx, y=ly, z=lz, mode="text",
                text=ltxt, textposition="middle center",
                textfont=dict(color="#facc15" if dark_mode else "#0f172a", size=12),
                name="Số hiệu thanh",
                hoverinfo="skip",
            )
        )

    fig.update_layout(
        height=430,
        margin=dict(l=0, r=0, t=36, b=0),
        paper_bgcolor=bg_color,
        font=dict(color=font_color),
        title=dict(
            text=f"Soi nhanh {group_code} — {len(member_ids)} thanh ({section_name})",
            x=0.02, y=0.97, font=dict(size=12, color=font_color),
        ),
        legend=dict(
            bgcolor="rgba(15,23,42,0.72)" if dark_mode else "rgba(255,255,255,0.85)",
            bordercolor=grid_color, borderwidth=1, x=0.01, y=0.91,
            font=dict(size=9.5, color=font_color),
        ),
        scene=dict(
            aspectmode="data",
            bgcolor=bg_color,
            xaxis=dict(title="X (m)", gridcolor=grid_color, zerolinecolor=grid_color, showbackground=False),
            yaxis=dict(title="Y (m)", gridcolor=grid_color, zerolinecolor=grid_color, showbackground=False),
            zaxis=dict(title="Z (m)", gridcolor=grid_color, zerolinecolor=grid_color, showbackground=False),
            camera=dict(eye=dict(x=2.1, y=-2.2, z=1.15)),
        ),
    )
    return fig
