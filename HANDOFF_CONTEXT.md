# CuongTower — Ngữ cảnh bàn giao dự án (Handoff Context)

> File này lưu toàn bộ ngữ cảnh thiết kế & kỹ thuật để tiếp tục làm việc trên máy tính khác (chỉ cần gửi câu lệnh ở **Mục 6** cho trợ lý AI ở máy nhà).

## 1. Thông tin chung
- **Phần mềm:** **CuongTower** — Tính toán & thiết kế kết cấu thép cột điện **110kV–220kV** (TCVN 5575:2024, TCVN 2737:2023, QCVN 02:2022/BXD).
- **Repo GitHub (public, nhánh `main`):** https://github.com/DinhDo92/CuongTower
- **Web Online (Streamlit Cloud):** https://cuongtower-mpqgfeo6zckecjzspdk3kz.streamlit.app
- **Quy ước đơn vị:** Chính **`kN`**, **`MPa`**, **`kN·m`**; Phụ (tùy chọn bật/tắt): **`kgf`**, **`kgf/cm²`**, **`kg·cm`**.
- **Quy tắc dự án:** Xem [AGENTS.md](./AGENTS.md) (luôn dùng `py`, restart Streamlit cổng `8501` khi sửa `cuongtower/*.py`, tự động test & đẩy lên GitHub bằng UTF-8 không BOM).

## 2. Nguồn tham chiếu kỹ thuật
- `D242-70new - Thuyết minh, phụ lục tính toán.pdf` (28 trang, SGE TOWER 0.38.0, TCVN 5575:2024): quy ước `L` (thép thường `SS400`), `HL` (thép cường độ cao `Q345B`), công thức diện tích góc vuông lý thuyết `A = t*(2b-t)`, xuất đủ `M_tư`.
- Bản vẽ CAD cột **110kV 1 mạch 26m** (`11+8+4+3m`, chân `2.8×2.8m`, cổ/đỉnh `1.0×1.0m`, xà `1-1`, `2-2`, `3-3` dài `2.5m` có thanh giằng xanh bên trong): tỷ lệ BOQ chuẩn **`Thép tấm = 15.0%`**, **`Bulông = 7.0%`**, **`Mạ kẽm = 4.2%`** của `(góc + tấm + bulông)`.
- Video tham khảo quy trình 6 bước: TowerCAD-VN (Nguyễn Văn Lượng).

## 3. Các module đã hoàn thiện
| File | Chức năng chính |
|---|---|
| `app.py` | Giao diện Web Streamlit sắp xếp theo **6 bước chuẩn**: ① Thư viện thép L & HL → ② Sơ đồ 3D & FEM (`2.1`–`2.4` gọn gàng) → ③ Gán tải & Tổ hợp (CB) → ④ Dao động riêng (Mode 1–10) → ⑤ Kiểm tra & Chọn tiết diện → ⑥ Xuất Báo cáo & BOQ. |
| `cuongtower/materials.py` | 9 mác thép (`L` & `HL`) theo dải chiều dày, 7 cấp bền bu lông (`4.6`–`10.9`), 6 cỡ bu lông (`M12`–`M30`). |
| `cuongtower/sections.py` | 106 tiết diện mặc định (62 `L`, 44 `HL`) + **thêm/sửa/xóa tiết diện tùy chỉnh** lưu bền vững vào `cuongtower/data/custom_sections.json`. |
| `cuongtower/design_engine.py` | Kiểm tra thanh theo TCVN 5575:2024 (`λ_tt`, `[λ_gh]`, `φ`, `σ_max/σ_min` có cộng `M_tư/W`, `HSUD`, bu lông `M16/M20/M24`) & chọn tiết diện tối ưu có ràng buộc `min_b_mm`, `min_t_mm`. |
| `cuongtower/tower_3d.py` | Sinh cột 3D mẫu (`220kV - 2 mạch`, `110kV - 2 mạch`, `110kV - 1 mạch`), giải FEM Giàn 3D, tối ưu EVN, **`apply_manual_top_loads()`** nhập tay lực đầu cột (`add`/`replace`). |
| `cuongtower/frame_3d.py` | Giải **Khung không gian 3D (6 DOF/nút)**, hỗ trợ chân cột **Ngàm (`fixed`)** / **Khớp (`pinned`)**, tính `M_tư`, `Mx/My/Mz` chân cột và hỗ trợ mô-men đặt nút `nodal_moments_knm`. |
| `cuongtower/cad_io.py` | Nhập/xuất AutoCAD `.DXF` (`ezdxf.readfile` + `recover`) & mô hình cột CAD 110kV 26m (`81` nút, `303` thanh). |
| `cuongtower/wind_tcvn2737.py` | Tính tải gió **TCVN 2737:2023** cho đủ **63 tỉnh/thành** theo **QCVN 02:2022/BXD** (vùng `I`–`V`, địa hình `A`/`B`/`C`). |
| `cuongtower/load_cases.py` | Bảng tải đầu xà & tổ hợp `CB` đầy đủ sự cố cột đỡ (**đứt dây chống sét** & **đứt từng pha dây dẫn** ở gió `90°`/`45°`), giải bao nội lực FEM. |
| `cuongtower/modal.py` | Phân tích dao động riêng 3D (`f₁–f₁₀` Hz, chu kỳ `T` s, `ω`, tham gia khối lượng `X/Y/Z`, phân loại Uốn/Xoắn). |
| `cuongtower/grouping.py` | Gom nhóm tự động thanh đồng dạng **đối xứng 4 mặt D₄** (4 thanh / 8 thanh), đánh mã `[1]..[n]`, lọc thanh nguy hiểm nhất, **`auto_select_symmetric_groups()`**, hỗ trợ **sửa tay `member_group_overrides`**. |
| `cuongtower/viz_3d.py` | Plotly 3D CAD: tô màu `HSUD` / `Ứng suất (MPa)`, nhãn mã nhóm `[1]..[n]` / ID thanh, mũi tên gió có số `kN`, soi riêng 1 nhóm kế bên bảng (`build_group_preview_3d_figure`), dạng dao động 3D (`build_mode_shape_3d_figure`). |
| `cuongtower/boq.py` | Bảng tổng hợp vật liệu (Thép góc, Thép tấm 15%, Bulông 7%, Mạ kẽm 4.2%, bù nối chồng tùy chỉnh). |
| `cuongtower/reporting.py` | Xuất **Excel `.xlsx`** (6 sheet: `TongHop`, `KiemTraNhomDongDang`, `KiemTraThanh`, `ChuyenVi`, `PhanLucMong`, `TongHopVatLieu`) & **HTML/PDF** A4 ngang. |

## 4. Kiểm thử & Đóng gói
- Bộ unit test: `py -m unittest discover -s tests -v` (**29/29 PASS**).
- Cài đặt Windows cũ: `dist/CuongTower_Setup_v1.0.0.exe` (76 MB, build *trước* các tính năng Khung 6 DOF, `M_tư`, Dao động riêng, Gom nhóm). Chạy lại `packaging\build_installer.ps1` nếu cần bộ cài mới.

## 5. Việc có thể làm tiếp (tùy nhu cầu)
- Nâng cấp `run_envelope_analysis()` để tùy chọn chạy bằng `solve_tower_frame_3d()` (bao `M_tư` & `Mx/My/Mz` cho toàn bộ tổ hợp `CB`).
- Xuất bản vẽ **2D Outline `.DXF`** (mặt đứng, mặt bên, mặt cắt, kích thước, khung tên).
- Đóng gói lại bộ cài Windows `.exe` mới nhất.

## 6. Câu lệnh mẫu để dán ở máy nhà
Copy đoạn sau dán vào tin nhắn đầu tiên trên máy ở nhà:
> `Đọc file AGENTS.md và HANDOFF_CONTEXT.md trong repo CuongTower (https://github.com/DinhDo92/CuongTower) để nắm toàn bộ ngữ cảnh dự án, sau đó tiếp tục hỗ trợ tôi phát triển CuongTower nhé.`
