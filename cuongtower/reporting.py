"""Module xuất báo cáo kiểm tra kết cấu thép cho CuongTower (Excel & HTML/PDF)."""

from __future__ import annotations

import datetime
import io
from typing import Iterable, List

import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .design_engine import MemberCheckResult


def results_to_dataframe(results: Iterable[MemberCheckResult]) -> pd.DataFrame:
    rows = []
    for r in results:
        rows.append(
            {
                "Nhóm": r.group_id,
                "Thanh": r.member_name,
                "Loại thanh": r.member_type,
                "Tiết diện": r.section_name,
                "Mác thép": r.steel_grade,
                "A (cm²)": r.area_cm2,
                "r_min (cm)": r.rmin_cm,
                "L (m)": r.length_m,
                "μ": r.mu,
                "L_tt (cm)": r.l_tt_cm,
                "λ_tt": r.lambda_tt,
                "[λ_gh]": r.lambda_limit,
                "φ": r.phi,
                "f (MPa)": r.f_mpa,
                "N_max (kN)": r.n_max_kn,
                "M_tư max (kN·m)": r.m_max_knm,
                "N_min (kN)": r.n_min_kn,
                "M_tư min (kN·m)": r.m_min_knm,
                "σ_max (MPa)": r.sigma_max_mpa,
                "σ_min (MPa)": r.sigma_min_mpa,
                "HSUD": r.hsud,
                "N_max (kgf)": r.n_max_kgf,
                "M_tư max (kg·cm)": r.m_max_kgcm,
                "N_min (kgf)": r.n_min_kgf,
                "M_tư min (kg·cm)": r.m_min_kgcm,
                "σ_max (kgf/cm²)": r.sigma_max_kgf_cm2,
                "σ_min (kgf/cm²)": r.sigma_min_kgf_cm2,
                "BL M16": r.bolts_m16,
                "BL M20": r.bolts_m20,
                "BL M24": r.bolts_m24,
                "KL (kg)": r.weight_kg,
                "Kết luận": r.status,
                "Ghi chú": r.note,
            }
        )
    return pd.DataFrame(rows)


def export_report_excel_bytes(
    results: List[MemberCheckResult],
    project_name: str = "Cột thép 220kV - CuongTower",
    engineer_name: str = "Kỹ sư thiết kế",
    bolt_grade: str = "5.6",
    deflection_rows: List[dict] | None = None,
    reaction_rows: List[dict] | None = None,
    boq_rows: List[dict] | None = None,
    group_check_rows: List[dict] | None = None,
) -> bytes:
    """Xuất báo cáo Excel (.xlsx) gồm TongHop, KiemTraNhomDongDang, KiemTraThanh, ChuyenVi, PhanLucMong, TongHopVatLieu."""
    df = results_to_dataframe(results)
    total = len(results)
    passed = sum(1 for r in results if r.status == "ĐẠT")
    failed = total - passed
    max_hsud = max((r.hsud for r in results), default=0.0)
    total_weight = sum(r.weight_kg for r in results)

    summary_rows = [
        ("Tên công trình / hạng mục", project_name),
        ("Phần mềm", "CuongTower v0.1"),
        ("Tiêu chuẩn kiểm tra", "TCVN 5575:2024"),
        ("Đơn vị chính / phụ", "kN, MPa (chính) | kgf, kgf/cm² (phụ)"),
        ("Cấp bền bu lông", bolt_grade),
        ("Người lập", engineer_name),
        ("Ngày xuất báo cáo", datetime.datetime.now().strftime("%d/%m/%Y %H:%M")),
        ("Tổng số nhóm/thanh kiểm tra", total),
        ("Số thanh ĐẠT", passed),
        ("Số thanh KHÔNG ĐẠT", failed),
        ("Hệ số sử dụng (HSUD) lớn nhất", round(max_hsud, 3)),
        ("Tổng khối lượng thép ước tính (kg)", round(total_weight, 2)),
    ]
    df_sum = pd.DataFrame(summary_rows, columns=["Thông số", "Giá trị"])

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_sum.to_excel(writer, sheet_name="TongHop", index=False, startrow=2)
        df.to_excel(writer, sheet_name="KiemTraThanh", index=False, startrow=3)

        # Định dạng sheet TongHop
        ws_sum = writer.sheets["TongHop"]
        ws_sum.merge_cells("A1:B1")
        ws_sum["A1"] = f"THUYẾT MINH TỔNG HỢP KIỂM TRA KẾT CẤU THÉP - {project_name.upper()}"
        ws_sum["A1"].font = Font(name="Arial", size=13, bold=True, color="FFFFFF")
        ws_sum["A1"].fill = PatternFill("solid", fgColor="1E3A5F")
        ws_sum["A1"].alignment = Alignment(horizontal="center", vertical="center")
        ws_sum.row_dimensions[1].height = 30
        ws_sum.column_dimensions["A"].width = 36
        ws_sum.column_dimensions["B"].width = 42

        header_fill = PatternFill("solid", fgColor="2B5B84")
        header_font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        thin = Side(border_style="thin", color="BFBFBF")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        for cell in ws_sum[3]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border

        for row in ws_sum.iter_rows(min_row=4, max_row=3 + len(df_sum), min_col=1, max_col=2):
            for cell in row:
                cell.border = border
                cell.font = Font(name="Arial", size=10)

        # Định dạng sheet KiemTraThanh
        ws = writer.sheets["KiemTraThanh"]
        n_cols = len(df.columns)
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=n_cols)
        ws["A1"] = f"BẢNG KIỂM TRA TIẾT DIỆN & BU LÔNG ({project_name}) - TCVN 5575:2024"
        ws["A1"].font = Font(name="Arial", size=13, bold=True, color="FFFFFF")
        ws["A1"].fill = PatternFill("solid", fgColor="1E3A5F")
        ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 28

        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=n_cols)
        ws["A2"] = (
            f"Đơn vị chính: kN, MPa | Đơn vị phụ: kgf, kgf/cm² | "
            f"Bu lông cấp {bolt_grade} | Ngày xuất: {datetime.datetime.now().strftime('%d/%m/%Y %H:%M')}"
        )
        ws["A2"].font = Font(name="Arial", size=9, italic=True, color="333333")
        ws["A2"].alignment = Alignment(horizontal="center", vertical="center")

        for col_idx in range(1, n_cols + 1):
            c = ws.cell(row=4, column=col_idx)
            c.fill = header_fill
            c.font = header_font
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        ws.row_dimensions[4].height = 30

        ok_fill = PatternFill("solid", fgColor="E2F4EA")
        ok_font = Font(name="Arial", size=9, bold=True, color="15653B")
        fail_fill = PatternFill("solid", fgColor="FDE8E8")
        fail_font = Font(name="Arial", size=9, bold=True, color="B42318")

        status_col = df.columns.get_loc("Kết luận") + 1
        for r_idx in range(5, 5 + len(df)):
            for c_idx in range(1, n_cols + 1):
                cell = ws.cell(row=r_idx, column=c_idx)
                cell.border = border
                cell.font = Font(name="Arial", size=9)
                cell.alignment = Alignment(horizontal="center", vertical="center")
            st_cell = ws.cell(row=r_idx, column=status_col)
            if st_cell.value == "ĐẠT":
                st_cell.fill = ok_fill
                st_cell.font = ok_font
            else:
                st_cell.fill = fail_fill
                st_cell.font = fail_font

        for c_idx in range(1, n_cols + 1):
            col_letter = get_column_letter(c_idx)
            col_name = str(df.columns[c_idx - 1])
            width = max(len(col_name) + 3, 9)
            if col_name in ("Loại thanh", "Ghi chú"):
                width = max(width, 18)
            ws.column_dimensions[col_letter].width = width

        ws.freeze_panes = "E5"

        # Sheet KiemTraNhomDongDang (nếu có)
        if group_check_rows:
            df_g = pd.DataFrame(group_check_rows)
            df_g.to_excel(writer, sheet_name="KiemTraNhomDongDang", index=False, startrow=3)
            ws_g = writer.sheets["KiemTraNhomDongDang"]
            ng_cols = len(df_g.columns)
            ws_g.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ng_cols)
            ws_g["A1"] = f"BẢNG KIỂM TRA THEO NHÓM ĐỒNG DẠNG - LẤY THANH NGUY HIỂM NHẤT ({project_name})"
            ws_g["A1"].font = Font(name="Arial", size=12, bold=True, color="FFFFFF")
            ws_g["A1"].fill = PatternFill("solid", fgColor="1E3A5F")
            ws_g["A1"].alignment = Alignment(horizontal="center", vertical="center")
            ws_g.row_dimensions[1].height = 28

            ws_g.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ng_cols)
            ws_g["A2"] = "Mỗi nhóm đồng dạng (4 thanh / 8 thanh đối xứng) lấy bao lực kéo N_max, nén N_min, mô-men M_tư của thanh nguy hiểm nhất để kiểm tra TCVN 5575:2024."
            ws_g["A2"].font = Font(name="Arial", size=9, italic=True, color="333333")
            ws_g["A2"].alignment = Alignment(horizontal="center", vertical="center")

            for c_idx in range(1, ng_cols + 1):
                c = ws_g.cell(row=4, column=c_idx)
                c.fill = header_fill
                c.font = header_font
                c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                c.border = border
                col_n = str(df_g.columns[c_idx - 1])
                w = max(len(col_n) + 3, 10)
                if "Các thanh" in col_n:
                    w = 28
                elif "Loại" in col_n:
                    w = 16
                ws_g.column_dimensions[get_column_letter(c_idx)].width = w
            ws_g.row_dimensions[4].height = 28

            g_status_col = df_g.columns.get_loc("KQ") + 1 if "KQ" in df_g.columns else None
            for r_idx in range(5, 5 + len(df_g)):
                for c_idx in range(1, ng_cols + 1):
                    cell = ws_g.cell(row=r_idx, column=c_idx)
                    cell.border = border
                    cell.font = Font(name="Arial", size=9)
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                if g_status_col:
                    st_c = ws_g.cell(row=r_idx, column=g_status_col)
                    if st_c.value == "ĐẠT":
                        st_c.fill = ok_fill
                        st_c.font = ok_font
                    else:
                        st_c.fill = fail_fill
                        st_c.font = fail_font
            ws_g.freeze_panes = "F5"

        # Sheet ChuyenVi (nếu có)
        if deflection_rows:
            df_def = pd.DataFrame(deflection_rows)
            df_def.to_excel(writer, sheet_name="ChuyenVi", index=False, startrow=2)
            ws_d = writer.sheets["ChuyenVi"]
            ws_d.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(df_def.columns))
            ws_d["A1"] = f"BẢNG KIỂM TRA CHUYỂN VỊ ({project_name})"
            ws_d["A1"].font = Font(name="Arial", size=12, bold=True, color="FFFFFF")
            ws_d["A1"].fill = PatternFill("solid", fgColor="1E3A5F")
            ws_d["A1"].alignment = Alignment(horizontal="center", vertical="center")
            ws_d.row_dimensions[1].height = 26
            for c_idx in range(1, len(df_def.columns) + 1):
                c = ws_d.cell(row=3, column=c_idx)
                c.fill = header_fill
                c.font = header_font
                c.alignment = Alignment(horizontal="center", vertical="center")
                c.border = border
                ws_d.column_dimensions[get_column_letter(c_idx)].width = max(len(str(df_def.columns[c_idx - 1])) + 4, 15)
            for r_idx in range(4, 4 + len(df_def)):
                for c_idx in range(1, len(df_def.columns) + 1):
                    cell = ws_d.cell(row=r_idx, column=c_idx)
                    cell.border = border
                    cell.font = Font(name="Arial", size=10)
                    cell.alignment = Alignment(horizontal="center", vertical="center")

        # Sheet PhanLucMong (nếu có)
        if reaction_rows:
            df_r = pd.DataFrame(reaction_rows)
            df_r.to_excel(writer, sheet_name="PhanLucMong", index=False, startrow=2)
            ws_r = writer.sheets["PhanLucMong"]
            ws_r.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(df_r.columns))
            ws_r["A1"] = f"BẢNG NỘI LỰC / PHẢN LỰC TẠI CHÂN CỘT ({project_name})"
            ws_r["A1"].font = Font(name="Arial", size=12, bold=True, color="FFFFFF")
            ws_r["A1"].fill = PatternFill("solid", fgColor="1E3A5F")
            ws_r["A1"].alignment = Alignment(horizontal="center", vertical="center")
            ws_r.row_dimensions[1].height = 26
            for c_idx in range(1, len(df_r.columns) + 1):
                c = ws_r.cell(row=3, column=c_idx)
                c.fill = header_fill
                c.font = header_font
                c.alignment = Alignment(horizontal="center", vertical="center")
                c.border = border
                ws_r.column_dimensions[get_column_letter(c_idx)].width = max(len(str(df_r.columns[c_idx - 1])) + 4, 15)
            for r_idx in range(4, 4 + len(df_r)):
                for c_idx in range(1, len(df_r.columns) + 1):
                    cell = ws_r.cell(row=r_idx, column=c_idx)
                    cell.border = border
                    cell.font = Font(name="Arial", size=10)
                    cell.alignment = Alignment(horizontal="center", vertical="center")

        # Sheet TongHopVatLieu (nếu có)
        if boq_rows:
            df_b = pd.DataFrame(boq_rows)
            df_b.to_excel(writer, sheet_name="TongHopVatLieu", index=False, startrow=2)
            ws_b = writer.sheets["TongHopVatLieu"]
            ws_b.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(df_b.columns))
            ws_b["A1"] = f"BẢNG TỔNG HỢP VẬT LIỆU - LIST OF MATERIAL ({project_name})"
            ws_b["A1"].font = Font(name="Arial", size=12, bold=True, color="FFFFFF")
            ws_b["A1"].fill = PatternFill("solid", fgColor="1E3A5F")
            ws_b["A1"].alignment = Alignment(horizontal="center", vertical="center")
            ws_b.row_dimensions[1].height = 26
            for c_idx in range(1, len(df_b.columns) + 1):
                c = ws_b.cell(row=3, column=c_idx)
                c.fill = header_fill
                c.font = header_font
                c.alignment = Alignment(horizontal="center", vertical="center")
                c.border = border
                w = max(len(str(df_b.columns[c_idx - 1])) + 4, 14)
                if c_idx == 2:
                    w = 34
                ws_b.column_dimensions[get_column_letter(c_idx)].width = w
            for r_idx in range(4, 4 + len(df_b)):
                is_total = r_idx == 3 + len(df_b)
                for c_idx in range(1, len(df_b.columns) + 1):
                    cell = ws_b.cell(row=r_idx, column=c_idx)
                    cell.border = border
                    cell.font = Font(name="Arial", size=10, bold=is_total)
                    if is_total:
                        cell.fill = PatternFill("solid", fgColor="E2F4EA")
                    cell.alignment = Alignment(horizontal="left" if c_idx == 2 else "center", vertical="center")

    return buf.getvalue()


def export_report_html(
    results: List[MemberCheckResult],
    project_name: str = "Cột thép 220kV - CuongTower",
    engineer_name: str = "Kỹ sư thiết kế",
    bolt_grade: str = "5.6",
    deflection_rows: List[dict] | None = None,
    reaction_rows: List[dict] | None = None,
    boq_rows: List[dict] | None = None,
    group_check_rows: List[dict] | None = None,
) -> str:
    """Xuất thuyết minh HTML chuẩn in ấn (mở bằng trình duyệt -> Ctrl+P lưu PDF)."""
    total = len(results)
    passed = sum(1 for r in results if r.status == "ĐẠT")
    failed = total - passed
    max_hsud = max((r.hsud for r in results), default=0.0)
    total_weight = sum(r.weight_kg for r in results)
    now_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")

    rows_html = []
    for r in results:
        badge_cls = "ok" if r.status == "ĐẠT" else "fail"
        rows_html.append(
            f"""
            <tr>
              <td>{r.group_id}</td>
              <td>{r.member_name}</td>
              <td class="left">{r.member_type}</td>
              <td><strong>{r.section_name}</strong><br><span class="sub">{r.steel_grade}</span></td>
              <td>{r.area_cm2:.2f}</td>
              <td>{r.rmin_cm:.2f}</td>
              <td>{r.l_tt_cm:.1f}</td>
              <td>{r.lambda_tt:.1f} / {r.lambda_limit:.0f}</td>
              <td>{r.phi:.3f}</td>
              <td>{r.n_max_kn:.1f}<br><span class="sub">({r.n_max_kgf:.0f} kgf)</span></td>
              <td>{r.m_max_knm:.2f}<br><span class="sub">({r.m_max_kgcm:.0f})</span></td>
              <td>{r.n_min_kn:.1f}<br><span class="sub">({r.n_min_kgf:.0f} kgf)</span></td>
              <td>{r.m_min_knm:.2f}<br><span class="sub">({r.m_min_kgcm:.0f})</span></td>
              <td>{r.sigma_max_mpa:.1f}<br><span class="sub">({r.sigma_max_kgf_cm2:.0f})</span></td>
              <td>{r.sigma_min_mpa:.1f}<br><span class="sub">({r.sigma_min_kgf_cm2:.0f})</span></td>
              <td><strong>{r.hsud:.3f}</strong></td>
              <td>{r.bolts_m16} / {r.bolts_m20} / {r.bolts_m24}</td>
              <td><span class="badge {badge_cls}">{r.status}</span></td>
            </tr>
            """
        )

    def _dict_table_html(title: str, rows: List[dict] | None) -> str:
        if not rows:
            return ""
        cols = list(rows[0].keys())
        thead = "".join(f"<th>{c}</th>" for c in cols)
        tbody = "".join(
            "<tr>" + "".join(f"<td>{r.get(c, '')}</td>" for c in cols) + "</tr>"
            for r in rows
        )
        return f"<h3 style='margin:16px 0 6px 0; color:#1E3A5F;'>{title}</h3><table><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table>"

    extra_sections = (
        _dict_table_html("1B. Bảng kiểm tra theo nhóm đồng dạng — lấy thanh nguy hiểm nhất đại diện", group_check_rows)
        + _dict_table_html("2. Kết quả chuyển vị đỉnh &amp; các cao độ (mm)", deflection_rows)
        + _dict_table_html("3. Nội lực / Phản lực tại 4 chân cột (kN)", reaction_rows)
        + _dict_table_html("4. Bảng tổng hợp vật liệu — List of Material (kg)", boq_rows)
    )

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<title>CuongTower - Thuyết minh kiểm tra kết cấu thép</title>
<style>
  @page {{ size: A4 landscape; margin: 12mm; }}
  body {{ font-family: "Segoe UI", Arial, sans-serif; color: #1f2937; margin: 0; padding: 20px; background: #fff; font-size: 11px; }}
  .header {{ background: #1E3A5F; color: #fff; padding: 16px 20px; border-radius: 6px; margin-bottom: 14px; display: flex; justify-content: space-between; align-items: center; }}
  .header h1 {{ margin: 0 0 4px 0; font-size: 18px; letter-spacing: 0.3px; }}
  .header p {{ margin: 0; font-size: 11px; opacity: 0.9; }}
  .meta {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 14px; }}
  .card {{ background: #f8fafc; border: 1px solid #e2e8f0; border-left: 4px solid #2B5B84; padding: 8px 12px; border-radius: 4px; }}
  .card .label {{ font-size: 10px; color: #64748b; text-transform: uppercase; }}
  .card .val {{ font-size: 16px; font-weight: 700; color: #0f172a; margin-top: 2px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 10px; }}
  th {{ background: #2B5B84; color: #fff; padding: 6px 4px; border: 1px solid #cbd5e1; text-align: center; font-weight: 600; }}
  td {{ padding: 5px 4px; border: 1px solid #cbd5e1; text-align: center; vertical-align: middle; }}
  tr:nth-child(even) {{ background: #f8fafc; }}
  td.left {{ text-align: left; padding-left: 6px; }}
  .sub {{ font-size: 8.5px; color: #64748b; }}
  .badge {{ padding: 2px 6px; border-radius: 10px; font-weight: 700; font-size: 9px; display: inline-block; }}
  .badge.ok {{ background: #dcfce7; color: #166534; }}
  .badge.fail {{ background: #fee2e2; color: #991b1b; }}
  .footer {{ margin-top: 14px; font-size: 10px; color: #475569; display: flex; justify-content: space-between; border-top: 1px solid #e2e8f0; padding-top: 8px; }}
</style>
</head>
<body>
  <div class="header">
    <div>
      <h1>CUONGTOWER — THUYẾT MINH KIỂM TRA THANH THÉP &amp; BU LÔNG</h1>
      <p>Công trình: <strong>{project_name}</strong> | Tiêu chuẩn: <strong>TCVN 5575:2024</strong> | Bu lông cấp <strong>{bolt_grade}</strong></p>
    </div>
    <div style="text-align:right; font-size:10px;">
      <div>Ngày xuất: {now_str}</div>
      <div>Người lập: {engineer_name}</div>
    </div>
  </div>

  <div class="meta">
    <div class="card"><div class="label">Tổng số thanh</div><div class="val">{total}</div></div>
    <div class="card" style="border-left-color:#16a34a;"><div class="label">Đạt / Không đạt</div><div class="val">{passed} / {failed}</div></div>
    <div class="card" style="border-left-color:#d97706;"><div class="label">HSUD lớn nhất</div><div class="val">{max_hsud:.3f}</div></div>
    <div class="card" style="border-left-color:#0284c7;"><div class="label">Khối lượng thép</div><div class="val">{total_weight:.1f} kg</div></div>
  </div>

  <p style="margin:0 0 8px 0; color:#475569;"><em>Ghi chú đơn vị: Số chính là <strong>kN, MPa</strong>; số trong ngoặc là đơn vị phụ <strong>kgf, kgf/cm²</strong>. Cột bu lông hiển thị số lượng tối thiểu theo <strong>M16 / M20 / M24</strong>.</em></p>

  <table>
    <thead>
      <tr>
        <th>Nhóm</th>
        <th>Thanh</th>
        <th>Loại thanh</th>
        <th>Tiết diện<br>(Mác thép)</th>
        <th>A<br>(cm²)</th>
        <th>r<sub>min</sub><br>(cm)</th>
        <th>L<sub>tt</sub><br>(cm)</th>
        <th>λ<sub>tt</sub> / [λ<sub>gh</sub>]</th>
        <th>φ</th>
        <th>N<sub>max</sub> (kN)<br>(kgf)</th>
        <th>M<sub>tư</sub> max<br>(kN·m / kg·cm)</th>
        <th>N<sub>min</sub> (kN)<br>(kgf)</th>
        <th>M<sub>tư</sub> min<br>(kN·m / kg·cm)</th>
        <th>σ<sub>max</sub> (MPa)<br>(kgf/cm²)</th>
        <th>σ<sub>min</sub> (MPa)<br>(kgf/cm²)</th>
        <th>HSUD</th>
        <th>Bu lông<br>M16/20/24</th>
        <th>Kết luận</th>
      </tr>
    </thead>
    <tbody>
      {"".join(rows_html)}
    </tbody>
  </table>

  {extra_sections}

  <div class="footer">
    <div>Xuất tự động từ phần mềm <strong>CuongTower v0.1</strong> (TCVN 5575:2024)</div>
    <div>Mẹo: Nhấn <strong>Ctrl + P</strong> → Chọn <strong>Save as PDF</strong> (Landscape A4) để lưu file PDF.</div>
  </div>
</body>
</html>
"""
