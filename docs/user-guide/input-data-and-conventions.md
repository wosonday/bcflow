# Dữ liệu đầu vào và quy ước cấu hình `bcflow`

Tài liệu này mô tả đầy đủ các quy tắc cấu hình, định dạng dữ liệu quan trắc (trạm và lưới), dữ liệu mô hình khí hậu (GCM/RCM), quy ước đơn vị, trục thời gian, phân nhóm mùa, tiền xử lý, đa biến và hệ thống kiểm tra chất lượng (QA) của **bcflow 0.6.0**.

> **Tài liệu liên quan:** [Cổng tài liệu người dùng](README.md) | [Quick-Start](../../HUONG_DAN_SU_DUNG.md) | [Hướng dẫn CLI](cli.md) | [Python API](python-api.md) | [Ứng dụng Web](web-app.md)

Các ví dụ trong tài liệu sử dụng quy ước chung, cấu hình mẫu [cnrm_obs_vietnam.yaml](../../configs/cnrm_obs_vietnam.yaml) và bộ sinh dữ liệu thử [make_toy_data.py](../../scripts/make_toy_data.py).

## 1. Quy tắc cấu hình tổng quát

`bcflow` nhận tệp cấu hình định dạng `.yaml`, `.yml` hoặc `.json` (`src/bcflow/config_loader.py`) và kiểm tra lược đồ bằng Pydantic (`src/bcflow/config_schema.py`) trước khi mở bất kỳ tệp dữ liệu nào.

### 1.1. Cấu trúc gốc và `extra="forbid"`

Mọi khối cấu hình (`PipelineConfig`, `StationsConfig`, `GridReferenceConfig`, `RegionConfig`, `ModelConfig`, `PeriodsConfig`, `CorrectionConfig`, `TargetConfig`, `PostConfig`, `CustomVariableConfig`, `OutputConfig`) đều áp dụng `ConfigDict(extra="forbid")`:

- Khóa không tồn tại hoặc gõ sai chính tả ở bất kỳ cấp nào sẽ bị từ chối ngay khi validate.
- Phải khai báo **đúng một** nguồn dữ liệu quan trắc tham chiếu: `stations` **XOR** `grid` (không được bỏ trống cả hai, cũng không được đặt cả hai cùng lúc).
- Danh sách `variables` phải có ít nhất 1 biến, không trùng lặp; mọi biến trong `variables` đều phải có mặt trong `model.var_map` (và trong `grid.var_map` nếu dùng `grid:`).
- Mọi biến khai báo trong `correction:` phải nằm trong `variables`.

### 1.2. Cách phân giải đường dẫn (`_PATH_KEYS` và `output.path`)

Khi đọc tệp cấu hình qua `load_config_file()` (`bcflow validate` / `bcflow run`), mọi khóa thuộc tập `_PATH_KEYS`:

- `path` (ví dụ `grid.path`, `output.path`)
- `metadata` (`stations.metadata`)
- `data_dir` (`stations.data_dir`)
- `hist` (`model.hist`)
- `sim` (`model.sim`)

đều được chuyển thành đường dẫn tuyệt đối tính **theo thư mục chứa tệp cấu hình** (không phải thư mục hiện hành `cwd`). Giữ nguyên placeholder `{var}` trong `model.hist` và `model.sim` nếu có.

Lưu ý riêng cho `output.path`:

- Nếu `output.path` được khai báo tường minh trong tệp cấu hình (ví dụ `path: ../outputs/cnrm_obs_vietnam` trong `configs/cnrm_obs_vietnam.yaml`), nó được phân giải tương đối theo thư mục chứa tệp cấu hình (`configs/`).
- Nếu bỏ qua toàn bộ mục `output:` (hoặc bỏ qua khóa `path`), giá trị mặc định `"outputs"` sẽ được dùng nguyên trạng, tức là tương đối theo thư mục hiện hành (`cwd`).

### 1.3. Định dạng ngày (`DateText`)

Các mốc thời gian trong `periods.calibration` và `periods.validation` sử dụng kiểu `DateText`:

- Chấp nhận chuỗi ISO đầy đủ hoặc tiền tố: `"2000"`, `"2000-06"`, `"2000-06-15"`.
- Khi viết YAML không có dấu ngoặc kép, YAML có thể đọc `2000` thành số nguyên `int` hoặc `2000-06-15` thành đối tượng `datetime.date`. `bcflow` tự động chuyển cả hai sang chuỗi ISO (`_as_date_text`), nên người dùng không cần lo quên dấu ngoặc kép.
- Mỗi mốc được mở rộng qua `pandas.Period`: ví dụ `["2000", "2014"]` tương đương khoảng từ `2000-01-01 00:00:00` đến `2014-12-31 23:59:59`. Mốc đầu phải nhỏ hơn hoặc bằng mốc cuối.

## 2. Biến chuẩn và biến tùy chỉnh (`custom_variables`)

### 2.1. 6 biến chuẩn tích hợp sẵn

`bcflow` định nghĩa 6 biến chuẩn theo quy ước `swat-preprocessing` (`src/bcflow/variables.py`):

| Biến | `units` mặc định | `kind` | `bounds` | `adapt_freq` / `adapt_freq_thresh` | `jitter_under_thresh` | `regrid` mặc định | `adjust_params` mặc định |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `precip` | `mm d-1` | `*` | `(0.0, None)` | `true` / `"1 mm d-1"` | `"0.01 mm d-1"` | `conservative` | `{"interp": "nearest"}` |
| `tmax` | `degC` | `+` | `(None, None)` | `false` / `None` | `None` | `bilinear` | `{}` |
| `tmin` | `degC` | `+` | `(None, None)` | `false` / `None` | `None` | `bilinear` | `{}` |
| `wind` | `m s-1` | `*` | `(0.0, None)` | `false` / `None` | `None` | `bilinear` | `{}` |
| `solar` | `MJ m-2 d-1` | `*` | `(0.0, None)` | `false` / `None` | `None` | `bilinear` | `{}` |
| `humidity` | `1` | `+` | `(0.0, 1.0)` | `false` / `None` | `None` | `bilinear` | `{}` |

Mọi biến đều có mặc định chung: `method: quantile_delta_mapping`, `group: month`, `window: 1`. Với các phương pháp ánh xạ phân vị (`empirical_quantile_mapping`, `detrended_quantile_mapping`, `quantile_delta_mapping`), mặc định cấp phương pháp là `train_params: {nquantiles: 50}` và `adjust_params: {interp: linear, extrapolation: constant}` (riêng `precip` ghi đè `interp: nearest` cho các phương pháp dùng phân vị). Giá trị bạn ghi trong `train_params` và `adjust_params` được gộp từng khóa lên các mặc định này: khóa không ghi thì giữ nguyên.

### 2.2. Khai báo biến tùy chỉnh (`custom_variables`)

Để hiệu chỉnh biến ngoài 6 biến chuẩn (ví dụ `tmean`, `pet`, `rh`), khai báo trong khối `custom_variables:`:

```yaml
custom_variables:
  tmean:
    units: degC
    kind: "+"
    bounds: [null, null]
    regrid: bilinear
  pet:
    units: "mm d-1"
    kind: "*"
    bounds: [0.0, null]
    adapt_freq: false
    jitter_under_thresh: "0.01 mm d-1"
    regrid: conservative

variables: [tmean, pet]
```

Quy tắc bắt buộc đối với `custom_variables`:

- Tên biến không được rỗng hoặc chỉ gồm khoảng trắng.
- **Không được trùng tên** với 6 biến chuẩn (`precip`, `tmax`, `tmin`, `wind`, `solar`, `humidity`). Để ghi đè tham số hiệu chỉnh cho biến chuẩn, dùng `correction.<var>` (`CorrectionConfig`, chỉ hỗ trợ các trường: `method`, `group`, `window`, `pool_dims`, `adapt_freq`, `adapt_freq_thresh`, `train_params`, `adjust_params`, `post`, `regrid`, `regrid_params` — **không** hỗ trợ ghi đè `units`, `kind` hay `bounds`).
- Bắt buộc khai báo `units` (chuỗi đơn vị CF/Pint) và `kind` (`"+"` cộng tính hoặc `"*"` nhân tính).
- `bounds`: cặp `[min, max]` (mặc định `[null, null]`). Nếu cả hai đều khác `null` thì `min <= max`.
- **Ràng buộc `kind: "*"`**: bắt buộc cận dưới `bounds[0]` khác `null` và `>= 0.0` (tránh chia 0 hoặc đổi dấu trong phép nhân).
- Các trường tùy chọn khác: `adapt_freq` (`false`), `adapt_freq_thresh` (`null`), `jitter_under_thresh` (`null`), `regrid` (`"bilinear"`), `regrid_params` (`{}`). Với bất kỳ biến nào được chọn trong `variables`, nếu `adapt_freq: true` sau khi hợp nhất `VariableSpec` thì bắt buộc phải có `adapt_freq_thresh`.

## 3. Dữ liệu quan trắc trạm (`stations:`)

Chế độ trạm tuân theo bố cục `swat-preprocessing` (`src/bcflow/loaders.py`):

```yaml
stations:
  metadata: ../data/toy/weather_stations.csv
  data_dir: ../data/toy/weather
  file_pattern: "{id}.csv"
```

### 3.1. Tệp metadata trạm (`stations.metadata`)

- Định dạng CSV, đọc bằng UTF-8 hoặc UTF-8 có BOM (`utf-8-sig`), tự bỏ khoảng trắng đầu sau dấu phẩy (`skipinitialspace=True`) và chuẩn hóa tên cột về chữ thường không phân biệt hoa/thường.
- Các cột bắt buộc: `id`, `name`, `lat`, `lon` (cột `elev` là tùy chọn).
- Các tên cột đồng nghĩa được tự động ánh xạ:
  - `latitude` -> `lat`
  - `long`, `longitude` -> `lon`
  - `elevation` -> `elev`
- `id` và `name` được cắt khoảng trắng hai đầu (`strip`).
- `lat` và `lon` phải chuyển được sang số thực; nếu có ô không phải số, loader báo lỗi ngay kèm danh sách trạm vi phạm. `lat` phải nằm trong `-90..90`, `lon` trong `-180..360`; giá trị ngoài khoảng này thường do đảo nhầm hai cột nên bị từ chối.
- **Mọi `id` phải duy nhất và không được trống**; tệp metadata vi phạm sẽ bị từ chối.

### 3.2. Mẫu tên tệp (`stations.file_pattern`) và tệp chuỗi CSV trạm

- `file_pattern` mặc định là `"{id}.csv"` và **bắt buộc** chứa ít nhất một placeholder `{id}` hoặc `{name}` (ví dụ `"{name}.csv"` hoặc `"{id}_{name}.csv"`).
- Mỗi tệp trạm trong `stations.data_dir` là CSV (`utf-8-sig`), chuẩn hóa tên cột về chữ thường:
  - Bắt buộc có cột `date` và cột trùng tên biến trong `variables` (ví dụ `precip`, `tmax`).
  - Ngày viết dạng `YYYY-MM-DD` hoặc `YYYYMMDD`. Nếu có ngày không đọc được, biến đó dừng lại và lỗi nêu tên tệp cùng giá trị sai. Dòng có giá trị nhưng trống ngày bị bỏ qua và báo `warn` (`stations:<var>:no_date`).
  - Số thập phân dùng dấu chấm. Tệp có dòng nhiều giá trị hơn số cột ở dòng tiêu đề (dấu phẩy thập phân không đặt trong ngoặc kép, dấu phẩy thừa cuối dòng) bị từ chối, vì các cột sẽ bị lệch.
  - Giá trị không phải số được coi là thiếu và báo `warn` (`stations:<var>:not_numeric`) kèm số ô của từng trạm.
  - Nếu có **ngày trùng lặp** trong cùng một tệp trạm, `bcflow` gom theo ngày (`groupby(level=0).first()`) — tức giữ **giá trị không khuyết đầu tiên theo thứ tự dòng đầu vào** của ngày đó — rồi sắp xếp tăng dần theo thời gian.
  - Tệp CSV trạm **không mang metadata đơn vị**: `bcflow` mặc định chuỗi trạm đã ở đúng đơn vị khai báo trong `VariableSpec.units` (ví dụ `precip` là `mm d-1`, `tmax` là `degC`).
- Xử lý giá trị khuyết và trạm thiếu:
  - **Mã thiếu `-99`**: với 6 biến chuẩn, giá trị từ `-99` trở xuống (`-99`, `-99.9`, `-999`...) là mã khuyết, nên `bcflow` phát `fail` (`stations:<var>:minus_99`) và **dừng biến đó**. Hãy để trống ô khi thiếu số liệu. Với biến tùy chỉnh, giá trị đúng bằng `-99` chỉ phát `warn` và vẫn được dùng như giá trị thật.
  - Trạm có trong metadata nhưng thiếu tệp CSV hoặc thiếu cột `date`/`<var>` sẽ được **bỏ qua kèm cảnh báo `warn`** (`stations:<var>:missing_file` hoặc `stations:<var>:missing_column`), các trạm còn lại vẫn tiếp tục chạy.
  - Nếu **không nạp được trạm nào** cho biến đó, pipeline ghi nhận `fail` (`stations:<var>:none_loaded`) và dừng xử lý biến đó.

## 4. Dữ liệu lưới quan trắc (`grid:`) và mô hình (`model:`)

### 4.1. Định dạng tệp và placeholder `{var}`

- Cả `grid.path`, `model.hist`, `model.sim` đều hỗ trợ **NetCDF** (`.nc`, `.nc4`, `.netcdf`) và **Zarr** (thư mục `.zarr` hoặc thư mục chứa `.zgroup`/`zarr.json`).
- Trong `model.hist` và `model.sim`:
  - Nếu đường dẫn chứa `{var}` (ví dụ `CNRM-ESM2-1_historical_r1i1p1f2_{var}_gr.nc`), `{var}` được thay bằng tên biến trong tệp theo `model.var_map[variable]` (bố cục mỗi biến một tệp như CMIP6).
  - Nếu không chứa `{var}`, `bcflow` mở cùng một tệp chứa nhiều biến.
- `grid.path` trỏ đến một tệp NetCDF/Zarr chứa các biến được ánh xạ qua `grid.var_map`.
- Chiều phụ chỉ có một giá trị (ví dụ `height = 1`) được bỏ tự động; chiều phụ có nhiều giá trị gây lỗi nêu tên chiều đó.
- **Đường dẫn có dấu trên Windows**: thư viện NetCDF thường không mở được tệp nằm trong thư mục có dấu tiếng Việt. `bcflow` thử việc này trên máy đang chạy và báo lỗi trước khi tính, cho cả tệp đầu vào NetCDF lẫn `output.path`. Hãy dùng tên thư mục không dấu. Tệp CSV, YAML và JSON không bị ảnh hưởng.

### 4.2. Tự động nhận diện trục tọa độ (`"auto"`)

Mặc định `lat_name: auto`, `lon_name: auto`, `time_name: auto` (không phân biệt hoa/thường):

- Trục thời gian (`loaders._TIME_NAMES`): tìm lần lượt `time`, `t`, `date`, `valid_time`, sau đó đổi tên về `"time"`. Nếu không thấy, phát `fail` (`<kind>:<var>:<role>:time_not_found`).
- Trục vĩ độ (`grouping._LAT_NAMES`): tìm lần lượt `lat`, `latitude`, `nav_lat`, `y_latitude`, `y`.
- Trục kinh độ (`grouping._LON_NAMES`): tìm lần lượt `lon`, `longitude`, `nav_lon`, `x_longitude`, `x`.
- Thứ tự ưu tiên đặt tọa độ địa lý thực (`lat`/`lon`/`nav_lat`/`nav_lon`) trước chỉ số lưới (`y`/`x`) để nhận diện đúng lưới cong 2-D. Nếu tệp dùng tên khác, đặt tường minh `lat_name`/`lon_name`/`time_name`.

### 4.3. Quy ước lưới quan trắc tham chiếu (`grid:`)

- Lưới tham chiếu **bắt buộc có trục `lat` và `lon` 1-D thẳng góc (rectilinear)** (loader không yêu cầu khoảng cách giữa các ô phải đều nhau); lưới 2-D cong sẽ bị từ chối (`grid:<var>:ref:not_regular`).
- `grid.region` (tùy chọn): hộp cắt `{lat: [min, max], lon: [min, max]}` với `min < max`. Nếu hộp cắt không chứa ô nào, phát `fail` (`grid:<var>:ref:empty_region`).
- Loại bỏ ô toàn `NaN`: `scan_grid()` quét từng năm (`chunk = 365` bước thời gian) để lập mặt nạ `has_data`; mọi ô hoàn toàn không có dữ liệu (ví dụ ô biển) bị loại khỏi `TargetGrid` và sẽ ghi thành `NaN` trong tệp đầu ra. Nếu không còn ô nào có dữ liệu, phát `fail` (`grid:<label>:ref:empty`).
- **Yêu cầu cho `targets:` đa biến trên lưới**: mọi biến trong cùng một `target` được sắp xếp theo `(lat, lon)` và phải có **trục `lat` và `lon` trùng khớp** về kích thước và giá trị trong sai số tuyệt đối `atol = 1e-6` (nếu lệch sẽ phát `fail` `grid:<label>:axes_mismatch`). Mặt nạ ô hợp lệ của target đa biến là giao (`intersect_grid_masks`) của các biến trong target.

### 4.4. Trích xuất dữ liệu mô hình cho trạm (`extract.py`)

Khi dùng `stations:`, `extract_nearest()` lấy ô mô hình gần nhất cho từng trạm:

- Hỗ trợ cả **lưới 1-D đều** (tìm chỉ số gần nhất theo `lat`/`lon`) và **lưới 2-D cong (curvilinear)** (tìm láng giềng gần nhất bằng `KDTree` trên mặt cầu đơn vị để tránh méo khoảng cách ở vĩ độ cao).
- Khoảng cách kinh độ luôn tính theo chiều ngắn nhất quanh Trái Đất, nên có thể dùng lẫn hệ `0..360` và `-180..180`, và trạm sát kinh tuyến 0 hoặc 180 vẫn lấy đúng ô gần nhất.
- Nếu trạm nằm xa hơn một bước lưới so với rìa lưới mô hình (lưới cong: xa hơn khoảng cách từ ô gần nhất tới ô kề nó theo hàng hoặc cột), ô biên được dùng kèm cảnh báo `warn` (`extract:<var>:<role>:outside_grid`).
- `model.search_radius` (mặc định `1`, trong khoảng `0..5`): nếu ô gần nhất toàn `NaN` (ví dụ mặt nạ đất/biển), tìm các ô lân cận trong bán kính `+-search_radius` ô theo thứ tự khoảng cách tăng dần:
  - Tìm thấy ô thay thế -> cảnh báo `warn` (`extract:<var>:<role>:neighbor_cell`).
  - Không có ô hợp lệ nào trong bán kính -> giữ nguyên toàn `NaN` và cảnh báo `warn` (`extract:<var>:<role>:no_data`).

### 4.5. Nội suy lưới mô hình sang lưới quan trắc (`regrid.py`)

Khi dùng `grid:`, mô hình phải có lưới **1-D rectilinear** (`lat` và `lon` 1-D) và được regrid sang các ô hợp lệ của `TargetGrid` bằng tích ma trận thưa với 6 thuật toán:

| Thuật toán (`regrid`) | Mô tả | Tham số `regrid_params` | Khuyến nghị |
| :--- | :--- | :--- | :--- |
| `nearest` | Ô nguồn gần nhất, không làm mượt | Không | Kiểm thử nhanh hoặc dữ liệu rời rạc |
| `idw` | Trọng số nghịch đảo khoảng cách trên mặt cầu (`w ~ 1/d^power`) | `neighbours` (số nguyên `1..16`, mặc định `4`), `power` (số `> 0`, mặc định `2.0`) | Điều chỉnh độ mượt cục bộ |
| `bilinear` | Nội suy song tuyến trên 4 ô bao quanh | Không | Mặc định cho nhiệt độ, gió, bức xạ, độ ẩm |
| `bicubic` | Tích chập lập phương Keys (1981) trên lưới 4x4 | Không | Trường liên tục cần độ mượt cao |
| `conservative` | Bảo toàn diện tích chồng lấp bậc nhất trên mặt cầu (Jones, 1999) | Không | Mặc định cho `precip` (giữ tổng lượng mưa theo diện tích) |
| `patch` | Hồi quy bình phương tối thiểu đa thức bậc 2 trên lưới 4x4 | Không | Trường mượt, tương tự ý tưởng ESMF patch |

`regrid_params` chứa tên tham số khác hoặc giá trị ngoài khoảng trên sẽ bị từ chối ngay khi đọc cấu hình.

Các quy tắc an toàn khi regrid:

- **Xử lý giá trị `NaN` từ mô hình**: trọng số được chuẩn hóa lại trên các ô nguồn hợp lệ; nếu **tổng trọng số hợp lệ `< 0.5`**, ô đích nhận giá trị `NaN`. Nếu có ô đích toàn `NaN`, QA `regrid:<var>:<role>:<method>` chuyển sang `warn`.
- **Cắt cận vật lý sau regrid (`_clip`)**: `bicubic` và `patch` có thể tạo giá trị vượt ngưỡng (ví dụ mưa hơi âm cạnh ô khô), nên kết quả regrid của `hist` và `sim` được cắt ngay theo `spec.bounds` trước khi hiệu chỉnh.
- Tự động xử lý đường nối kinh độ `0/360` cho lưới toàn cầu, kể cả khi mô hình và lưới tham chiếu bắt đầu ở kinh độ khác nhau (`0..360` và `-180..180`).
- Mô hình chỉ có một hàng hoặc một cột ô vẫn dùng được: giá trị được lặp lại theo chiều đó.
- **Ô đích nằm ngoài lưới mô hình** (xa hơn một bước lưới so với rìa) được báo `warn` (`regrid:<var>:<role>:outside_grid`). `conservative` để trống (`NaN`) các ô không có ô mô hình nào chồng lên; `patch` ngoại suy nên có thể sai rất xa; các thuật toán còn lại lặp lại giá trị ở rìa. Hãy dùng tệp mô hình phủ hết vùng, hoặc cắt lưới tham chiếu bằng `grid.region`.

## 5. Đơn vị và chuyển đổi tự động (`units.py`)

`bcflow` dùng Pint/CF thông qua `xsdba.units` để đưa `ref`, `hist`, `sim` về cùng một đơn vị đích (`spec.units`):

- **Chuyển đổi trực tiếp theo Pint/CF**: ví dụ `K` -> `degC`, `mm/day` -> `mm d-1`, `W m-2` -> `MJ m-2 d-1`, `%` -> `1`.
- **Cầu nối mật độ nước cho lượng mưa (`1000 kg m-3`)**: tự động chuyển đổi hai chiều giữa thông lượng khối lượng và tốc độ độ sâu, cụ thể `1 kg m-2 s-1 = 1 mm s-1 = 86400 mm d-1`.
- **Ghi đè đơn vị bị thiếu hoặc sai (`grid.units` / `model.units`)**:
  - Nhiều tệp sinh bởi CDO ghi thuộc tính `units = "var_unit"`. Với `grid:`, `open_grid_reference()` kiểm tra đơn vị bằng `str2pint()` ngay khi mở tệp; nếu không hợp lệ sẽ phát `fail` (`grid:<var>:ref:bad_units`) và yêu cầu đặt `grid.units.<var>`.
  - Tương tự, có thể đặt `model.units.<var>` để ghi đè thuộc tính `units` của tệp mô hình (`hist` và `sim`).
- Nếu tệp raster thiếu thuộc tính `units`, `to_units()` phát `warn` (`units:<var>:<role>:missing`) và giả định đã ở đúng đơn vị đích.
- Nếu đơn vị không tương thích thứ nguyên hoặc chuỗi không nhận diện được, phát `fail` (`units:<var>:<role>:incompatible`).
- **Ngưỡng phải viết kèm đơn vị** đổi được sang đơn vị của biến, ví dụ `adapt_freq_thresh: "1 mm d-1"`; điều này áp dụng cho `adapt_freq_thresh`, `jitter_under_thresh`, `thresh`, `cluster_thresh` và các tham số ngưỡng khác của phương pháp. Ngoại lệ duy nhất là `thresh` của `parametric_quantile_mapping`, có thể là số trần tính theo đơn vị của dữ liệu.
- `validate` kiểm tra trước các đơn vị viết trong cấu hình (`model.units`, `grid.units`, `custom_variables.<var>.units`) và mọi ngưỡng nói trên, kể cả ngưỡng bắt buộc còn thiếu của `loci` và `extreme_values`.

## 6. Trục thời gian và lịch (`timeaxis.py`)

`bcflow` làm việc trên **dữ liệu ngày (daily)**:

1. **Chuẩn hóa mốc giờ về `00:00` (`to_daily`)**: mọi nhãn thời gian của `ref`, `hist`, `sim` được làm tròn xuống đầu ngày (`floor("D")`), vì nhiều GCM (ví dụ CNRM-ESM2-1) gắn mốc `12:00` trong khi trạm gắn `00:00`.
2. **Từ chối dữ liệu dưới ngày (`sub_daily`)**: nếu sau `floor("D")` có từ 2 bước thời gian trở lên rơi vào cùng một ngày, pipeline ghi nhận `fail` (`time:<var>:<role>:sub_daily`) và dừng lại — phải tổng hợp về bước ngày trước khi đưa vào `bcflow`.
3. **Đồng bộ lịch (calendar)**: nếu lịch của `ref` khác lịch của `model.hist` (ví dụ `standard` so với `noleap` hoặc `360_day`), `bcflow` tự động chuyển `ref` sang lịch của `model.hist` (`convert_calendar(model_calendar, align_on="date")`, ví dụ bỏ ngày 29/02 khi chuyển sang `noleap`).
4. **Giao ngày chung giữa `ref` và `hist`**: chỉ giữ các ngày cùng có mặt ở cả hai chuỗi (`xr.align(..., join="inner")`). Nếu không có ngày chung nào, phát `fail` (`time:<var>:no_common_days`). Riêng `sim` giữ nguyên khoảng thời gian tương lai của nó (chỉ chạy bước `floor("D")`).
5. **Tối ưu cắt năm của `model.hist` (`_reference_years`)**: trước khi trích xuất/regrid, nếu trục thời gian của `model.hist` tăng đơn điệu, `bcflow` cắt trước `model.hist` theo khoảng `[năm_đầu_ref, năm_cuối_ref]` (ví dụ cắt CMIP6 1850–2014 xuống 1980–2014) để tiết kiệm RAM và thời gian đọc mà không làm thay đổi kết quả.

## 7. Thời kỳ, độ phủ, phân nhóm, tiền xử lý và đa biến

### 7.1. Thời kỳ hiệu chỉnh/kiểm định và độ phủ (`periods:`, `coverage.py`)

- `periods.calibration`: khoảng năm/ngày dùng để huấn luyện (`ref` và `hist`). Nếu bỏ trống, dùng toàn bộ khoảng chung của `ref` và `hist`.
- `periods.validation`: khoảng giữ lại độc lập để đánh giá trước/sau hiệu chỉnh.
  - **Bắt buộc** có `calibration` nếu đặt `validation`.
  - `calibration` và `validation` **không được chồng lấp**.
  - Nếu bỏ trống `validation`, đánh giá chỉ chạy trên giai đoạn hiệu chỉnh và phát cảnh báo `warn` (`evaluation:<var>:in_sample`).
- `periods.min_coverage` (mặc định `0.8`, trong `(0, 1]`): tỷ lệ ngày có dữ liệu hợp lệ tối thiểu trong giai đoạn hiệu chỉnh. Trạm/ô lưới dưới ngưỡng được báo `warn` (`coverage:<var>:low`) nhưng **vẫn được giữ lại và hiệu chỉnh** (ô không có ngày hợp lệ nào sẽ ra toàn `NaN`).
- **Cảnh báo chuẩn khí hậu WMO `< 30` năm**: nếu độ dài giai đoạn hiệu chỉnh làm tròn 1 chữ số thập phân `< 30` năm (`CLIMATE_YEARS = 30`), phát `warn` (`coverage:<var>:short_period`).

### 7.2. Phân nhóm mùa, cửa sổ trượt và kiểm tra cỡ mẫu (`grouping.py`)

- `group`: `"month"` (mặc định, 12 nhóm), `"season"` (4 mùa DJF/MAM/JJA/SON), `"dayofyear"` (365/366 nhóm), `"none"` (1 nhóm cả năm).
- `window` (số nguyên `>= 1`, mặc định `1`): số ngày gộp quanh mỗi ngày trong năm.
  - **Cấm** đặt `window > 1` khi `group: none` (lỗi schema).
  - Nếu đặt `window > 1` với `group: month` hoặc `group: season`, `sample_size_qa()` phát cảnh báo `warn` (`grouping:<var>:window_units`) vì `window` tính bằng ngày chứ không phải tháng/mùa.
  - Khi hiệu chỉnh bằng `quantile_delta_mapping` với `window > 1`, `bcflow` xếp hạng mỗi ngày của kịch bản trong cả cửa sổ, giống lúc huấn luyện. Nếu có `pool_dims` thì xếp hạng chung cho các trạm được gộp. Với mưa, tổng lượng và các trận mưa lớn sát quan trắc hơn rõ rệt, nhưng đợt mưa dài nhất trong năm lại lệch nhiều hơn; với nhiệt độ, thay đổi nhỏ hơn và không theo một chiều.
  - Đến bản 0.4.0, `bcflow` theo mặc định của xsdba (bản 0.7 đến 0.9): chỉ xếp hạng giữa các giá trị của đúng ngày đó trong năm. Muốn có lại kết quả cũ, đặt `adjust_params: {rank_window: false}`; cách này chạy nhanh hơn.
  - Với `group: dayofyear`, `interp: linear` (mặc định của mọi biến trừ `precip`) nội suy trên cả ngày lẫn phân vị nên chậm: khoảng 2 đến 4 giây mỗi ô, tùy máy, cho kịch bản 86 năm. Đặt `adjust_params: {interp: nearest}` nhanh hơn khoảng 3 lần, còn sai số gần như không đổi.
- `pool_dims` (danh sách chiều, ví dụ `["station"]`): chuyển thành `add_dims` của `xsdba.Grouper` để gộp mẫu qua nhiều trạm/ô.
- `nquantiles` là số nguyên `>= 1`, hoặc danh sách các mức phân vị tăng dần trong `0..1`, ví dụ `[0.05, 0.5, 0.95]`.
- Kiểm tra cỡ mẫu (`sample_size_qa`): với phương pháp có `nquantiles`, nếu số phân vị `> effective_samples // 3` sẽ phát `warn` (`grouping:<var>:sample_size`).

### 7.3. 14 phương pháp, `targets:` đa biến và hậu xử lý `post:`

`bcflow` đăng ký 14 phương pháp trong `METHOD_CATALOG` (`src/bcflow/discovery.py`), chia thành 3 họ (`family`):

- **`train_adjust` đơn biến (`min_vars = 1`)**:
  - Từ `xsdba`: `empirical_quantile_mapping`, `detrended_quantile_mapping`, `quantile_delta_mapping`, `scaling`, `loci` (yêu cầu `thresh`).
  - Cài đặt native của `bcflow` (`src/bcflow/native.py`): `variance_scaling`, `parametric_quantile_mapping`, `power_transformation`.
- **`train_adjust` đa biến (`min_vars = 2`)**: `principal_components`, `mbcn`.
- **`adjust_only` đa biến (`min_vars = 2`, không tạo `adj.nc`, không nhận `train_params`)**: `npdf_transform`, `otc` (cần gói tùy chọn `POT`, `supports_projection = false`), `dotc` (cần `POT`, `supports_projection = true`).
- **`post` (`min_vars = 1`, chỉ dùng trong `post:`)**: `extreme_values` (yêu cầu `cluster_thresh`).

Quy tắc cấu hình `targets:` và `post:`:

- Nếu khai báo `targets:`, danh sách không được rỗng; tên các target không được trùng; mỗi biến trong `variables` phải thuộc **đúng một** target (không thiếu, không chồng lấp giữa các target).
- Phương pháp đa biến (`min_vars >= 2`) bắt buộc khai báo qua `targets:` (không dùng được trong `correction:` đơn biến).
- Khi có `targets:`, target quyết định cách hiệu chỉnh. Các trường `method`, `group`, `window`, `pool_dims`, `post` đặt ở `correction.<var>` không có tác dụng và được báo `warn` (`targets:<var>:correction_ignored`); với target nhiều biến thì `adapt_freq`, `train_params`, `adjust_params` cũng vậy.
- Tên tham số trong `train_params` và `adjust_params` phải thuộc phương pháp đang dùng; `validate` báo tên sai kèm danh sách tên hợp lệ. Với target một biến, tham số của target được gộp lên trên tham số ở `correction.<var>`, và `validate` kiểm tra bộ tham số sau khi gộp.
- **`mbcn` bắt buộc `group: none`** (kiểm tra ngay ở tầng schema).
- Với phương pháp đa biến, ngày nào của mô hình thiếu số ở một biến thì mọi biến của target đều để trống ngày đó.
- `mbcn`, `dotc` và `principal_components` cần mỗi biến có số liệu và có thay đổi. Ở trạm/ô mà một biến trống hoặc chỉ mang một giá trị (ví dụ mô hình không mưa cả tháng), `dotc` và `principal_components` để trống nhóm đó (tháng, mùa), còn `mbcn` để trống cả chuỗi của trạm/ô, kèm cảnh báo (`adjust:<var>:non_finite`). Các trạm/ô khác không bị ảnh hưởng.
- `dotc` mặc định **cộng** thay đổi của mô hình cho mọi biến, kể cả mưa. Muốn nhân với mưa thì đặt `adjust_params: {kind: {precip: "*"}}`.
- Phương pháp họ `adjust_only` (`npdf_transform`, `otc`, `dotc`) không chấp nhận `train_params`.
- Phương pháp có `supports_projection: false` (`otc`) bị từ chối bởi cả `validate` và `run` khi cấu hình target chiếu sang `sim`, theo hai đường báo lỗi khác nhau: `validate` trả về lỗi trường tại `targets[i].method`, còn `run` phát mục kiểm tra QA `method:<target>:no_projection`; vì vậy một lượt chạy `otc` thông thường sẽ không đi tới bước đánh giá hay bỏ qua `validation`.
- Hậu xử lý `post:` áp dụng sau bước hiệu chỉnh chính, chỉ cho target một biến (hiện hỗ trợ `extreme_values` với `train_params.cluster_thresh`, mặc định `adjust_params: {frac: 0.70, power: 3}`). Xem mẫu tại [example_multivariate_stations.yaml](../../configs/example_multivariate_stations.yaml) và [example_post_extreme_values.yaml](../../configs/example_post_extreme_values.yaml).

### 7.4. Tiền xử lý, tính tái lập (`SEED = 0`) và tránh chạy `adapt_freq` hai lần

- **Hạt giống cố định `SEED = 0`** (`src/bcflow/preprocess.py`): mọi bước ngẫu nhiên (zero-jitter, `adapt_freq`, phép xoay ngẫu nhiên của `mbcn`/`npdf_transform`) đều dùng hạt giống cố định `0`, đảm bảo hai lần chạy với cùng dữ liệu, cùng cấu hình và cùng phiên bản thư viện cho ra kết quả giống hệt nhau. Ngoại lệ là `otc` và `dotc`: `xsdba` tự bốc số ngẫu nhiên không theo hạt giống này, nên giá trị từng ngày khác nhau giữa hai lần chạy, còn trung bình gần như không đổi.
- **Mưa từng ngày phụ thuộc vào cách chia khối:** với phương pháp dùng phân vị, `adapt_freq` và zero-jitter rút số ngẫu nhiên một lần cho cả khối ô, hoặc cho mọi trạm cùng lúc. Vì vậy đổi `grid.block_size`, `grid.region` hay danh sách trạm sẽ đổi lượng mưa của một số ngày, có ngày tới hàng chục mm. Trung bình, tỷ lệ ngày mưa và phân vị 99 gần như không đổi. Khi so sánh các lần chạy, hãy giữ nguyên ba mục này.
- **Phiên bản `xsdba` cũng đổi mưa của một số ngày:** bản 0.7.0 và 0.9.0 xếp hạng lệch nhau do làm tròn, nên `interp: nearest` có lúc lấy hệ số của phân vị bên cạnh. Trung bình, tỷ lệ ngày mưa và phân vị 99 gần như không đổi. `manifest.json` ghi bản đã dùng ở `xsdba_version`; khi so sánh các lần chạy, hãy xem cả mục này.
- **Zero-jitter (`jitter_under_thresh`)**: với biến đơn biến có `jitter_under_thresh` (như `precip`: `"0.01 mm d-1"`) và phương pháp có `uses_quantiles = true`, các giá trị nhỏ hơn ngưỡng được thay bằng nhiễu đều dương dưới ngưỡng trước khi huấn luyện/hiệu chỉnh; ở bước khôi phục cuối cùng, mọi giá trị sau hiệu chỉnh nhỏ hơn ngưỡng đều được gán về `0.0` bất kể giá trị đầu vào ban đầu.
- **Hiệu chỉnh tần suất ngày mưa (`resolve_adapt_freq`)**: luôn dùng cơ chế có sẵn của `xsdba`, áp dụng cho cả chuỗi huấn luyện lẫn chuỗi được hiệu chỉnh.
  - Phương pháp có `native_adapt_freq = true` (EQM/DQM/QDM): khi `adapt_freq = true` (mặc định của `precip`), `bcflow` truyền `adapt_freq_thresh` vào `train_params`. Giá trị người dùng đặt trong `train_params.adapt_freq_thresh` được ưu tiên.
  - Phương pháp đơn biến khác (`scaling`, `loci`, ...): không áp dụng `adapt_freq` và phát `warn` (`adapt_freq:<var>:skipped`). Đặt `correction.<var>.adapt_freq: false` để bỏ cảnh báo này.
- **Cắt cận vật lý sau hiệu chỉnh (`clip_to_bounds`)**: mọi biến có `bounds` khác `(None, None)` được cắt về `[low, high]`; nếu có giá trị bị cắt sẽ phát `warn` (`bounds:<var>:clipped`), ngược lại `pass` (`bounds:<var>:ok`).

## 8. Bảng đối chiếu nhanh mã QA và tạo dữ liệu thử

### 8.1. Bảng đối chiếu mã QA (`pass` / `warn` / `fail`)

| Mã QA (`name`) | Trạng thái | Ý nghĩa / Hành động khắc phục |
| :--- | :--- | :--- |
| `stations:<var>:loaded` | `pass` | Đã nạp dữ liệu trạm thành công |
| `stations:<var>:missing_file` | `warn` | Một số trạm thiếu tệp CSV theo `file_pattern` (đã bỏ qua) |
| `stations:<var>:missing_column` | `warn` | Một số tệp trạm thiếu cột `date` hoặc `<var>` (đã bỏ qua) |
| `stations:<var>:not_numeric` | `warn` | Một số ô không phải số nên được coi là thiếu; viết số thập phân bằng dấu chấm |
| `stations:<var>:no_date` | `warn` | Một số dòng có giá trị nhưng trống ngày nên bị bỏ qua |
| `stations:<var>:minus_99` | `fail` / `warn` | Dữ liệu trạm chứa mã khuyết `-99` hoặc thấp hơn; hãy để trống ô (`warn` với biến tùy chỉnh) |
| `stations:<var>:none_loaded` | `fail` | Không nạp được trạm nào cho biến này |
| `grid:<var>:ref:bad_units` | `fail` | Đơn vị lưới tham chiếu không hợp lệ (ví dụ `"var_unit"`); đặt `grid.units.<var>` |
| `grid:<var>:ref:not_regular` | `fail` | Lưới tham chiếu không có trục `lat`/`lon` 1-D |
| `grid:<var>:ref:empty_region` | `fail` | `grid.region` không chứa ô nào |
| `grid:<label>:axes_mismatch` | `fail` | Các biến trong cùng `target` đa biến có trục `lat`/`lon` lệch quá `1e-6` |
| `grid:<label>:ref:empty` | `fail` | Không còn ô hợp lệ nào trên lưới tham chiếu |
| `grid:<source>:latlon_not_found` | `fail` | Không nhận diện được trục `lat`/`lon`; đặt `lat_name`/`lon_name` |
| `<kind>:<var>:<role>:missing_file` | `fail` | Không tìm thấy tệp NetCDF/Zarr của `grid` hoặc `model` |
| `<kind>:<var>:<role>:missing_variable` | `fail` | Không thấy biến trong `var_map` bên trong tệp |
| `<kind>:<var>:<role>:time_not_found` | `fail` | Không nhận diện được trục thời gian; đặt `time_name` |
| `extract:<var>:<role>:nearest` | `pass` | Đã trích xuất ô gần nhất cho các trạm |
| `extract:<var>:<role>:outside_grid` | `warn` | Trạm nằm ngoài rìa lưới mô hình quá 1 bước lưới (dùng ô biên) |
| `regrid:<var>:<role>:outside_grid` | `warn` | Ô tham chiếu nằm ngoài rìa lưới mô hình quá 1 bước lưới (lặp lại giá trị rìa; `conservative` để trống, `patch` ngoại suy) |
| `extract:<var>:<role>:neighbor_cell` | `warn` | Ô gần nhất toàn `NaN`; đã chuyển sang ô lân cận trong `search_radius` |
| `extract:<var>:<role>:no_data` | `warn` | Không có ô mô hình hợp lệ nào trong `search_radius` |
| `regrid:<var>:<role>:<method>` | `pass` / `warn` | Regrid hoàn tất (`warn` nếu có ô đích toàn `NaN`) |
| `units:<var>:<role>:missing` | `warn` | Tệp raster thiếu thuộc tính `units`; giả định đúng đơn vị đích |
| `units:<var>:<role>:incompatible` | `fail` | Không thể chuyển đổi đơn vị sang đơn vị đích |
| `units:<var>:summary` | `pass` | Tổng kết đồng nhất đơn vị cho biến |
| `time:<var>:<role>:sub_daily` | `fail` | Dữ liệu có nhiều mốc trong cùng 1 ngày; cần tổng hợp về ngày |
| `time:<var>:no_common_days` | `fail` | `ref` và `model.hist` không có ngày chung nào |
| `time:<var>:aligned` | `pass` | Đã đồng bộ trục ngày và lịch giữa `ref` và `hist` |
| `coverage:<var>:ok` / `low` | `pass` / `warn` | Kiểm tra tỷ lệ ngày hợp lệ so với `periods.min_coverage` |
| `coverage:<var>:short_period` | `warn` | Giai đoạn hiệu chỉnh ngắn hơn chuẩn 30 năm của WMO |
| `grouping:<var>:window_units` | `warn` | Dùng `window > 1` với `group: month` hoặc `season` |
| `grouping:<var>:sample_size` | `pass` / `warn` | Kiểm tra số mẫu mỗi nhóm so với `3 * nquantiles` |
| `preprocess:<var>:jitter` | `pass` | Đã áp dụng seeded zero-jitter |
| `adapt_freq:<var>:applied` | `pass` | Đã áp dụng hiệu chỉnh tần suất ngày mưa có sẵn của `xsdba` |
| `adapt_freq:<var>:skipped` | `warn` | Phương pháp không hỗ trợ `adapt_freq` nên bước này không chạy |
| `consistency:tmax_tmin:inverted` / `ok` | `warn` / `pass` | Đếm số ngày `tmax` sau hiệu chỉnh thấp hơn `tmin` (giá trị được giữ nguyên) |
| `method:<label>:invalid_family` / `no_projection` / `min_vars` / `unavailable` | `fail` | Lỗi tương thích họ phương pháp, chiếu `sim`, số biến hoặc thiếu gói `POT` |
| `targets:<var>:correction_ignored` | `warn` | `correction.<var>` có trường không còn tác dụng vì đã khai báo `targets:` |
| `target:<name>:station_intersection` | `warn` / `fail` | Bỏ bớt trạm không có mặt ở đủ mọi biến của target (`fail` nếu còn 0 trạm) |
| `target:<name>:time_intersection` | `fail` | Các biến trong target đa biến không còn ngày chung |
| `periods:<label>:calibration_empty` | `fail` | Không có dữ liệu trong khoảng `periods.calibration` |
| `resources:<label>:memory` | `warn` | 1 block vượt ngân sách RAM ước tính; hạ xuống 1 worker (cân nhắc giảm `block_size`) |
| `bounds:<var>:ok` / `clipped` | `pass` / `warn` | Kiểm tra và cắt giá trị ngoài `spec.bounds` |
| `adjust:<var>:non_finite` | `warn` | Hiệu chỉnh tạo `NaN`/`inf` ở nơi mô hình có giá trị hợp lệ; thường do thiếu quan trắc trong kỳ hiệu chỉnh hoặc, với phương pháp đa biến, một biến không đổi ở đó |
| `train_adjust:<var>:done` | `pass` | Hoàn tất huấn luyện và hiệu chỉnh cho biến |
| `evaluation:<var>:calibration` / `validation` | `pass` / `warn` | Kết quả đánh giá trước/sau (`warn` nếu có trạm/ô không giảm `\|mean_bias\|`) |
| `evaluation:<var>:in_sample` | `warn` | Không đặt `periods.validation`, điểm số chỉ phản ánh trong mẫu |
| `evaluation:<var>:<label>:skipped` | `warn` | Bỏ qua đánh giá kỳ tương ứng (thiếu dữ liệu hoặc phương pháp không hỗ trợ) |
| `evaluation:precip:<label>:wet_days_skipped` | `warn` | Bỏ qua riêng `wet_day_freq_diff`, `rx1day_bias`, `r95p_bias`, `cdd_bias`, `cwd_bias` vì `adapt_freq_thresh` không đổi được sang đơn vị dữ liệu (ví dụ gõ `1,0 mm d-1` thay vì `1.0 mm d-1`). Nếu phương pháp dùng ngưỡng này khi huấn luyện, như phương pháp mặc định, cả biến lỗi với `pipeline:precip:exception` |
| `pipeline:<label>:exception` / `writers:<var>:exception` | `fail` | Ngoại lệ khi chạy biến/target hoặc khi ghi tệp (được cô lập theo từng biến); phần `Cause:` trong thông báo nêu lỗi gốc của thư viện |
| `writers:config:skipped` | `warn` | Không ghi được `config.json` vì JSON không lưu được cấu hình truyền cho `write_run()` từ Python; kết quả vẫn được ghi đủ |

### 8.2. Tạo bộ dữ liệu thử và tham chiếu cấu hình mẫu

Bạn có thể tạo nhanh bộ dữ liệu tổng hợp (gồm cả trạm CSV, mô hình NetCDF và lưới quan trắc `obs_grid.nc` có thuộc tính `"var_unit"` giống CDO) bằng [make_toy_data.py](../../scripts/make_toy_data.py):

```bash
uv run python scripts/make_toy_data.py
```

Script ghi vào `data/toy/` các tệp sau:

- `data/toy/weather_stations.csv` (3 trạm `ST01`, `ST02`, `ST03`)
- `data/toy/weather/<id>.csv` (21 năm dữ liệu ngày `date,precip,tmax`)
- `data/toy/model_hist_{var}.nc` và `data/toy/model_sim_{var}.nc` (`pr`, `tasmax` trên lưới 6x6 có sai số hệ thống cố ý)
- `data/toy/obs_grid.nc` (lưới quan trắc 0.5 độ, gắn giờ `12:00`, có góc ô biển `NaN` và `units="var_unit"`)

Sau đó có thể kiểm tra và chạy ngay các cấu hình dùng dữ liệu toy như [example_toy.yaml](../../configs/example_toy.yaml), [example_grid.yaml](../../configs/example_grid.yaml) hoặc [example_multivariate_stations.yaml](../../configs/example_multivariate_stations.yaml) (xem chi tiết các lệnh dòng lệnh tại [cli.md](cli.md)). Riêng cấu hình lưới thực tế [cnrm_obs_vietnam.yaml](../../configs/cnrm_obs_vietnam.yaml) **không** dùng dữ liệu do `make_toy_data.py` tạo ra mà yêu cầu các tệp `OBS.Vietnam` và GCM riêng được liệt kê trong [HUONG_DAN_SU_DUNG.md](../../HUONG_DAN_SU_DUNG.md).
