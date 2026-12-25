"""Giao diện Web CuongTower (Streamlit) - Tính toán kết cấu thép cột điện 110kV - 220kV."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from cuongtower import BOLT_GRADES, STEEL_GRADES
from cuongtower.sections import (
    Section,
    build_library_with_custom,
    delete_custom_section,
    reset_custom_sections,
    save_custom_section,
)
from cuongtower.design_engine import (
    MEMBER_TYPE_SLENDERNESS,
    MemberInput,
    auto_select_section,
    check_batch,
    check_member,
    get_sample_d242_members,
)
from cuongtower.materials import BOLT_SPECS
from cuongtower.reporting import (
    export_report_excel_bytes,
    export_report_html,
    results_to_dataframe,
)
from cuongtower.boq import BOQFactors, compute_material_boq
from cuongtower.cad_io import (
    build_cad_26m_tower_model,
    export_tower_to_dxf_bytes,
    import_tower_from_dxf_bytes,
)
from cuongtower.frame_3d import solve_tower_frame_3d
from cuongtower.grouping import auto_select_symmetric_groups, build_symmetric_groups
from cuongtower.modal import run_modal_analysis
from cuongtower.load_cases import (
    ArmLoadInput,
    LoadComboSpec,
    apply_wind_2737_to_arm_loads,
    build_default_arm_loads,
    build_default_combinations,
    compute_panel_wind_table_2737,
    run_envelope_analysis,
)
from cuongtower.wind_tcvn2737 import (
    LOCATION_PRESETS,
    TERRAIN_PARAMS,
    WIND_ZONES,
    WindSpec2737,
)
from cuongtower.tower_3d import (
    LOAD_CASES,
    TOWER_PRESETS,
    TowerConfig,
    apply_load_case,
    apply_manual_top_loads,
    generate_tower_model,
    optimize_tower_sections,
    solve_tower_fem,
)
from cuongtower.viz_3d import (
    build_force_profile_figure,
    build_group_preview_3d_figure,
    build_mode_shape_3d_figure,
    build_tower_3d_figure,
)

st.set_page_config(
    page_title="CuongTower - Kết cấu thép cột điện 110kV–220kV",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS tinh gọn, đậm chất kỹ thuật kết cấu
st.markdown(
    """
    <style>
      .ct-banner {
        background: linear-gradient(135deg, #1E3A5F 0%, #2B5B84 100%);
        color: #ffffff;
        padding: 18px 24px;
        border-radius: 10px;
        margin-bottom: 18px;
      }
      .ct-banner h1 { margin: 0 0 4px 0; font-size: 26px; font-weight: 700; letter-spacing: 0.3px; }
      .ct-banner p { margin: 0; font-size: 13.5px; opacity: 0.9; }
      .stTabs [data-baseweb="tab"] { font-weight: 600; font-size: 14px; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def load_library(l_grade: str, hl_grade: str):
    return build_library_with_custom(l_grade=l_grade, hl_grade=hl_grade)


# --- SIDEBAR: THIẾT LẬP DỰ ÁN ---
with st.sidebar:
    st.markdown("### ⚙️ Thiết lập dự án")
    project_name = st.text_input("Tên công trình / cột", value="Cột D242-70new (220kV)")
    engineer_name = st.text_input("Kỹ sư thiết kế", value="Cường")
    st.divider()

    st.markdown("### 🔩 Vật liệu mặc định")
    l_grades = [k for k, v in STEEL_GRADES.items() if v.prefix == "L"]
    hl_grades = [k for k, v in STEEL_GRADES.items() if v.prefix == "HL"]
    default_l_grade = st.selectbox("Mác thép thường (L)", l_grades, index=0)
    default_hl_grade = st.selectbox("Mác thép cường độ cao (HL)", hl_grades, index=0)
    bolt_grade = st.selectbox("Cấp bền bu lông", list(BOLT_GRADES.keys()), index=2)  # 5.6
    curve = st.selectbox("Đường cong ổn định (TCVN 5575)", ["b", "a", "c"], index=0)
    gamma_c = st.number_input("Hệ số điều kiện làm việc γc", min_value=0.5, max_value=1.2, value=1.0, step=0.05)

    st.divider()
    st.caption("📐 **Đơn vị hiển thị:**")
    st.caption("• Chính: **kN**, **MPa** (N/mm²)")
    st.caption("• Phụ: **kgf**, **kgf/cm²**")
    show_secondary = st.toggle("Hiện thêm cột phụ (kgf / kgf/cm²)", value=True)

lib = load_library(default_l_grade, default_hl_grade)
all_section_names = [s.name for s in lib.all()]

# Khởi tạo dữ liệu mẫu vào session_state
if "members_df" not in st.session_state:
    sample = get_sample_d242_members()
    st.session_state.members_df = pd.DataFrame(
        [
            {
                "Nhóm": m.group_id,
                "Thanh": m.member_name,
                "Loại thanh": m.member_type,
                "Tiết diện": m.section_name,
                "L (m)": m.length_m,
                "μ": m.mu,
                "N_max (kN)": m.n_max_kn,
                "N_min (kN)": m.n_min_kn,
                "TH kéo": m.th_max,
                "TH nén": m.th_min,
            }
            for m in sample
        ]
    )

# --- HEADER BANNER ---
st.markdown(
    f"""
    <div class="ct-banner">
      <h1>⚡ CuongTower — Tính toán kết cấu thép cột điện 110kV–220kV</h1>
      <p>Công trình: <strong>{project_name}</strong> &nbsp;|&nbsp; Tiêu chuẩn: <strong>TCVN 5575:2024</strong> &nbsp;|&nbsp;
      Đơn vị chính: <strong>kN &amp; MPa</strong> (phụ: kgf &amp; kgf/cm²) &nbsp;|&nbsp; Thư viện: <strong>{len(lib)} tiết diện L &amp; HL</strong></p>
    </div>
    """,
    unsafe_allow_html=True,
)


def df_to_member_inputs(df: pd.DataFrame) -> list[MemberInput]:
    items: list[MemberInput] = []
    for _, row in df.iterrows():
        sec_name = str(row["Tiết diện"]).strip()
        if sec_name not in lib:
            continue
        items.append(
            MemberInput(
                group_id=str(row["Nhóm"]),
                member_name=str(row["Thanh"]),
                member_type=str(row["Loại thanh"]),
                section_name=sec_name,
                length_m=float(row["L (m)"]),
                mu=float(row["μ"]),
                n_max_kn=float(row["N_max (kN)"]),
                n_min_kn=float(row["N_min (kN)"]),
                m_max_knm=float(row.get("M_tư max (kN·m)", 0.0) or 0.0),
                m_min_knm=float(row.get("M_tư min (kN·m)", 0.0) or 0.0),
                th_max=str(row["TH kéo"]),
                th_min=str(row["TH nén"]),
                gamma_c=float(gamma_c),
                bolt_grade=bolt_grade,
                curve=curve,
            )
        )
    return items


# Tính toán ngay để KPI & tab Báo cáo luôn đồng bộ
current_inputs = df_to_member_inputs(st.session_state.members_df)
current_results = check_batch(current_inputs, lib)

# KPI tổng quan
total_m = len(current_results)
passed_m = sum(1 for r in current_results if r.status == "ĐẠT")
failed_m = total_m - passed_m
max_hsud = max((r.hsud for r in current_results), default=0.0)
total_kg = sum(r.weight_kg for r in current_results)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Tổng số thanh", f"{total_m}")
k2.metric("Đạt", f"{passed_m}", delta=f"{(passed_m/total_m*100):.0f}%" if total_m else None)
k3.metric("Không đạt", f"{failed_m}", delta_color="inverse")
k4.metric("HSUD lớn nhất", f"{max_hsud:.3f}")
k5.metric("Tổng khối lượng", f"{total_kg:.1f} kg")

st.caption(
    "**Quy trình thiết kế chuẩn (6 bước):** "
    "**①** Thư viện thép L & HL  →  "
    "**②** Sơ đồ 3D & Gom nhóm  →  "
    "**③** Gán tải & Tổ hợp (CB)  →  "
    "**④** Dao động riêng (Mode 1–10)  →  "
    "**⑤** Kiểm tra & Chọn tiết diện  →  "
    "**⑥** Xuất Báo cáo & BOQ"
)

tab_lib, tab_3d, tab_loads, tab_modal, tab_check, tab_report = st.tabs(
    [
        "① 📚 Thư viện thép L & HL",
        "② 🏗️ Sơ đồ 3D & FEM",
        "③ ⚡ Gán tải & Tổ hợp (CB)",
        "④ 📊 Dao động riêng (Mode 1–10)",
        "⑤ 🧮 Kiểm tra & Chọn tiết diện",
        "⑥ 📄 Xuất Báo cáo & BOQ",
    ]
)

# ==========================================================
# TAB 0: SƠ ĐỒ 3D & PHÂN TÍCH FEM (giống quy trình TowerCAD-VN)
# ==========================================================
with tab_3d:
    c3d_ctrl, c3d_view = st.columns([1.05, 2.55], gap="medium")

    with c3d_ctrl:
        with st.expander("2.1 🧱 Nguồn sơ đồ 3D", expanded=True):
            input_mode = st.radio(
                "Chọn cách tạo sơ đồ",
                ["📐 Mẫu dựng sẵn", "📁 Nhập CAD (.DXF)", "🖼️ Từ ảnh chụp"],
                horizontal=False,
            )
            # Đọc trước load_case từ session để dựng mô hình; widget chọn nằm gọn ở mục 2.2
            load_case = st.session_state.get("lc_3d_select", LOAD_CASES[0])

            t_model = None
            if input_mode == "📐 Mẫu dựng sẵn":
                preset_options = ["110kV - Theo bản vẽ CAD (26m)"] + list(TOWER_PRESETS.keys())
                preset_name = st.selectbox("Mẫu cột đường dây", preset_options, index=0)
                is_cad26 = preset_name == "110kV - Theo bản vẽ CAD (26m)"
                base_cfg = TOWER_PRESETS["110kV - 1 mạch"] if is_cad26 else TOWER_PRESETS[preset_name]

                if is_cad26:
                    st.caption("Khớp CAD: **H=26m** (11+8+4+3m), chân **2.8m**, cổ **1.0m**, xà **2.5m**.")
                    w0_kpa = st.number_input("Gió W0 (kPa)", 0.4, 2.0, 0.85, step=0.05)
                    cfg_key = ("CAD26_v3", w0_kpa, load_case, bolt_grade, curve, default_l_grade, default_hl_grade)
                    if st.session_state.get("tower_cfg_key") != cfg_key:
                        t_model = build_cad_26m_tower_model(w0_kpa=w0_kpa, load_case=load_case, bolt_grade=bolt_grade, curve=curve)
                        apply_load_case(t_model, load_case)
                        solve_tower_fem(t_model, lib, bolt_grade=bolt_grade, curve=curve)
                        st.session_state.tower_model = t_model
                        st.session_state.tower_cfg_key = cfg_key
                    else:
                        t_model = st.session_state.tower_model
                else:
                    col_h, col_n = st.columns(2)
                    h_total = col_h.number_input("Chiều cao H (m)", 18.0, 90.0, float(base_cfg.total_height_m), step=2.0)
                    n_panels = int(col_n.number_input("Số đốt cột", 6, 18, int(base_cfg.n_panels), step=1))

                    col_bd, col_bc = st.columns(2)
                    b_base = col_bd.number_input("Rộng chân (m)", 2.5, 16.0, float(base_cfg.base_width_m), step=0.2)
                    b_waist = col_bc.number_input("Rộng eo (m)", 1.2, 6.0, float(base_cfg.waist_width_m), step=0.2)

                    col_arm, col_w0 = st.columns(2)
                    arm_len = col_arm.number_input("Vươn xà pha (m)", 1.5, 10.0, float(base_cfg.phase_arm_m), step=0.2)
                    w0_kpa = col_w0.number_input("Gió W0 (kPa)", 0.4, 2.0, float(base_cfg.w0_kpa), step=0.05)

                    cfg_key = (preset_name, h_total, n_panels, b_base, b_waist, arm_len, w0_kpa, load_case, bolt_grade, curve, default_l_grade, default_hl_grade)
                    if st.session_state.get("tower_cfg_key") != cfg_key:
                        cfg = TowerConfig(
                            preset_name=preset_name,
                            voltage_kv=base_cfg.voltage_kv,
                            circuits=base_cfg.circuits,
                            total_height_m=h_total,
                            base_width_m=b_base,
                            waist_width_m=b_waist,
                            top_width_m=base_cfg.top_width_m,
                            n_panels=n_panels,
                            gw_arm_m=base_cfg.gw_arm_m,
                            phase_arm_m=arm_len,
                            w0_kpa=w0_kpa,
                            wire_vert_gw_kn=base_cfg.wire_vert_gw_kn,
                            wire_vert_phase_kn=base_cfg.wire_vert_phase_kn,
                            wire_wind_gw_kn=base_cfg.wire_wind_gw_kn,
                            wire_wind_phase_kn=base_cfg.wire_wind_phase_kn,
                            wire_long_broken_kn=base_cfg.wire_long_broken_kn,
                            load_case=load_case,
                            bolt_grade=bolt_grade,
                            curve=curve,
                        )
                        t_model = generate_tower_model(cfg)
                        apply_load_case(t_model, load_case)
                        solve_tower_fem(t_model, lib, bolt_grade=bolt_grade, curve=curve)
                        st.session_state.tower_model = t_model
                        st.session_state.tower_cfg_key = cfg_key
                    else:
                        t_model = st.session_state.tower_model

            elif input_mode == "📁 Nhập CAD (.DXF)":
                dxf_file = st.file_uploader("Tải file AutoCAD .DXF (Save As → DXF)", type=["dxf"])
                col_tol, col_w0 = st.columns(2)
                merge_tol = col_tol.number_input("Dung sai gộp nút (m)", 0.005, 0.2, 0.03, step=0.01)
                w0_dxf = col_w0.number_input("Gió W0 (kPa)", 0.4, 2.0, 0.85, step=0.05, key="w0_dxf")
                if dxf_file is not None:
                    dxf_bytes = dxf_file.getvalue()
                    dxf_key = ("DXF", dxf_file.name, len(dxf_bytes), merge_tol, w0_dxf, load_case, bolt_grade, curve)
                    if st.session_state.get("tower_cfg_key") != dxf_key:
                        try:
                            t_model, info = import_tower_from_dxf_bytes(
                                dxf_bytes, auto_scale=True, merge_tol_m=merge_tol, load_case=load_case, w0_kpa=w0_dxf
                            )
                            apply_load_case(t_model, load_case)
                            solve_tower_fem(t_model, lib, bolt_grade=bolt_grade, curve=curve)
                            st.session_state.tower_model = t_model
                            st.session_state.tower_cfg_key = dxf_key
                            st.session_state.dxf_info = info
                        except Exception as exc:
                            st.error(f"Lỗi đọc DXF: {exc}")
                    t_model = st.session_state.get("tower_model")
                    if "dxf_info" in st.session_state:
                        inf = st.session_state.dxf_info
                        st.success(f"Đọc **{inf['raw_lines']}** đoạn → **{inf['nodes']}** nút, **{inf['members']}** thanh (H={inf['height_m']}m)")
                else:
                    st.info("Chưa chọn `.DXF`. Đang hiển thị mô hình gần nhất.")
                    t_model = st.session_state.get("tower_model") or build_cad_26m_tower_model()
                    if not t_model.displacements_mm:
                        apply_load_case(t_model, load_case)
                        solve_tower_fem(t_model, lib, bolt_grade=bolt_grade, curve=curve)
                        st.session_state.tower_model = t_model

            else:  # 🖼️ Từ ảnh chụp
                img_file = st.file_uploader("Tải ảnh bản vẽ (.PNG, .JPG)", type=["png", "jpg", "jpeg"])
                if img_file is not None:
                    st.image(img_file, caption="Ảnh bản vẽ đối chiếu", use_container_width=True)
                c_ih, c_ib = st.columns(2)
                ih = c_ih.number_input("Tổng cao H (m)", 10.0, 90.0, 26.0, step=1.0, key="img_h")
                ib = c_ib.number_input("Rộng chân B (m)", 1.5, 16.0, 2.8, step=0.2, key="img_b")
                c_iw, c_ia = st.columns(2)
                iw = c_iw.number_input("Rộng eo/cổ (m)", 0.8, 6.0, 1.0, step=0.1, key="img_w")
                ia = c_ia.number_input("Vươn xà (m)", 1.0, 10.0, 2.5, step=0.2, key="img_a")
                w0_img = st.number_input("Gió W0 (kPa)", 0.4, 2.0, 0.85, step=0.05, key="w0_img")
                if st.button("🏗️ Dựng sơ đồ 3D từ thông số ảnh", use_container_width=True):
                    if abs(ih - 26.0) < 0.5 and abs(ib - 2.8) < 0.2 and abs(iw - 1.0) < 0.2:
                        t_model = build_cad_26m_tower_model(w0_kpa=w0_img, load_case=load_case, bolt_grade=bolt_grade, curve=curve)
                    else:
                        cfg = TowerConfig(
                            preset_name=f"Từ ảnh (H={ih:.0f}m)",
                            voltage_kv=110,
                            circuits=1,
                            total_height_m=ih,
                            base_width_m=ib,
                            waist_width_m=iw,
                            top_width_m=iw,
                            n_panels=10,
                            gw_arm_m=ia,
                            phase_arm_m=ia,
                            w0_kpa=w0_img,
                            load_case=load_case,
                            bolt_grade=bolt_grade,
                            curve=curve,
                        )
                        t_model = generate_tower_model(cfg)
                    apply_load_case(t_model, load_case)
                    solve_tower_fem(t_model, lib, bolt_grade=bolt_grade, curve=curve)
                    st.session_state.tower_model = t_model
                    st.session_state.tower_cfg_key = ("IMG", ih, ib, iw, ia, w0_img, load_case)
                t_model = st.session_state.get("tower_model") or build_cad_26m_tower_model()
                if not t_model.displacements_mm:
                    apply_load_case(t_model, load_case)
                    solve_tower_fem(t_model, lib, bolt_grade=bolt_grade, curve=curve)
                    st.session_state.tower_model = t_model

        with st.expander("2.2 ⚓ Gối tựa, Mô hình & Tải nhanh", expanded=True):
            load_case = st.selectbox("Hướng gió / Tổ hợp tải", LOAD_CASES, index=0, key="lc_3d_select")
            sup_choice = st.radio("Liên kết chân cột", ["Ngàm (Fixed)", "Khớp (Pinned)"], horizontal=True)
            model_choice = st.radio("Mô hình phân tích", ["Khung 3D (6 DOF — có M_tư)", "Giàn 3D (3 DOF)"], horizontal=False)
            support_type = "fixed" if sup_choice.startswith("Ngàm") else "pinned"
            use_frame_3d = model_choice.startswith("Khung")

            manual_on = st.checkbox("✋ Nhập tay lực đầu cột (kN / kN·m)", value=False)
            manual_moments_knm = {}
            if manual_on:
                m_mode_label = st.radio(
                    "Chế độ gán lực",
                    ["Cộng thêm vào gió/dây", "Chỉ dùng lực nhập tay"],
                    horizontal=True,
                )
                m_mode = "add" if m_mode_label.startswith("Cộng") else "replace"
                arm_tip_labels = [n.label for n in t_model.nodes if n.is_arm_tip]
                target_opts = ["4 nút đỉnh cột (chia đều)"] + arm_tip_labels
                m_target_label = st.selectbox("Vị trí đặt lực", target_opts, index=0)
                m_target = "top_corners" if m_target_label.startswith("4 nút") else m_target_label

                mf1, mf2, mf3 = st.columns(3)
                m_fx = mf1.number_input("Fx (kN)", value=25.0, step=5.0, help="+X: vuông góc tuyến")
                m_fy = mf2.number_input("Fy (kN)", value=0.0, step=5.0, help="+Y: dọc tuyến")
                m_fz = mf3.number_input("Fz (kN)", value=-30.0, step=5.0, help="Âm: hướng xuống")
                mm1, mm2, mm3 = st.columns(3)
                m_mx = mm1.number_input("Mx (kN·m)", value=0.0, step=1.0)
                m_my = mm2.number_input("My (kN·m)", value=0.0, step=1.0)
                m_mz = mm3.number_input("Mz (kN·m)", value=0.0, step=1.0)

                apply_load_case(t_model, load_case)
                _, manual_moments_knm = apply_manual_top_loads(
                    t_model,
                    fx_kn=m_fx, fy_kn=m_fy, fz_kn=m_fz,
                    mode=m_mode, target=m_target,
                    mx_knm=m_mx, my_knm=m_my, mz_knm=m_mz,
                )
                solve_tower_fem(t_model, lib, bolt_grade=bolt_grade, curve=curve)
                st.caption(f"Gán lên **{m_target_label}**: `F=({m_fx:.1f}, {m_fy:.1f}, {m_fz:.1f}) kN`")
                st.session_state.manual_load_was_on = True
            elif st.session_state.get("manual_load_was_on", False):
                apply_load_case(t_model, load_case)
                solve_tower_fem(t_model, lib, bolt_grade=bolt_grade, curve=curve)
                st.session_state.manual_load_was_on = False

        # Giải lại theo đúng lựa chọn Ngàm/Khớp & Khung/Giàn
        if use_frame_3d:
            m_tu_map, base_m_map = solve_tower_frame_3d(
                t_model,
                lib,
                support_type=support_type,
                bolt_grade=bolt_grade,
                curve=curve,
                nodal_moments_knm=manual_moments_knm if manual_moments_knm else None,
            )
            st.session_state.base_moments_knm = base_m_map
            st.session_state.member_moments_knm = m_tu_map
        else:
            st.session_state.base_moments_knm = {}
            st.session_state.member_moments_knm = {}

        manual_grp_ov = st.session_state.get("manual_group_overrides", {})
        sym_groups, mem_to_sym_group = build_symmetric_groups(t_model, member_group_overrides=manual_grp_ov)

        with st.expander("2.3 👁️ Hiển thị & Soi mô hình 3D", expanded=False):
            seg_choice = st.selectbox("Chọn phân đoạn cột", ["Tất cả"] + t_model.segments, index=0)
            grp_labels_map = {
                "Tất cả": "Tất cả",
                **{
                    g.group_code: f"{g.group_code} {g.segment} - {g.member_type} ({g.count} thanh, {g.section_name})"
                    for g in sym_groups
                },
            }
            grp_choice = st.selectbox(
                "Soi nhóm đồng dạng trên 3D",
                list(grp_labels_map.keys()),
                format_func=lambda k: grp_labels_map[k],
                index=0,
            )
            color_mode = st.radio("Chế độ tô màu thanh", ["HSUD", "Ứng suất (MPa)"], horizontal=True)
            chk1, chk2 = st.columns(2)
            show_loads = chk1.checkbox("Mũi tên gió", value=True)
            show_deform = chk2.checkbox("Biến dạng", value=False)
            chk3, chk4 = st.columns(2)
            show_labels = chk3.checkbox("Nhãn xà", value=True)
            dark_cad = chk4.checkbox("Nền CAD tối", value=True)
            show_member_ids = st.checkbox(
                "Hiện nhãn thanh / nhóm trên 3D",
                value=True,
                help="Nên chọn riêng 1 phân đoạn (Đ1..Đn) hoặc 1 nhóm đồng dạng để đọc rõ nhất.",
            )
            lbl_mode_ui = st.radio(
                "Kiểu nhãn trên 3D",
                ["Mã nhóm [1]..[n]", "Số hiệu thanh (ID)", "Cả hai (ID[Nhóm])"],
                horizontal=False,
                index=0,
            )
            lbl_mode = "group" if lbl_mode_ui.startswith("Mã") else ("id" if lbl_mode_ui.startswith("Số") else "both")

        with st.expander("2.4 🤖 Tối ưu & Xuất CAD (.DXF)", expanded=False):
            opt_c1, opt_c2 = st.columns(2)
            min_b_opt = opt_c1.number_input("Cánh min (mm)", 40.0, 90.0, 45.0, step=5.0)
            min_t_opt = opt_c2.number_input("Dày min (mm)", 4.0, 10.0, 4.0, step=1.0)
            group_sym = st.checkbox("Đồng nhất theo nhóm (Đoạn + Loại)", value=True)
            if st.button("🤖 Tối ưu & Đồng nhất cột 3D", type="primary", use_container_width=True):
                optimize_tower_sections(
                    t_model, lib, max_iters=4, min_b_mm=min_b_opt, min_t_mm=min_t_opt, group_by_segment=group_sym
                )
                st.session_state.members_df = pd.DataFrame(
                    [
                        {
                            "Nhóm": m.segment,
                            "Thanh": str(m.id),
                            "Loại thanh": m.member_type,
                            "Tiết diện": m.section_name,
                            "L (m)": round(m.length_m, 2),
                            "μ": m.mu,
                            "N_max (kN)": round(max(m.axial_kn, 0.0), 1),
                            "N_min (kN)": round(min(m.axial_kn, 0.0), 1),
                            "M_tư max (kN·m)": m.check.m_max_knm if m.check else 0.0,
                            "M_tư min (kN·m)": m.check.m_min_knm if m.check else 0.0,
                            "TH kéo": t_model.config.load_case.split(" ")[0],
                            "TH nén": t_model.config.load_case.split(" ")[0],
                        }
                        for m in t_model.members
                    ]
                )
                st.rerun()

            if st.button("📥 Đẩy kết quả 3D sang Xuất Báo cáo", use_container_width=True):
                rows_3d = [
                    {
                        "Nhóm": m.segment,
                        "Thanh": str(m.id),
                        "Loại thanh": m.member_type,
                        "Tiết diện": m.section_name,
                        "L (m)": round(m.length_m, 2),
                        "μ": m.mu,
                        "N_max (kN)": round(max(m.axial_kn, 0.0), 1),
                        "N_min (kN)": round(min(m.axial_kn, 0.0), 1),
                        "M_tư max (kN·m)": m.check.m_max_knm if m.check else 0.0,
                        "M_tư min (kN·m)": m.check.m_min_knm if m.check else 0.0,
                        "TH kéo": t_model.config.load_case.split(" ")[0],
                        "TH nén": t_model.config.load_case.split(" ")[0],
                    }
                    for m in t_model.members
                ]
                st.session_state.members_df = pd.DataFrame(rows_3d)
                st.success(f"Đã đẩy {len(rows_3d)} thanh 3D sang Tab Kiểm tra & Xuất Báo cáo!")

            st.download_button(
                label="📤 Xuất file CAD (.DXF)",
                data=export_tower_to_dxf_bytes(t_model, unit_mm=True),
                file_name="CuongTower_3D.dxf",
                mime="application/dxf",
                use_container_width=True,
            )

            if t_model.optimization_log:
                st.markdown("**📜 Nhật ký tối ưu:**")
                for line in t_model.optimization_log:
                    st.caption(f"• {line}")

    with c3d_view:
        # KPI nhanh của mô hình 3D + Ứng suất max/min
        n_mem = len(t_model.members)
        checked_mems = [m for m in t_model.members if m.check]
        n_fail = sum(1 for m in checked_mems if m.check.status != "ĐẠT")
        max_h3d = max((m.check.hsud for m in checked_mems), default=0.0)
        deflect_mm = t_model.max_top_deflection_mm
        deflect_lim_mm = (t_model.config.total_height_m * 1000.0) / 80.0

        m_sig_max = max(checked_mems, key=lambda m: m.check.sigma_max_mpa, default=None)
        m_sig_min = min(checked_mems, key=lambda m: m.check.sigma_min_mpa, default=None)
        s_max_val = m_sig_max.check.sigma_max_mpa if m_sig_max else 0.0
        s_min_val = m_sig_min.check.sigma_min_mpa if m_sig_min else 0.0
        s_max_sub = f"Thanh #{m_sig_max.id} ({m_sig_max.segment}) | {m_sig_max.check.sigma_max_kgf_cm2:.0f} kgf/cm²" if m_sig_max else ""
        s_min_sub = f"Thanh #{m_sig_min.id} ({m_sig_min.segment}) | {m_sig_min.check.sigma_min_kgf_cm2:.0f} kgf/cm²" if m_sig_min else ""

        t1, t2, t3, t4, t5 = st.columns(5)
        t1.metric("Nút / Thanh", f"{len(t_model.nodes)} / {n_mem}")
        t2.metric("Khối lượng thép", f"{t_model.total_weight_kg:,.0f} kg")
        t3.metric("σ kéo max (MPa)", f"{s_max_val:.1f}", delta=s_max_sub if s_max_val > 0 else None, delta_color="off")
        t4.metric("σ nén max (MPa)", f"{s_min_val:.1f}", delta=s_min_sub if s_min_val < 0 else None, delta_color="off")
        t5.metric("HSUD max / Lỗi", f"{max_h3d:.2f} / {n_fail}", delta=f"Δ={deflect_mm:.0f}/{deflect_lim_mm:.0f}mm", delta_color="off")

        fig_3d = build_tower_3d_figure(
            t_model,
            highlight_segment=seg_choice,
            show_deformed=show_deform,
            show_loads=show_loads,
            show_labels=show_labels,
            dark_mode=dark_cad,
            color_mode=color_mode,
            show_member_ids=show_member_ids,
            member_group_map=mem_to_sym_group,
            label_mode=lbl_mode,
            highlight_group=grp_choice,
        )
        st.plotly_chart(fig_3d, use_container_width=True)

        # --- HIỆU CHỈNH TIẾT DIỆN THANH CHÍNH THEO PHÂN ĐOẠN ---
        with st.expander("🔧 Hiệu chỉnh tiết diện thanh chính (theo phân đoạn Đ1–Đn)", expanded=False):
            leg_segs: dict[str, list] = {}
            for m in t_model.members:
                if m.member_type == "Thanh chính":
                    leg_segs.setdefault(m.segment, []).append(m)

            if not leg_segs:
                st.info("Mô hình hiện tại chưa có thanh nào gắn loại 'Thanh chính'.")
            else:
                bulk_c1, bulk_c2 = st.columns([1.8, 1.0])
                bulk_sec = bulk_c1.selectbox(
                    "Áp dụng nhanh 1 tiết diện cho TẤT CẢ thanh chính",
                    all_section_names,
                    index=all_section_names.index("HL120x8") if "HL120x8" in all_section_names else 0,
                    key="bulk_leg_sec",
                )
                if bulk_c2.button("⚡ Áp dụng tất cả thanh chính", use_container_width=True):
                    for m_list in leg_segs.values():
                        for m in m_list:
                            m.section_name = bulk_sec
                    solve_tower_fem(t_model, lib, bolt_grade=bolt_grade, curve=curve)
                    if use_frame_3d:
                        m_tu_map, base_m_map = solve_tower_frame_3d(
                            t_model, lib, support_type=support_type, bolt_grade=bolt_grade, curve=curve,
                            nodal_moments_knm=manual_moments_knm if manual_moments_knm else None,
                        )
                        st.session_state.base_moments_knm = base_m_map
                        st.session_state.member_moments_knm = m_tu_map
                    st.session_state.members_df = pd.DataFrame(
                        [
                            {
                                "Nhóm": m.segment,
                                "Thanh": str(m.id),
                                "Loại thanh": m.member_type,
                                "Tiết diện": m.section_name,
                                "L (m)": round(m.length_m, 2),
                                "μ": m.mu,
                                "N_max (kN)": round(max(m.axial_kn, 0.0), 1),
                                "N_min (kN)": round(min(m.axial_kn, 0.0), 1),
                                "M_tư max (kN·m)": m.check.m_max_knm if m.check else 0.0,
                                "M_tư min (kN·m)": m.check.m_min_knm if m.check else 0.0,
                                "TH kéo": t_model.config.load_case.split(" ")[0],
                                "TH nén": t_model.config.load_case.split(" ")[0],
                            }
                            for m in t_model.members
                        ]
                    )
                    st.rerun()

                ordered_segs = sorted(leg_segs.keys(), key=lambda s: int(s[1:]) if s[1:].isdigit() else 999)
                leg_df = pd.DataFrame(
                    [
                        {
                            "Đoạn": s,
                            "Số thanh": len(leg_segs[s]),
                            "Tiết diện hiện tại": leg_segs[s][0].section_name,
                            "Chọn tiết diện mới": leg_segs[s][0].section_name,
                        }
                        for s in ordered_segs
                    ]
                )
                edited_legs = st.data_editor(
                    leg_df,
                    hide_index=True,
                    use_container_width=True,
                    disabled=["Đoạn", "Số thanh", "Tiết diện hiện tại"],
                    column_config={
                        "Chọn tiết diện mới": st.column_config.SelectboxColumn(options=all_section_names),
                    },
                    key="leg_editor_table",
                )
                if st.button("✅ Áp dụng tiết diện thanh chính & Đồng bộ Báo cáo", type="primary", use_container_width=True):
                    new_map = {str(r["Đoạn"]): str(r["Chọn tiết diện mới"]) for _, r in edited_legs.iterrows()}
                    for seg, m_list in leg_segs.items():
                        sec_new = new_map.get(seg)
                        if sec_new and sec_new in lib:
                            for m in m_list:
                                m.section_name = sec_new
                    solve_tower_fem(t_model, lib, bolt_grade=bolt_grade, curve=curve)
                    if use_frame_3d:
                        m_tu_map, base_m_map = solve_tower_frame_3d(
                            t_model, lib, support_type=support_type, bolt_grade=bolt_grade, curve=curve,
                            nodal_moments_knm=manual_moments_knm if manual_moments_knm else None,
                        )
                        st.session_state.base_moments_knm = base_m_map
                        st.session_state.member_moments_knm = m_tu_map
                    st.session_state.members_df = pd.DataFrame(
                        [
                            {
                                "Nhóm": m.segment,
                                "Thanh": str(m.id),
                                "Loại thanh": m.member_type,
                                "Tiết diện": m.section_name,
                                "L (m)": round(m.length_m, 2),
                                "μ": m.mu,
                                "N_max (kN)": round(max(m.axial_kn, 0.0), 1),
                                "N_min (kN)": round(min(m.axial_kn, 0.0), 1),
                                "M_tư max (kN·m)": m.check.m_max_knm if m.check else 0.0,
                                "M_tư min (kN·m)": m.check.m_min_knm if m.check else 0.0,
                                "TH kéo": t_model.config.load_case.split(" ")[0],
                                "TH nén": t_model.config.load_case.split(" ")[0],
                            }
                            for m in t_model.members
                        ]
                    )
                    st.rerun()

    st.divider()
    b_left, b_right = st.columns([1.05, 1.25], gap="medium")
    with b_left:
        st.plotly_chart(build_force_profile_figure(t_model), use_container_width=True)
        st.markdown(f"#### Phản lực 4 chân móng — **{sup_choice}** (kN & kN·m)")
        bm_map = st.session_state.get("base_moments_knm", {})
        reac_rows = []
        for nid, (rx, ry, rz) in t_model.reactions_kn.items():
            nd = t_model.nodes[nid]
            mx, my, mz = bm_map.get(nid, (0.0, 0.0, 0.0))
            reac_rows.append(
                {
                    "Chân móng": nd.label,
                    "Tọa độ (x, y)": f"({nd.x:.1f}, {nd.y:.1f})",
                    "Rx (kN)": round(rx, 1),
                    "Ry (kN)": round(ry, 1),
                    "Rz (kN)": round(rz, 1),
                    "Mx (kN·m)": round(mx, 2),
                    "My (kN·m)": round(my, 2),
                    "Mz (kN·m)": round(mz, 2),
                    "Trạng thái": "Nén" if rz >= 0 else "Nhổ",
                }
            )
        st.dataframe(pd.DataFrame(reac_rows), use_container_width=True, hide_index=True)
    with b_right:
        st.markdown("#### 10 thanh có ứng suất / HSUD cao nhất")
        top_mems = sorted(
            checked_mems,
            key=lambda m: m.check.hsud,
            reverse=True,
        )[:10]
        top_rows = [
            {
                "Thanh": m.id,
                "Đoạn": m.segment,
                "Tiết diện": m.section_name,
                "N (kN)": round(m.axial_kn, 1),
                "M_tư (kN·m)": round(max(m.check.m_max_knm, m.check.m_min_knm), 3),
                "σ_max (MPa)": m.check.sigma_max_mpa,
                "σ_min (MPa)": m.check.sigma_min_mpa,
                "f (MPa)": m.check.f_mpa,
                "λ_tt": m.check.lambda_tt,
                "φ": m.check.phi,
                "HSUD": m.check.hsud,
                "KQ": m.check.status,
            }
            for m in top_mems
        ]
        st.dataframe(pd.DataFrame(top_rows), use_container_width=True, hide_index=True)

        st.markdown(f"#### Bảng ứng suất max / min theo phân đoạn ({seg_choice})")
        seg_mems = [m for m in checked_mems if seg_choice == "Tất cả" or m.segment == seg_choice]
        seg_rows = [
            {
                "Thanh": m.id,
                "Đoạn": m.segment,
                "Loại": m.member_type,
                "Tiết diện": m.section_name,
                "L (m)": round(m.length_m, 2),
                "N_max (kN)": m.check.n_max_kn,
                "N_min (kN)": m.check.n_min_kn,
                "M_tư (kN·m)": round(max(m.check.m_max_knm, m.check.m_min_knm), 3),
                "σ_max (MPa)": m.check.sigma_max_mpa,
                "σ_min (MPa)": m.check.sigma_min_mpa,
                "λ_tt/[λ]": f"{m.check.lambda_tt:.1f}/{m.check.lambda_limit:.0f}",
                "φ": m.check.phi,
                "HSUD": m.check.hsud,
                "BL M16": m.check.bolts_m16,
                "KQ": m.check.status,
            }
            for m in seg_mems
        ]
        st.dataframe(pd.DataFrame(seg_rows), use_container_width=True, hide_index=True, height=280)

    # --- BẢNG GOM NHÓM THANH ĐỒNG DẠNG (ĐỐI XỨNG 4 MẶT: 4 / 8 THANH) ---
    manual_grp_ov = st.session_state.get("manual_group_overrides", {})
    sym_groups, mem_to_sym_group = build_symmetric_groups(t_model, member_group_overrides=manual_grp_ov)
    st.divider()
    g_hdr_c1, g_hdr_c2, g_hdr_c3 = st.columns([1.8, 1.1, 1.0])
    g_hdr_c1.markdown(
        f"#### 🧩 Bảng gom nhóm thanh đồng dạng ({len(t_model.members)} thanh → **{len(sym_groups)} nhóm** đối xứng 4/8 thanh)"
    )
    if g_hdr_c2.button("🪄 Tự chọn tiết diện theo nhóm", type="primary", use_container_width=True):
        sym_groups, grp_logs = auto_select_symmetric_groups(
            t_model,
            lib,
            max_iters=3,
            min_b_mm=min_b_opt,
            min_t_mm=min_t_opt,
            bolt_grade=bolt_grade,
            curve=curve,
        )
        if use_frame_3d:
            m_tu_map, base_m_map = solve_tower_frame_3d(
                t_model,
                lib,
                support_type=support_type,
                bolt_grade=bolt_grade,
                curve=curve,
                nodal_moments_knm=manual_moments_knm if manual_moments_knm else None,
            )
            st.session_state.base_moments_knm = base_m_map
            st.session_state.member_moments_knm = m_tu_map
            sym_groups, _ = build_symmetric_groups(t_model)
        st.session_state.group_opt_log = grp_logs
        st.session_state.members_df = pd.DataFrame(
            [
                {
                    "Nhóm": g.group_code,
                    "Thanh": g.member_ids_str,
                    "Loại thanh": g.member_type,
                    "Tiết diện": g.section_name.split(",")[0].strip(),
                    "L (m)": g.length_m,
                    "μ": next((mm.mu for mm in t_model.members if mm.id == g.governing_id), 1.0),
                    "N_max (kN)": g.n_max_kn,
                    "N_min (kN)": g.n_min_kn,
                    "M_tư max (kN·m)": g.m_tu_knm,
                    "M_tư min (kN·m)": g.m_tu_knm,
                    "TH kéo": t_model.config.load_case.split(" ")[0],
                    "TH nén": t_model.config.load_case.split(" ")[0],
                }
                for g in sym_groups
            ]
        )
        st.rerun()

    if g_hdr_c3.button("🔄 Đồng bộ [1]..[n] sang Báo cáo", use_container_width=True):
        grp_rows_sync = []
        for g in sym_groups:
            gov_m = next((mm for mm in t_model.members if mm.id == g.governing_id), None)
            if gov_m is None:
                continue
            grp_rows_sync.append(
                {
                    "Nhóm": g.group_code,
                    "Thanh": g.member_ids_str,
                    "Loại thanh": g.member_type,
                    "Tiết diện": gov_m.section_name,
                    "L (m)": g.length_m,
                    "μ": gov_m.mu,
                    "N_max (kN)": g.n_max_kn,
                    "N_min (kN)": g.n_min_kn,
                    "M_tư max (kN·m)": g.m_tu_knm,
                    "M_tư min (kN·m)": g.m_tu_knm,
                    "TH kéo": t_model.config.load_case.split(" ")[0],
                    "TH nén": t_model.config.load_case.split(" ")[0],
                }
            )
        st.session_state.members_df = pd.DataFrame(grp_rows_sync)
        st.success(f"Đã đẩy {len(grp_rows_sync)} nhóm đồng dạng sang Tab Kiểm tra & Xuất Báo cáo!")

    st.caption(
        "Tự động gom các thanh đối xứng quanh trục đứng `Z` (cùng đốt, loại thanh, cao độ `z`, khoảng cách tới tâm `r` và chiều dài `L`): "
        "ví dụ 4 thanh chính / giằng mặt bằng → **4 thanh/nhóm**, 8 thanh xiên đối xứng 4 mặt → **8 thanh/nhóm**. "
        "Nội lực hiển thị là **bao nguy hiểm nhất** của cả nhóm."
    )
    sym_table_rows = [
        {
            "Nhóm": g.group_code,
            "Đoạn": g.segment,
            "Loại thanh": g.member_type,
            "SL": g.count,
            "Các thanh trong nhóm": g.member_ids_str,
            "Tiết diện": g.section_name,
            "L (m)": g.length_m,
            "KL nhóm (kg)": g.total_weight_kg,
            "Thanh nguy hiểm": f"#{g.governing_id}",
            "N_max (kN)": g.n_max_kn,
            "N_min (kN)": g.n_min_kn,
            "M_tư (kN·m)": g.m_tu_knm,
            "σ_max (MPa)": g.sigma_max_mpa,
            "σ_min (MPa)": g.sigma_min_mpa,
            "λ_tt/[λ]": f"{g.lambda_tt:.1f}/{g.lambda_limit:.0f}",
            "φ": g.phi,
            "HSUD": g.hsud,
            "BL M16/20/24": f"{g.bolts_m16}/{g.bolts_m20}/{g.bolts_m24}",
            "KQ": g.status,
        }
        for g in sym_groups
    ]
    st.caption(
        "Kích trực tiếp vào **1 dòng nhóm** trong bảng bên trái để **mô hình 3D soi nhanh bên phải** hiện ngay các thanh thuộc nhóm đó "
        "(xanh ngọc = các thanh trong nhóm, cam = **thanh nguy hiểm nhất**). Nếu tự động gom nhầm, bạn có thể **chọn lại thanh & tiết diện** ngay bên dưới."
    )
    gp_left, gp_right = st.columns([1.45, 1.05], gap="medium")
    with gp_left:
        sym_event = st.dataframe(
            pd.DataFrame(sym_table_rows),
            use_container_width=True,
            hide_index=True,
            height=430,
            on_select="rerun",
            selection_mode="single-row",
            key="sym_groups_selector",
        )
    sel_rows = sym_event.selection.rows if sym_event and hasattr(sym_event, "selection") else []
    sel_idx = sel_rows[0] if sel_rows else 0
    if sel_idx >= len(sym_groups):
        sel_idx = 0
    sel_group = sym_groups[sel_idx] if sym_groups else None

    with gp_right:
        if sel_group is not None:
            fig_grp_preview = build_group_preview_3d_figure(
                t_model,
                group_code=sel_group.group_code,
                member_ids=sel_group.member_ids,
                governing_id=sel_group.governing_id,
                section_name=sel_group.section_name,
                dark_mode=dark_cad,
            )
            st.plotly_chart(fig_grp_preview, use_container_width=True)

    if sel_group is not None:
        with st.expander(
            f"✏️ Hiệu chỉnh thủ công nhóm {sel_group.group_code} ({sel_group.count} thanh: {sel_group.member_ids_str})",
            expanded=False,
        ):
            all_mem_ids = sorted(m.id for m in t_model.members)
            ef1, ef2 = st.columns([1.6, 1.0])
            new_mem_ids = ef1.multiselect(
                f"Chọn lại các thanh thuộc nhóm {sel_group.group_code} (thêm / bớt thanh)",
                options=all_mem_ids,
                default=sel_group.member_ids,
                key=f"edit_ids_{sel_group.group_code}",
            )
            cur_sec = sel_group.section_name.split(",")[0].strip()
            sec_idx = all_section_names.index(cur_sec) if cur_sec in all_section_names else 0
            new_grp_sec = ef2.selectbox(
                f"Đổi tiết diện chung cho nhóm {sel_group.group_code}",
                options=all_section_names,
                index=sec_idx,
                key=f"edit_sec_{sel_group.group_code}",
            )
            eb1, eb2, _ = st.columns([1.2, 1.2, 1.6])
            if eb1.button("✅ Lưu nhóm & tiết diện", type="primary", use_container_width=True, key=f"save_grp_{sel_group.group_code}"):
                ov = dict(st.session_state.get("manual_group_overrides", {}))
                # Thanh bị bỏ ra khỏi nhóm sẽ tách thành nhóm riêng để không bị mất
                old_set = set(sel_group.member_ids)
                new_set = set(new_mem_ids)
                for removed_id in old_set - new_set:
                    ov[removed_id] = f"[Tách-{removed_id}]"
                for mid in new_set:
                    ov[mid] = sel_group.group_code
                st.session_state.manual_group_overrides = ov

                for m in t_model.members:
                    if m.id in new_set:
                        m.section_name = new_grp_sec
                solve_tower_fem(t_model, lib, bolt_grade=bolt_grade, curve=curve)
                if use_frame_3d:
                    m_tu_map, base_m_map = solve_tower_frame_3d(
                        t_model,
                        lib,
                        support_type=support_type,
                        bolt_grade=bolt_grade,
                        curve=curve,
                        nodal_moments_knm=manual_moments_knm if manual_moments_knm else None,
                    )
                    st.session_state.base_moments_knm = base_m_map
                    st.session_state.member_moments_knm = m_tu_map
                st.rerun()

            if eb2.button("↩️ Khôi phục gom nhóm tự động", use_container_width=True, key="reset_grp_ov"):
                st.session_state.manual_group_overrides = {}
                st.rerun()

    if st.session_state.get("group_opt_log"):
        for ln in st.session_state.group_opt_log:
            st.caption(f"• {ln}")

# ==========================================================
# TAB 1B: PHÂN TÍCH DAO ĐỘNG RIÊNG 3D (MODE 1–10)
# ==========================================================
with tab_modal:
    st.subheader(f"Phân tích dao động riêng 3D — Tần số thứ 1 đến 10 ({t_model.config.preset_name})")
    st.caption(
        "Giải bài toán trị riêng tổng quát `K_ff · φ = ω² · M_ff · φ` (ma trận khối lượng tập trung lumped mass). "
        "Tự động cập nhật khi bạn thay đổi tiết diện thanh chính, tối ưu cột hoặc đổi mẫu cột ở Tab 3D."
    )

    mc1, mc2, mc3, mc4 = st.columns([1.0, 1.0, 1.0, 1.0])
    n_modes_req = int(mc1.number_input("Số dạng dao động cần tính", min_value=5, max_value=20, value=10, step=1))
    extra_m_pct = mc2.number_input("Bản mã + bulông (% KL)", min_value=0.0, max_value=40.0, value=22.0, step=1.0, help="Mặc định 22% = bản mã 15% + bulông 7%.")
    arm_extra_kg = mc3.number_input("KL sứ/dây thêm mỗi đầu xà (kg)", min_value=0.0, max_value=2000.0, value=0.0, step=50.0)
    mode_scale = mc4.number_input("Biên độ vẽ dạng dao động (m)", min_value=0.5, max_value=8.0, value=2.0, step=0.5)

    modal_res = run_modal_analysis(
        t_model,
        lib,
        n_modes=n_modes_req,
        extra_mass_pct=extra_m_pct,
        arm_extra_mass_kg=arm_extra_kg,
    )
    for w_msg in modal_res.warnings:
        st.warning(w_msg)

    if modal_res.modes:
        m1 = modal_res.modes[0]
        m2 = modal_res.modes[1] if len(modal_res.modes) > 1 else m1
        mk1, mk2, mk3, mk4, mk5 = st.columns(5)
        mk1.metric("Tần số f₁ (Mode 1)", f"{m1.freq_hz:.3f} Hz", delta=m1.dominant_type, delta_color="off")
        mk2.metric("Chu kỳ T₁ (Mode 1)", f"{m1.period_s:.4f} s")
        mk3.metric("Tần số f₂ (Mode 2)", f"{m2.freq_hz:.3f} Hz", delta=m2.dominant_type, delta_color="off")
        mk4.metric("Tổng khối lượng M", f"{modal_res.total_mass_kg:,.0f} kg", delta=f"{modal_res.total_mass_kg/1000:.2f} tấn", delta_color="off")
        mk5.metric("Tham gia KL (ΣX / ΣY)", f"{modal_res.sum_part_x_pct:.1f}% / {modal_res.sum_part_y_pct:.1f}%")

        # Bảng & Biểu đồ
        ml_col, mr_col = st.columns([1.25, 1.0], gap="medium")
        with ml_col:
            st.markdown("#### Bảng tần số & chu kỳ dao động riêng")
            modal_rows = [
                {
                    "Mode": mm.mode_no,
                    "Tần số f (Hz)": mm.freq_hz,
                    "Chu kỳ T (s)": mm.period_s,
                    "ω (rad/s)": mm.omega_rad_s,
                    "Tham gia X (%)": mm.part_x_pct,
                    "Tham gia Y (%)": mm.part_y_pct,
                    "Tham gia Z (%)": mm.part_z_pct,
                    "Chỉ số xoắn": mm.torsion_index,
                    "Dạng dao động": mm.dominant_type,
                }
                for mm in modal_res.modes
            ]
            st.dataframe(pd.DataFrame(modal_rows), hide_index=True, use_container_width=True)

            import plotly.graph_objects as _go
            fig_freq = _go.Figure(
                _go.Bar(
                    x=[f"Mode {mm.mode_no}" for mm in modal_res.modes],
                    y=[mm.freq_hz for mm in modal_res.modes],
                    marker=dict(color="#1E3A5F"),
                    text=[f"{mm.freq_hz:.2f} Hz" for mm in modal_res.modes],
                    textposition="outside",
                )
            )
            fig_freq.update_layout(
                title="Phổ tần số dao động riêng (Hz)",
                yaxis_title="Tần số f (Hz)",
                height=310,
                margin=dict(l=10, r=10, t=40, b=30),
            )
            st.plotly_chart(fig_freq, use_container_width=True)

        with mr_col:
            mode_opts = [f"Mode {mm.mode_no} — f={mm.freq_hz:.3f} Hz ({mm.dominant_type})" for mm in modal_res.modes]
            sel_mode_idx = st.selectbox("Chọn Mode để xem dạng dao động 3D", range(len(mode_opts)), format_func=lambda i: mode_opts[i], index=0)
            sel_mm = modal_res.modes[sel_mode_idx]
            fig_mode = build_mode_shape_3d_figure(
                t_model,
                sel_mm.mode_shape,
                sel_mm.mode_no,
                sel_mm.freq_hz,
                sel_mm.period_s,
                sel_mm.dominant_type,
                scale_m=mode_scale,
                dark_mode=dark_cad,
            )
            st.plotly_chart(fig_mode, use_container_width=True)


# ==========================================================
# TAB 1: GÁN TẢI & TỔ HỢP BAO NỘI LỰC (theo mẫu D242-70new)
# ==========================================================
with tab_loads:
    st.subheader(f"Gán tải trọng đầu xà & Tổ hợp tải ({t_model.config.preset_name})")

    # --- KHỐI TÍNH TOÁN GIÓ THEO TCVN 2737:2023 ---
    with st.expander("🌪️ Tính tải trọng gió theo địa điểm & vùng gió (TCVN 2737:2023) → Gán thẳng vào FEM", expanded=True):
        w_c1, w_c2, w_c3, w_c4 = st.columns([1.45, 0.85, 0.95, 0.85])
        loc_name = w_c1.selectbox("Địa điểm / Tỉnh thành", list(LOCATION_PRESETS.keys()), index=0)
        def_zone, def_terrain, loc_note = LOCATION_PRESETS[loc_name]
        zone_keys = list(WIND_ZONES.keys())
        sel_zone = w_c2.selectbox("Vùng gió", zone_keys, index=zone_keys.index(def_zone))
        terr_keys = list(TERRAIN_PARAMS.keys())
        sel_terrain = w_c3.selectbox("Địa hình", terr_keys, index=terr_keys.index(def_terrain))
        w0_val = float(WIND_ZONES[sel_zone]["w0_kpa"])
        v3s_val = float(WIND_ZONES[sel_zone]["v3s_ms"])
        w_c4.metric("W₀ (kPa)", f"{w0_val:.2f}", delta=f"{v3s_val:.1f} m/s", delta_color="off")

        p_c1, p_c2, p_c3, p_c4, p_c5 = st.columns(5)
        wind_span = p_c1.number_input("Khoảng cột gió Lg (m)", 50.0, 800.0, 350.0, step=10.0)
        d_gw = p_c2.number_input("d DCS/OPGW (mm)", 6.0, 25.0, 11.4, step=0.2)
        d_phase = p_c3.number_input("d dây pha (mm)", 10.0, 40.0, 21.6, step=0.2)
        n_bundle = int(p_c4.selectbox("Số dây/pha", [1, 2], index=0))
        gamma_w2737 = p_c5.number_input("Hệ số γf (2737:2023)", 1.0, 2.5, 2.1, step=0.05)

        wind_spec = WindSpec2737(
            location=loc_name,
            zone=sel_zone,
            terrain=sel_terrain,
            w0_kpa=w0_val,
            gamma_f=gamma_w2737,
            wind_span_m=wind_span,
            d_gw_mm=d_gw,
            d_phase_mm=d_phase,
            n_bundle_phase=n_bundle,
        )
        st.session_state.wind_spec_2737 = wind_spec
        st.caption(
            f"📍 {loc_note} | {TERRAIN_PARAMS[sel_terrain]['desc']} | "
            f"Công thức: `W_tt = γ_f × W_0 × k(z_e) × G_f` *(đối chiếu đúng quận/huyện theo QCVN 02:2022/BXD khi lập hồ sơ chính thức)*."
        )

        wb_col, wtbl_col = st.columns([1.0, 2.2])
        if wb_col.button("🌪️ Tính lực gió & Gán vào sơ đồ FEM", type="primary", use_container_width=True):
            t_model.config.w0_kpa = w0_val
            # Đảm bảo arm_loads_df đã khởi tạo trước khi cập nhật
            arm_labels_tmp = tuple(n.label for n in t_model.nodes if n.is_arm_tip)
            if st.session_state.get("arm_load_key") != (t_model.config.preset_name, arm_labels_tmp):
                cur_arms = build_default_arm_loads(t_model)
                def_combos = build_default_combinations(t_model)
                st.session_state.combos_df = pd.DataFrame(
                    [
                        {
                            "Bật": c.enabled,
                            "Mã": c.code,
                            "Tên tổ hợp (theo D242-70new)": c.name,
                            "γ_TLBT": c.gamma_tlbt,
                            "γ_Gió": c.gamma_wind,
                            "wx": c.wx,
                            "wy": c.wy,
                            "Xà đứt dây": c.broken_arm_label,
                            "1 bên": c.one_side_only,
                        }
                        for c in def_combos
                    ]
                )
                st.session_state.arm_load_key = (t_model.config.preset_name, arm_labels_tmp)
            else:
                cur_arms = [
                    ArmLoadInput(
                        node_id=int(r["node_id"]),
                        label=str(r["Đầu xà"]),
                        fx_wind_kn=float(r["Fx gió dây (kN)"]),
                        fz_vert_kn=float(r["Fz trọng lượng (kN)"]),
                        fy_broken_kn=float(r["Fy đứt dây (kN)"]),
                        gamma_f=float(r["Hệ số γf"]),
                    )
                    for _, r in st.session_state.arm_loads_df.iterrows()
                ]
            new_arms = apply_wind_2737_to_arm_loads(t_model, cur_arms, wind_spec)
            st.session_state.arm_loads_df = pd.DataFrame(
                [
                    {
                        "node_id": a.node_id,
                        "Đầu xà": a.label,
                        "Fx gió dây (kN)": a.fx_wind_kn,
                        "Fz trọng lượng (kN)": a.fz_vert_kn,
                        "Fy đứt dây (kN)": a.fy_broken_kn,
                        "Hệ số γf": a.gamma_f,
                    }
                    for a in new_arms
                ]
            )
            combo_objs = [
                LoadComboSpec(
                    code=str(r["Mã"]),
                    name=str(r["Tên tổ hợp (theo D242-70new)"]),
                    enabled=bool(r["Bật"]),
                    gamma_tlbt=float(r["γ_TLBT"]),
                    gamma_wind=float(r["γ_Gió"]),
                    wx=float(r["wx"]),
                    wy=float(r["wy"]),
                    broken_arm_label=str(r["Xà đứt dây"] or ""),
                    one_side_only=bool(r["1 bên"]),
                )
                for _, r in st.session_state.combos_df.iterrows()
            ]
            env = run_envelope_analysis(
                t_model, lib, new_arms, combo_objs, bolt_grade=bolt_grade, curve=curve, wind_spec=wind_spec
            )
            st.session_state.env_result = env
            for m in t_model.members:
                chk = env.member_checks[m.id]
                m.check = chk
                m.axial_kn = chk.n_max_kn if abs(chk.sigma_max_mpa) >= abs(chk.sigma_min_mpa) else chk.n_min_kn
            # Đồng bộ ngay sang bảng Kiểm tra, BOQ & Báo cáo để khối lượng thép luôn khớp 100%
            st.session_state.members_df = pd.DataFrame(
                [
                    {
                        "Nhóm": env.member_checks[m.id].group_id,
                        "Thanh": env.member_checks[m.id].member_name,
                        "Loại thanh": env.member_checks[m.id].member_type,
                        "Tiết diện": env.member_checks[m.id].section_name,
                        "L (m)": env.member_checks[m.id].length_m,
                        "μ": env.member_checks[m.id].mu,
                        "N_max (kN)": env.member_checks[m.id].n_max_kn,
                        "N_min (kN)": env.member_checks[m.id].n_min_kn,
                        "TH kéo": env.member_checks[m.id].th_max,
                        "TH nén": env.member_checks[m.id].th_min,
                    }
                    for m in t_model.members
                ]
            )
            st.session_state.last_wind_msg = (
                f"Đã tính gió Vùng {sel_zone} (Địa hình {sel_terrain}, W₀={w0_val} kPa) "
                "và đồng bộ bao nội lực lên FEM 3D + Báo cáo!"
            )
            st.rerun()

        if "last_wind_msg" in st.session_state:
            st.success(st.session_state.last_wind_msg)

        panel_wind_rows = compute_panel_wind_table_2737(t_model, wind_spec)
        with wtbl_col:
            st.caption(f"Bảng gió thân cột tính nhanh — **TCVN 2737:2023** (tổng ngang thân: **{sum(r['F_gió (kN)'] for r in panel_wind_rows):.1f} kN**):")
            st.dataframe(pd.DataFrame(panel_wind_rows), hide_index=True, use_container_width=True, height=195)

    st.caption(
        "Quy ước đơn vị: **kN** (1 tấn lực `T ≈ 9.81 kN`). "
        "Phần mềm tự cộng **TLBT** thực tế của từng thanh thép + **Gió thân cột** theo từng đốt, "
        "giải FEM 3D cho **tất cả tổ hợp `CB` đang bật** và lọc ra bao nội lực `(N_max, N_min)` nguy hiểm nhất."
    )

    arm_labels_now = tuple(n.label for n in t_model.nodes if n.is_arm_tip)
    if st.session_state.get("arm_load_key") != (t_model.config.preset_name, arm_labels_now):
        def_arms = build_default_arm_loads(t_model)
        st.session_state.arm_loads_df = pd.DataFrame(
            [
                {
                    "node_id": a.node_id,
                    "Đầu xà": a.label,
                    "Fx gió dây (kN)": a.fx_wind_kn,
                    "Fz trọng lượng (kN)": a.fz_vert_kn,
                    "Fy đứt dây (kN)": a.fy_broken_kn,
                    "Hệ số γf": a.gamma_f,
                }
                for a in def_arms
            ]
        )
        def_combos = build_default_combinations(t_model)
        st.session_state.combos_df = pd.DataFrame(
            [
                {
                    "Bật": c.enabled,
                    "Mã": c.code,
                    "Tên tổ hợp (theo D242-70new)": c.name,
                    "γ_TLBT": c.gamma_tlbt,
                    "γ_Gió": c.gamma_wind,
                    "wx": c.wx,
                    "wy": c.wy,
                    "Xà đứt dây": c.broken_arm_label,
                    "1 bên": c.one_side_only,
                }
                for c in def_combos
            ]
        )
        st.session_state.arm_load_key = (t_model.config.preset_name, arm_labels_now)

    lc_left, lc_right = st.columns([1.0, 1.35], gap="medium")
    with lc_left:
        st.markdown("#### 1. Tải trọng tại các đầu xà (kN)")
        edited_arms = st.data_editor(
            st.session_state.arm_loads_df,
            hide_index=True,
            use_container_width=True,
            disabled=["node_id", "Đầu xà"],
            column_config={
                "node_id": None,
                "Fx gió dây (kN)": st.column_config.NumberColumn(format="%.1f"),
                "Fz trọng lượng (kN)": st.column_config.NumberColumn(format="%.1f"),
                "Fy đứt dây (kN)": st.column_config.NumberColumn(format="%.1f"),
                "Hệ số γf": st.column_config.NumberColumn(format="%.2f", min_value=0.5, max_value=2.0),
            },
        )
        st.session_state.arm_loads_df = edited_arms

    with lc_right:
        st.markdown("#### 2. Bảng Tổ hợp tải trọng (`CB1`–`CB8`)")
        edited_combos = st.data_editor(
            st.session_state.combos_df,
            hide_index=True,
            use_container_width=True,
            disabled=["Mã"],
            column_config={
                "γ_TLBT": st.column_config.NumberColumn(format="%.2f"),
                "γ_Gió": st.column_config.NumberColumn(format="%.2f"),
                "wx": st.column_config.NumberColumn(format="%.3f"),
                "wy": st.column_config.NumberColumn(format="%.3f"),
                "Xà đứt dây": st.column_config.SelectboxColumn(options=[""] + list(arm_labels_now)),
            },
        )
        st.session_state.combos_df = edited_combos

    run_btn_col, push_btn_col, _ = st.columns([1.3, 1.4, 2.0])
    if run_btn_col.button("🚀 Chạy bao nội lực (Envelope FEM)", type="primary", use_container_width=True):
        arm_objs = [
            ArmLoadInput(
                node_id=int(r["node_id"]),
                label=str(r["Đầu xà"]),
                fx_wind_kn=float(r["Fx gió dây (kN)"]),
                fz_vert_kn=float(r["Fz trọng lượng (kN)"]),
                fy_broken_kn=float(r["Fy đứt dây (kN)"]),
                gamma_f=float(r["Hệ số γf"]),
            )
            for _, r in st.session_state.arm_loads_df.iterrows()
        ]
        combo_objs = [
            LoadComboSpec(
                code=str(r["Mã"]),
                name=str(r["Tên tổ hợp (theo D242-70new)"]),
                enabled=bool(r["Bật"]),
                gamma_tlbt=float(r["γ_TLBT"]),
                gamma_wind=float(r["γ_Gió"]),
                wx=float(r["wx"]),
                wy=float(r["wy"]),
                broken_arm_label=str(r["Xà đứt dây"] or ""),
                one_side_only=bool(r["1 bên"]),
            )
            for _, r in st.session_state.combos_df.iterrows()
        ]
        try:
            env = run_envelope_analysis(
                t_model,
                lib,
                arm_objs,
                combo_objs,
                bolt_grade=bolt_grade,
                curve=curve,
                wind_spec=st.session_state.get("wind_spec_2737"),
            )
            st.session_state.env_result = env
            # Cập nhật luôn màu HSUD trên mô hình 3D theo bao nội lực!
            for m in t_model.members:
                chk = env.member_checks[m.id]
                m.check = chk
                m.axial_kn = chk.n_max_kn if abs(chk.sigma_max_mpa) >= abs(chk.sigma_min_mpa) else chk.n_min_kn
            st.session_state.members_df = pd.DataFrame(
                [
                    {
                        "Nhóm": env.member_checks[m.id].group_id,
                        "Thanh": env.member_checks[m.id].member_name,
                        "Loại thanh": env.member_checks[m.id].member_type,
                        "Tiết diện": env.member_checks[m.id].section_name,
                        "L (m)": env.member_checks[m.id].length_m,
                        "μ": env.member_checks[m.id].mu,
                        "N_max (kN)": env.member_checks[m.id].n_max_kn,
                        "N_min (kN)": env.member_checks[m.id].n_min_kn,
                        "TH kéo": env.member_checks[m.id].th_max,
                        "TH nén": env.member_checks[m.id].th_min,
                    }
                    for m in t_model.members
                ]
            )
            st.session_state.last_env_msg = f"Đã giải xong bao nội lực từ {len(env.combo_codes)} tổ hợp: {', '.join(env.combo_codes)} và đồng bộ sang Báo cáo!"
            st.rerun()
        except Exception as exc:
            st.error(f"Lỗi giải tổ hợp: {exc}")

    if "last_env_msg" in st.session_state:
        st.success(st.session_state.last_env_msg)

    if "env_result" in st.session_state:
        env = st.session_state.env_result
        if push_btn_col.button("📥 Đẩy bao nội lực sang Báo cáo", use_container_width=True):
            env_rows = []
            for m in t_model.members:
                chk = env.member_checks[m.id]
                env_rows.append(
                    {
                        "Nhóm": chk.group_id,
                        "Thanh": chk.member_name,
                        "Loại thanh": chk.member_type,
                        "Tiết diện": chk.section_name,
                        "L (m)": chk.length_m,
                        "μ": chk.mu,
                        "N_max (kN)": chk.n_max_kn,
                        "N_min (kN)": chk.n_min_kn,
                        "TH kéo": chk.th_max,
                        "TH nén": chk.th_min,
                    }
                )
            st.session_state.members_df = pd.DataFrame(env_rows)
            st.success(f"Đã đẩy {len(env_rows)} thanh (đầy đủ TH kéo/nén nguy hiểm) sang Tab Kiểm tra & Xuất Báo cáo!")

        st.divider()
        e1, e2 = st.columns(2, gap="medium")
        with e1:
            st.markdown("#### Phản lực chân móng bao cực trị (kN)")
            st.dataframe(pd.DataFrame(env.leg_reactions_envelope), hide_index=True, use_container_width=True)
        with e2:
            st.markdown("#### Chuyển vị đỉnh & số thanh chi phối theo từng `CB`")
            cb_summary = [
                {
                    "Tổ hợp": code,
                    "Chuyển vị đỉnh (mm)": env.max_deflections_mm.get(code, 0.0),
                    "Giới hạn [H/80] (mm)": round(t_model.config.total_height_m * 1000.0 / 80.0, 0),
                    "Số thanh chi phối": env.governing_combo_counts.get(code, 0),
                }
                for code in env.combo_codes
            ]
            st.dataframe(pd.DataFrame(cb_summary), hide_index=True, use_container_width=True)


# ==========================================================
# TAB 2: KIỂM TRA & CHỌN TIẾT DIỆN
# ==========================================================
with tab_check:
    col_left, col_right = st.columns([1.15, 1.85], gap="large")

    with col_left:
        st.subheader("Kiểm tra nhanh 1 thanh")
        with st.container(border=True):
            c1, c2 = st.columns(2)
            m_type = c1.selectbox("Loại thanh", list(MEMBER_TYPE_SLENDERNESS.keys()), index=0)
            m_sec = c2.selectbox("Tiết diện thử", all_section_names, index=all_section_names.index("HL200x20"))

            c3, c4 = st.columns(2)
            m_len = c3.number_input("Chiều dài L (m)", min_value=0.1, max_value=20.0, value=1.8, step=0.1)
            m_mu = c4.number_input("Hệ số μ", min_value=0.5, max_value=2.0, value=1.0, step=0.05)

            c5, c6 = st.columns(2)
            m_nmax = c5.number_input("Lực kéo N_max (kN)", min_value=0.0, value=950.0, step=10.0)
            m_nmin = c6.number_input("Lực nén N_min (kN, âm)", max_value=0.0, value=-1450.0, step=10.0)

            quick_inp = MemberInput("Q", "Quick", m_type, m_sec, m_len, m_mu, m_nmax, m_nmin, "CB1", "CB5", "", gamma_c, bolt_grade, curve)
            qr = check_member(quick_inp, lib)

            badge = "✅ ĐẠT" if qr.status == "ĐẠT" else f"❌ KHÔNG ĐẠT ({qr.note})"
            st.markdown(f"**Kết quả:** {badge} &nbsp;|&nbsp; Mác `{qr.steel_grade}` (`f = {qr.f_mpa:.1f} MPa`)")

            r1, r2, r3 = st.columns(3)
            r1.metric("λ_tt / [λ_gh]", f"{qr.lambda_tt:.1f} / {qr.lambda_limit:.0f}")
            r2.metric("Hệ số φ", f"{qr.phi:.3f}")
            r3.metric("HSUD", f"{qr.hsud:.3f}")

            st.caption(
                f"• Ứng suất kéo σ_max: **{qr.sigma_max_mpa:.2f} MPa** ({qr.sigma_max_kgf_cm2:.1f} kgf/cm²)\n"
                f"• Ứng suất nén σ_min: **{qr.sigma_min_mpa:.2f} MPa** ({qr.sigma_min_kgf_cm2:.1f} kgf/cm²)\n"
                f"• Bu lông tối thiểu ({bolt_grade}): **M16: {qr.bolts_m16}** | **M20: {qr.bolts_m20}** | **M24: {qr.bolts_m24}**"
            )

            best_l, _ = auto_select_section(quick_inp, lib, allowed_series=("L",))
            best_hl, _ = auto_select_section(quick_inp, lib, allowed_series=("HL",))
            st.markdown("**💡 Gợi ý tiết diện nhẹ nhất:**")
            g1, g2 = st.columns(2)
            if best_l:
                g1.success(f"Thép L: **{best_l.section_name}**\nHSUD={best_l.hsud:.3f} | {best_l.weight_kg:.1f} kg")
            else:
                g1.warning("Thép L: Không có tiết diện đạt")
            if best_hl:
                g2.success(f"Thép HL: **{best_hl.section_name}**\nHSUD={best_hl.hsud:.3f} | {best_hl.weight_kg:.1f} kg")
            else:
                g2.warning("Thép HL: Không có tiết diện đạt")

    with col_right:
        st.subheader("Bảng kiểm tra hàng loạt (có thể sửa trực tiếp)")
        btn_c1, btn_c2, _ = st.columns([1.2, 1.0, 1.8])
        if btn_c1.button("🪄 Tự động tối ưu tất cả", type="primary", use_container_width=True):
            evn_mins = {
                "Thanh chính": (90.0, 6.0),
                "Thanh xà nén": (65.0, 5.0),
                "Thanh xà kéo": (60.0, 5.0),
                "Thanh xiên gối": (50.0, 4.0),
                "Thanh xiên": (50.0, 4.0),
                "Thanh phụ": (45.0, 4.0),
            }
            # Đồng nhất theo nhóm (Nhóm/Đoạn, Loại thanh) đúng chuẩn EVN
            grp_map: dict[tuple[str, str], list[MemberInput]] = {}
            for inp in current_inputs:
                grp_map.setdefault((inp.group_id, inp.member_type), []).append(inp)

            chosen_sec_by_grp: dict[tuple[str, str], str] = {}
            for (gid, mtype), g_items in grp_map.items():
                b_min, t_min = evn_mins.get(mtype, (45.0, 4.0))
                rep = MemberInput(
                    group_id=gid,
                    member_name="GRP",
                    member_type=mtype,
                    section_name=g_items[0].section_name,
                    length_m=max(x.length_m for x in g_items),
                    mu=max(x.mu for x in g_items),
                    n_max_kn=max(x.n_max_kn for x in g_items),
                    n_min_kn=min(x.n_min_kn for x in g_items),
                    gamma_c=gamma_c,
                    bolt_grade=bolt_grade,
                    curve=curve,
                )
                best, _ = auto_select_section(
                    rep, lib, allowed_series=("L", "HL"), max_hsud=0.95, min_b_mm=b_min, min_t_mm=t_min
                )
                if best:
                    chosen_sec_by_grp[(gid, mtype)] = best.section_name

            updated_rows = []
            for inp in current_inputs:
                sec_choose = chosen_sec_by_grp.get((inp.group_id, inp.member_type), inp.section_name)
                updated_rows.append(
                    {
                        "Nhóm": inp.group_id,
                        "Thanh": inp.member_name,
                        "Loại thanh": inp.member_type,
                        "Tiết diện": sec_choose,
                        "L (m)": inp.length_m,
                        "μ": inp.mu,
                        "N_max (kN)": inp.n_max_kn,
                        "N_min (kN)": inp.n_min_kn,
                        "TH kéo": inp.th_max,
                        "TH nén": inp.th_min,
                    }
                )
            st.session_state.members_df = pd.DataFrame(updated_rows)
            # Nếu danh sách thanh trùng với mô hình 3D đang mở -> đồng bộ ngược lại 3D và giải lại FEM
            if "tower_model" in st.session_state and len(updated_rows) == len(st.session_state.tower_model.members):
                tm_sync = st.session_state.tower_model
                sec_by_id = {str(r["Thanh"]): str(r["Tiết diện"]) for r in updated_rows}
                for m in tm_sync.members:
                    if str(m.id) in sec_by_id:
                        m.section_name = sec_by_id[str(m.id)]
                solve_tower_fem(tm_sync, lib, bolt_grade=bolt_grade, curve=curve)
            st.rerun()

        if btn_c2.button("🔄 Nạp lại mẫu D242-70new", use_container_width=True):
            sample = get_sample_d242_members()
            st.session_state.members_df = pd.DataFrame(
                [
                    {
                        "Nhóm": m.group_id,
                        "Thanh": m.member_name,
                        "Loại thanh": m.member_type,
                        "Tiết diện": m.section_name,
                        "L (m)": m.length_m,
                        "μ": m.mu,
                        "N_max (kN)": m.n_max_kn,
                        "N_min (kN)": m.n_min_kn,
                        "TH kéo": m.th_max,
                        "TH nén": m.th_min,
                    }
                    for m in sample
                ]
            )
            st.rerun()

        edited_df = st.data_editor(
            st.session_state.members_df,
            num_rows="dynamic",
            use_container_width=True,
            hide_index=True,
            column_config={
                "Loại thanh": st.column_config.SelectboxColumn(options=list(MEMBER_TYPE_SLENDERNESS.keys())),
                "Tiết diện": st.column_config.SelectboxColumn(options=all_section_names),
                "L (m)": st.column_config.NumberColumn(format="%.2f", min_value=0.1),
                "μ": st.column_config.NumberColumn(format="%.2f", min_value=0.5, max_value=2.0),
                "N_max (kN)": st.column_config.NumberColumn(format="%.1f"),
                "N_min (kN)": st.column_config.NumberColumn(format="%.1f"),
            },
        )
        if not edited_df.equals(st.session_state.members_df):
            st.session_state.members_df = edited_df
            st.rerun()

    st.divider()
    st.subheader("Kết quả kiểm tra chi tiết (TCVN 5575:2024)")
    res_df = results_to_dataframe(current_results)
    display_cols = [
        "Nhóm", "Thanh", "Loại thanh", "Tiết diện", "Mác thép",
        "A (cm²)", "r_min (cm)", "L_tt (cm)", "λ_tt", "[λ_gh]", "φ",
        "N_max (kN)", "M_tư max (kN·m)", "N_min (kN)", "M_tư min (kN·m)", "σ_max (MPa)", "σ_min (MPa)", "HSUD",
    ]
    if show_secondary:
        display_cols += ["N_max (kgf)", "M_tư max (kg·cm)", "N_min (kgf)", "M_tư min (kg·cm)", "σ_max (kgf/cm²)", "σ_min (kgf/cm²)"]
    display_cols += ["BL M16", "BL M20", "BL M24", "KL (kg)", "Kết luận", "Ghi chú"]

    st.dataframe(res_df[display_cols], use_container_width=True, hide_index=True)

# ==========================================================
# TAB 2: THƯ VIỆN THÉP L & HL
# ==========================================================
with tab_lib:
    st.subheader("Tra cứu & Cập nhật thư viện tiết diện thép góc đều cạnh")

    with st.expander("➕ Thêm / Sửa / Xóa tiết diện thép hình (lưu vĩnh viễn)", expanded=False):
        lc1, lc2, lc3, lc4, lc5 = st.columns([0.85, 0.85, 0.85, 1.0, 1.45])
        new_series = lc1.selectbox("Nhóm thép", ["L", "HL"], index=0, key="lib_new_series")
        new_b = lc2.number_input("Bề rộng cánh b (mm)", min_value=20.0, max_value=400.0, value=130.0, step=5.0, key="lib_new_b")
        new_t = lc3.number_input("Chiều dày t (mm)", min_value=2.0, max_value=50.0, value=10.0, step=1.0, key="lib_new_t")
        grade_opts = l_grades if new_series == "L" else hl_grades
        new_grade = lc4.selectbox("Mác thép", grade_opts, index=0, key="lib_new_grade")
        new_note = lc5.text_input("Ghi chú", value="Tiết diện tùy chỉnh", key="lib_new_note")

        if new_t >= new_b:
            st.error("Chiều dày t phải nhỏ hơn bề rộng cánh b.")
        else:
            preview_sec = Section.from_angle(new_series, new_b, new_t, steel_grade=new_grade, note=new_note)
            st.caption(
                f"Xem trước **{preview_sec.name}** ({preview_sec.steel_grade}): "
                f"`A = {preview_sec.area_cm2:.2f} cm²` | `KL = {preview_sec.weight_kg_m:.2f} kg/m` | "
                f"`I_x = {preview_sec.ix_cm4:.2f} cm⁴` | `r_min = {preview_sec.rmin_cm:.2f} cm`"
            )
            ab1, ab2, ab3, ab4 = st.columns([1.2, 1.3, 0.9, 1.0])
            if ab1.button("💾 Lưu / Cập nhật tiết diện", type="primary", use_container_width=True):
                save_custom_section(preview_sec)
                load_library.clear()
                st.success(f"Đã lưu tiết diện **{preview_sec.name}** vào thư viện!")
                st.rerun()

            del_name = ab2.selectbox("Chọn tiết diện để xóa", all_section_names, key="lib_del_sec")
            if ab3.button("🗑️ Xóa tiết diện", use_container_width=True):
                used_in_3d = any(m.section_name == del_name for m in st.session_state.get("tower_model", generate_tower_model(TowerConfig())).members) if "tower_model" in st.session_state else False
                if used_in_3d:
                    st.warning(f"Không thể xóa **{del_name}** vì đang được dùng trên mô hình 3D. Hãy đổi tiết diện thanh trước.")
                else:
                    delete_custom_section(del_name)
                    load_library.clear()
                    st.success(f"Đã xóa **{del_name}** khỏi thư viện.")
                    st.rerun()

            if ab4.button("↩️ Khôi phục mặc định", use_container_width=True):
                reset_custom_sections()
                load_library.clear()
                st.success("Đã khôi phục toàn bộ thư viện thép mặc định.")
                st.rerun()

    f1, f2, f3 = st.columns([1, 1, 2])
    series_filter = f1.radio("Nhóm thép", ["Tất cả", "L (thép thường)", "HL (cường độ cao)"], horizontal=True)
    min_b = f2.number_input("Cánh tối thiểu b (mm)", min_value=0, max_value=250, value=0, step=5)
    search_txt = f3.text_input("Tìm nhanh tên tiết diện", placeholder="VD: 200, L65, HL150...")

    sel_series = None
    if series_filter.startswith("L "):
        sel_series = "L"
    elif series_filter.startswith("HL"):
        sel_series = "HL"

    sec_list = [
        s.to_dict()
        for s in lib.all(series=sel_series)
        if s.b_mm >= min_b and (not search_txt or search_txt.strip().upper() in s.name.upper())
    ]
    st.dataframe(pd.DataFrame(sec_list), use_container_width=True, hide_index=True)

    c_mat, c_bolt = st.columns(2)
    with c_mat:
        st.markdown("#### Bảng mác thép (TCVN 5575:2024)")
        g_rows = []
        for g in STEEL_GRADES.values():
            for b in g.bands:
                g_rows.append(
                    {
                        "Mác": g.code,
                        "Nhóm": g.prefix,
                        "t ≤ (mm)": b.t_max_mm,
                        "fy (MPa)": b.fy_mpa,
                        "fu (MPa)": b.fu_mpa,
                        "f (MPa)": b.f_mpa,
                        "f (kgf/cm²)": round(b.f_mpa * 10.1972, 0),
                    }
                )
        st.dataframe(pd.DataFrame(g_rows), use_container_width=True, hide_index=True)

    with c_bolt:
        st.markdown(f"#### Bảng bu lông cấp {bolt_grade}")
        bg = BOLT_GRADES[bolt_grade]
        b_rows = []
        for spec in BOLT_SPECS.values():
            nvb = spec.shear_capacity_kn(bg, 1)
            b_rows.append(
                {
                    "Bu lông": spec.name,
                    "d (mm)": spec.diameter_mm,
                    "Lỗ (mm)": spec.hole_diameter_mm,
                    "A (mm²)": spec.area_mm2,
                    "N_vb 1 mặt (kN)": round(nvb, 2),
                    "N_vb (kgf)": round(nvb * 101.972, 0),
                }
            )
        st.dataframe(pd.DataFrame(b_rows), use_container_width=True, hide_index=True)

# ==========================================================
# TAB 3: XUẤT BÁO CÁO
# ==========================================================
with tab_report:
    st.subheader("Xuất thuyết minh & bảng tính kiểm tra")

    # Chuẩn bị bảng Chuyển vị & Phản lực chân cột từ mô hình 3D / Bao nội lực
    tm_rep = st.session_state.get("tower_model")
    deflection_rows = []
    reaction_rows = []
    if tm_rep is not None:
        h_lim = round(tm_rep.config.total_height_m * 1000.0 / 80.0, 0)
        if "env_result" in st.session_state:
            env_r = st.session_state.env_result
            for code in env_r.combo_codes:
                d_val = env_r.max_deflections_mm.get(code, 0.0)
                deflection_rows.append(
                    {
                        "Tổ hợp": code,
                        "Chuyển vị đỉnh (mm)": d_val,
                        "Giới hạn [H/80] (mm)": h_lim,
                        "Tỷ số Δ/[H/80]": round(d_val / h_lim, 3) if h_lim else 0.0,
                        "Kết luận": "ĐẠT" if d_val <= h_lim else "KHÔNG ĐẠT",
                    }
                )
            for rr in env_r.leg_reactions_envelope:
                reaction_rows.append(
                    {
                        **rr,
                        "Nén max (kgf)": round(float(rr["Nén max (kN)"]) * 101.972, 0),
                        "Nhổ max (kgf)": round(float(rr["Nhổ max (kN)"]) * 101.972, 0),
                    }
                )
        else:
            d_top = round(tm_rep.max_top_deflection_mm, 1)
            deflection_rows.append(
                {
                    "Tổ hợp": tm_rep.config.load_case.split(" ")[0],
                    "Chuyển vị đỉnh (mm)": d_top,
                    "Giới hạn [H/80] (mm)": h_lim,
                    "Tỷ số Δ/[H/80]": round(d_top / h_lim, 3) if h_lim else 0.0,
                    "Kết luận": "ĐẠT" if d_top <= h_lim else "KHÔNG ĐẠT",
                }
            )
            for nid, (rx, ry, rz) in tm_rep.reactions_kn.items():
                nd = tm_rep.nodes[nid]
                reaction_rows.append(
                    {
                        "Chân móng": nd.label,
                        "Tọa độ (x, y)": f"({nd.x:.1f}, {nd.y:.1f})",
                        "Rx (kN)": round(rx, 1),
                        "Ry (kN)": round(ry, 1),
                        "Rz (kN)": round(rz, 1),
                        "Rz (kgf)": round(rz * 101.972, 0),
                        "Trạng thái": "Nén" if rz >= 0 else "Nhổ",
                    }
                )

        if abs(total_kg - tm_rep.total_weight_kg) > 5.0:
            st.warning(
                f"Lưu ý: Bảng báo cáo đang là **{total_kg:,.1f} kg**, còn mô hình 3D hiện tại là **{tm_rep.total_weight_kg:,.1f} kg**. "
                "Hãy bấm **'Đẩy kết quả 3D sang Xuất Báo cáo'** hoặc **'Tự động tối ưu tất cả'** để đồng bộ 100%."
            )

    # --- BẢNG KIỂM TRA THEO NHÓM ĐỒNG DẠNG (LẤY THANH NGUY HIỂM NHẤT) ---
    group_check_rows = []
    if tm_rep is not None:
        rep_groups, _ = build_symmetric_groups(
            tm_rep, member_group_overrides=st.session_state.get("manual_group_overrides", {})
        )
        for g in rep_groups:
            group_check_rows.append(
                {
                    "Nhóm": g.group_code,
                    "Đoạn": g.segment,
                    "Loại thanh": g.member_type,
                    "SL": g.count,
                    "Các thanh trong nhóm": g.member_ids_str,
                    "Thanh nguy hiểm": f"#{g.governing_id}",
                    "Tiết diện": g.section_name,
                    "L (m)": g.length_m,
                    "N_max (kN)": g.n_max_kn,
                    "N_min (kN)": g.n_min_kn,
                    "M_tư (kN·m)": g.m_tu_knm,
                    "σ_max (MPa)": g.sigma_max_mpa,
                    "σ_min (MPa)": g.sigma_min_mpa,
                    "λ_tt/[λ]": f"{g.lambda_tt:.1f}/{g.lambda_limit:.0f}",
                    "φ": g.phi,
                    "HSUD": g.hsud,
                    "BL M16/20/24": f"{g.bolts_m16}/{g.bolts_m20}/{g.bolts_m24}",
                    "KL nhóm (kg)": g.total_weight_kg,
                    "KQ": g.status,
                }
            )
        with st.expander(
            f"🧩 Bảng kiểm tra theo nhóm đồng dạng ({len(group_check_rows)} nhóm — lấy thanh nguy hiểm nhất đại diện)",
            expanded=True,
        ):
            g_ok = sum(1 for r in group_check_rows if r["KQ"] == "ĐẠT")
            g_fail = len(group_check_rows) - g_ok
            st.caption(
                f"Tổng số nhóm: **{len(group_check_rows)}** | Đạt: **{g_ok}** | Không đạt: **{g_fail}** | "
                "Mỗi nhóm lấy bao lực kéo/nén/mô-men của thanh nguy hiểm nhất (`#<id>`) để tính toán."
            )
            st.dataframe(pd.DataFrame(group_check_rows), hide_index=True, use_container_width=True, height=320)

    # --- BẢNG TỔNG HỢP VẬT LIỆU (THÉP GÓC + THÉP TẤM + BULÔNG + MẠ KẼM) ---
    with st.expander("📦 Bảng tổng hợp vật liệu — List of Material (Thép góc, Thép tấm, Bulông, Mạ kẽm)", expanded=True):
        bc1, bc2, bc3, bc4 = st.columns(4)
        p_pct = bc1.number_input("Thép tấm / bản mã (%)", 0.0, 30.0, 15.0, step=0.5)
        b_pct = bc2.number_input("Bulông (%)", 0.0, 15.0, 7.0, step=0.5)
        g_pct = bc3.number_input("Mạ kẽm TCVN 5408 (%)", 0.0, 10.0, 4.2, step=0.2)
        l_pct = bc4.number_input("Bù dài nối chồng (%)", 0.0, 25.0, 0.0, step=1.0)
        boq = compute_material_boq(
            current_results,
            BOQFactors(plates_pct=p_pct, bolts_pct=b_pct, galvanize_pct=g_pct, length_allowance_pct=l_pct),
        )
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Thép góc (Angles)", f"{boq['angles_kg']:,.1f} kg")
        m2.metric("Thép tấm (Plates)", f"{boq['plates_kg']:,.1f} kg")
        m3.metric("Bulông (Bolts)", f"{boq['bolts_kg']:,.1f} kg")
        m4.metric("Mạ kẽm (Galv.)", f"{boq['galvanize_kg']:,.1f} kg")
        m5.metric("TỔNG CỘNG", f"{boq['total_kg']:,.1f} kg", delta=f"{boq['total_kg']/1000:.2f} tấn", delta_color="off")
        st.dataframe(pd.DataFrame(boq["rows"]), hide_index=True, use_container_width=True)

    excel_bytes = export_report_excel_bytes(
        current_results, project_name, engineer_name, bolt_grade,
        deflection_rows=deflection_rows, reaction_rows=reaction_rows, boq_rows=boq["rows"],
        group_check_rows=group_check_rows,
    )
    html_str = export_report_html(
        current_results, project_name, engineer_name, bolt_grade,
        deflection_rows=deflection_rows, reaction_rows=reaction_rows, boq_rows=boq["rows"],
        group_check_rows=group_check_rows,
    )

    d1, d2, _ = st.columns([1.2, 1.2, 2])
    d1.download_button(
        label="📥 Tải báo cáo Excel (.xlsx)",
        data=excel_bytes,
        file_name="CuongTower_BaoCao_KiemTra.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        use_container_width=True,
    )
    d2.download_button(
        label="🖨️ Tải thuyết minh HTML/PDF (.html)",
        data=html_str.encode("utf-8"),
        file_name="CuongTower_ThuyetMinh.html",
        mime="text/html",
        use_container_width=True,
    )

    st.caption("Xem trước bản in thuyết minh (mở file `.html` bằng trình duyệt rồi nhấn **Ctrl+P → Save as PDF** khổ A4 ngang):")
    st.components.v1.html(html_str, height=620, scrolling=True)
