# ⚡ CuongTower

Phần mềm tính toán & thiết kế kết cấu thép cột điện **110kV – 220kV** theo **TCVN 5575:2024** và **TCVN 2737:2023**.

## Tính năng chính
- **Sơ đồ 3D & Phân tích FEM**:
  - Mẫu dựng sẵn (`110kV - 26m` theo bản vẽ CAD, `110kV 1/2 mạch`, `220kV 2 mạch`).
  - Nhập file AutoCAD **`.DXF`** (tự nhận diện `mm`/`m`, tự gộp nút, hỗ trợ `ezdxf.recover`).
  - Đối chiếu từ ảnh chụp bản vẽ (`.PNG`/`.JPG`).
  - Tô màu theo **`HSUD (%)`** hoặc **`Ứng suất (MPa)`**, hiện nhãn lực **`kN`** trực tiếp trên sơ đồ 3D.
- **Gán tải & Tổ hợp (`CB1`–`CB8`)**:
  - Đầy đủ **63 tỉnh / thành phố Việt Nam** theo **QCVN 02:2022/BXD** & **TCVN 2737:2023**.
  - Giải bao nội lực (`Envelope`) gồm `TLBT`, gió thân cột từng đốt, gió dây, đứt dây sự cố (`DCS`, `DD`) và lắp ráp 1 bên (`CD1B-90`).
- **Kiểm tra & Tối ưu tiết diện (chuẩn EVN)**:
  - Thư viện **106 tiết diện thép góc đều cạnh** (`62 thép L`, `44 thép HL`).
  - Ràng buộc tiết diện tối thiểu (`≥ L45x4`, `t ≥ 4mm`) và đồng nhất theo nhóm đối xứng (`Đoạn`, `Loại thanh`).
- **Xuất Báo cáo & Tổng hợp vật liệu (BOQ)**:
  - **Excel (`.xlsx`)** gồm 5 sheet: `TongHop`, `KiemTraThanh`, `ChuyenVi`, `PhanLucMong`, `TongHopVatLieu`.
  - **Thuyết minh HTML/PDF (`.html`)** in khổ A4 ngang.
  - Tự động tính `Thép góc`, `Thép tấm (15%)`, `Bulông (7%)`, `Mạ kẽm TCVN 5408 (4.2%)`.

## Chạy cục bộ
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Triển khai bản Web (Streamlit Community Cloud)
1. Đưa mã nguồn lên GitHub.
2. Truy cập [share.streamlit.io](https://share.streamlit.io) → **Create app**.
3. Chọn repository **`CuongTower`**, nhánh **`main`**, file chính **`app.py`** → **Deploy**.
