# Tài liệu hướng dẫn người dùng `bcflow` (preview `0.3.0`)

Đây là cổng tra cứu trung tâm cho bộ tài liệu người dùng chuẩn bị cho `bcflow 0.3.0` (`[Unreleased]` trong [CHANGELOG.md](../../CHANGELOG.md); metadata gói cài đặt và `bcflow --version` hiện tại vẫn báo `bcflow 0.2.0` trước khi phát hành `0.3.0`). Bộ tài liệu bao quát đầy đủ từ quy ước dữ liệu đầu vào, sử dụng giao diện dòng lệnh (CLI), lập trình qua Python API, đến vận hành giao diện web Streamlit.

## Bạn muốn làm gì?

| Nhu cầu của bạn | Tài liệu nên đọc | Nội dung chính |
|---|---|---|
| Chạy thử nhanh trong 5 phút (Quick-Start Cookbook) | [HUONG_DAN_SU_DUNG.md](../../HUONG_DAN_SU_DUNG.md) | Cài đặt trên Windows/PowerShell, chạy dữ liệu mẫu, CNRM + OBS.Vietnam và xử lý lỗi nhanh |
| Chuẩn bị dữ liệu trạm/lưới, đơn vị, lịch và viết file cấu hình | [input-data-and-conventions.md](input-data-and-conventions.md) | Bố cục `stations:` và `grid:`, `model:`, `custom_variables`, đơn vị, trục thời gian, `periods:`, phân nhóm, `post:`, `targets:`, mã QA |
| Dùng CLI, tích hợp script/CI hoặc đọc luồng sự kiện JSON | [cli.md](cli.md) | Các lệnh `validate`, `run`, `inspect`, `methods`, `schema`, NDJSON (`--json`), `--cancel-file`, tối ưu `workers`/`block_size`, cấu trúc thư mục kết quả |
| Gọi `bcflow` trực tiếp từ code Python hoặc phân tích kết quả | [python-api.md](python-api.md) | Lazy imports, `bcflow.service`, `run_pipeline`, `bcflow.native`, `bcflow.results`, `bcflow.evaluate` (11 hoặc 16 chỉ số + `change_signal()`), `bcflow.qa`, `bcflow.cell` |
| Dùng giao diện web Streamlit trên trình duyệt cục bộ | [web-app.md](web-app.md) | Khởi chạy `app.launch`, chỉnh bản nháp cấu hình, validate/run/cancel trên trình duyệt, xem QA và biểu đồ đánh giá |
| Xem chi tiết kỹ thuật vận hành & kiến trúc giao diện web | [app/README.md](../../app/README.md) | Vòng đời tiến trình nền, giới hạn 1 tác vụ đồng thời, snapshot tại `outputs/.web-jobs/`, kiểm thử web |

## Điểm mới nổi bật chuẩn bị cho `bcflow 0.3.0` (`[Unreleased]`)

- **14 phương pháp hiệu chỉnh**: 11 phương pháp từ `xsdba` cộng thêm 3 phương pháp native trong `bcflow.native` (`variance_scaling`, `parametric_quantile_mapping`, `power_transformation`).
- **Đọc kết quả an toàn với `bcflow.results`**: hỗ trợ nạp `manifest.json`, `qa.json`, `evaluation.csv` và phân giải đường dẫn đầu ra an toàn trong thư mục kết quả.
- **Đánh giá mô hình trong `bcflow.evaluate`**: `evaluate()` trả về **11 chỉ số** khi không đặt `wet_thresh` và **16 chỉ số** khi có `wet_thresh` (như `precip`), bao phủ sai số trung bình, phân vị, cực trị và tự tương quan; ngoài ra `change_signal()` trả về một `xr.Dataset` riêng cho tín hiệu biến đổi khí hậu.
- **Giao diện web Streamlit (`app/`)**: ứng dụng cục bộ đầy đủ cho quy trình Configure → Validate → Run & monitor → Results.

## Danh mục cấu hình mẫu (`configs/`)

Tất cả các cấu hình mẫu đều phân giải đường dẫn tương đối từ thư mục `configs/`. Với các cấu hình dùng dữ liệu toy, cần chạy `uv run python scripts/make_toy_data.py` trước khi `validate` hoặc `run`.

| File cấu hình | Tham chiếu | Biến | Phương pháp / Tính năng minh họa | Dữ liệu sử dụng |
|---|---|---|---|---|
| [example_toy.yaml](../../configs/example_toy.yaml) | Trạm (`stations`) | `precip`, `tmax` | QDM mặc định; `tmax` dùng `group: dayofyear`, `window: 15`; xuất `netcdf` và `csv` | Dữ liệu toy (`data/toy/`) |
| [example_toy.json](../../configs/example_toy.json) | Trạm (`stations`) | `precip`, `tmax` | Tương đương `example_toy.yaml` nhưng viết ở định dạng JSON | Dữ liệu toy (`data/toy/`) |
| [example_grid.yaml](../../configs/example_grid.yaml) | Lưới (`grid`, 0,5°) | `precip`, `tmax` | Regrid mô hình về lưới quan trắc (`tmax` dùng `bicubic`, `precip` mặc định `conservative`), khai báo `grid.units`, `block_size: 500` | Dữ liệu toy (`data/toy/obs_grid.nc`) |
| [example_multivariate_stations.yaml](../../configs/example_multivariate_stations.yaml) | Trạm (`stations`) | `precip`, `tmax` | Hiệu chỉnh đa biến với `targets:`, phương pháp `principal_components`, `group: season` | Dữ liệu toy (`data/toy/`) |
| [example_post_extreme_values.yaml](../../configs/example_post_extreme_values.yaml) | Trạm (`stations`) | `precip` | QDM kết hợp bước hậu xử lý cực trị `post: extreme_values` (`cluster_thresh: "1 mm d-1"`) | Dữ liệu toy (`data/toy/`) |
| [cnrm_obs_vietnam.yaml](../../configs/cnrm_obs_vietnam.yaml) | Lưới (`grid`, 0,1°) | `precip`, `tmax`, `tmin` | Dữ liệu thực tế toàn Việt Nam (CNRM-ESM2-1 historical + ssp245 trên lưới OBS.Vietnam 1980–2014), khai báo `grid.units` thay `var_unit` | Dữ liệu thật (`data/OBS.Vietnam.1980-2014.nc` + `data/GCMs/`) |

## Lộ trình đọc gợi ý

1. Người mới bắt đầu: đọc [HUONG_DAN_SU_DUNG.md](../../HUONG_DAN_SU_DUNG.md) để cài đặt và chạy xong `configs/example_toy.yaml`.
2. Chuẩn bị chạy dữ liệu thực của riêng bạn: đọc [input-data-and-conventions.md](input-data-and-conventions.md) để kiểm tra định dạng file, đơn vị, trục thời gian và cách chọn phương pháp.
3. Chọn giao diện làm việc phù hợp: dùng [cli.md](cli.md) cho dòng lệnh/tự động hóa, [web-app.md](web-app.md) cho trình duyệt, hoặc [python-api.md](python-api.md) khi nhúng vào notebook/script phân tích.
