# Cài đặt và chạy Thai Software Factory

Factory này là **chương trình Python độc lập**, chạy trên máy của anh và gọi
Codex CLI hoặc Claude Code. Video Warp chỉ cung cấp ý tưởng về quy trình điều
phối, review, đo lường và cải tiến. Toàn bộ trạng thái, ngân sách vòng sửa, Git
worktree và kiểm thử được runtime trong repository quản lý.

## 1. Chuẩn bị môi trường

Cần Python **3.11 trở lên**, Git và macOS hoặc Linux. Cài và xác thực một trong
hai provider CLI theo hướng dẫn chính thức của provider. Adapter Claude dùng
các flag headless được tài liệu hóa cho **Claude Code 2.1.259+**. Project Python
không cần thư viện runtime bên ngoài.

Trong lúc [PR #1](https://github.com/ngoluuduythai/Warp-Factories/pull/1) chưa
merge, clone nhánh triển khai dưới đây; `main` mới chỉ có phần khởi tạo. Sau khi
PR merge, có thể dùng nhánh mặc định. Clone và kiểm tra:

```sh
git clone --branch factory/native-blueprint https://github.com/ngoluuduythai/Warp-Factories.git
cd Warp-Factories
python3 factory.py --help
python3 factory.py doctor --provider codex
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Nếu chọn Claude, đổi lệnh kiểm tra thành:

```sh
python3 factory.py doctor --provider claude
```

`doctor` kiểm tra các điều kiện trên máy, không gọi model và không xác nhận
phiên đăng nhập có thể sử dụng model. Khi chạy task thật, CLI của provider sử
dụng cách xác thực và tính phí của chính nó.

Git cần identity thật để host tạo commit. Có thể kiểm tra cấu hình trong target
repo bằng `git var GIT_AUTHOR_IDENT` và `git var GIT_COMMITTER_IDENT`. Repository
ứng dụng cũng phải có toolchain và dependencies cần cho các lệnh test của nó.

Có thể dùng trực tiếp `python3 factory.py`; cài package là tùy chọn:

```sh
python3 -m pip install -e .
software-factory --help
```

### Thử ngay một task mẫu có lỗi thật

Từ thư mục factory, tạo repository demo mới rồi chạy task có sẵn:

```sh
python3 scripts/create_demo.py ../factory-demo
python3 factory.py run \
  --repo ../factory-demo \
  --task examples/tasks/normalize-whitespace.json \
  --config factory.toml \
  --runs-dir ../factory-runs \
  --provider codex
```

Script đầu tạo Git repo tạm cho demo, có hàm `normalize_name` chưa xử lý khoảng
trắng liên tiếp và một regression test đang fail. Script không gọi model hay
remote. Lệnh `run` mới gọi provider thật để sửa lỗi, review và kiểm thử. Dùng một
thư mục demo chưa tồn tại; script không ghi đè thư mục cũ. Có thể đổi provider
thành `claude` khi CLI tương ứng đã sẵn sàng.

Kết quả mong đợi của task thật là code sửa đúng hành vi, các test pass và review
được ghi nhận tại cùng commit. Đây là mục tiêu của demo, không phải tuyên bố
rằng một model đã chạy thành công trong phiên triển khai này.

## 2. Chọn provider và giới hạn

File [factory.toml](../factory.toml) có ba nhóm:

```toml
[agents]
provider = "codex"
# model = "model-id-do-cli-ho-tro"
# executable = "/absolute/path/to/codex"

[workflow]
max_repairs = 2
max_agent_calls = 12
agent_timeout_seconds = 900
check_timeout_seconds = 300

[verification]
commands = [["python3", "-m", "unittest", "discover", "-s", "tests", "-v"]]
```

Mặc định runtime cho phép tối đa **hai lần sửa** sau triển khai đầu và **12 lần
gọi agent** trong một run. Đây là bộ đếm do chương trình cưỡng chế, không chỉ là
lời dặn trong prompt. Giới hạn agent/check tính theo từng lần gọi/lệnh, không
phải ngân sách USD cho cả task.

`--provider claude` hoặc `--provider codex` trên lệnh chạy chọn provider cho run.
`--model` cho phép chọn model cụ thể khi CLI đó hỗ trợ. Nếu bỏ model, factory
ghi nhận việc dùng cấu hình mặc định của provider, không suy đoán tên model
thực tế hoặc chi phí.

`[verification].commands` là lệnh dự phòng khi task không có lệnh riêng. Với một
repo khác, đặt đúng lệnh build/test của repo đó. Ví dụ:

| Loại project | Ví dụ verification argv |
| --- | --- |
| Python dùng unittest | `["python3", "-m", "unittest", "discover", "-s", "tests", "-v"]` |
| Python đặt package trong `src/` | `["env", "PYTHONPATH=src", "python3", "-m", "unittest", "discover", "-s", "tests", "-v"]` |
| Spring Boot dùng Maven Wrapper | `["./mvnw", "test"]` |
| Frontend có script `test` | `["npm", "test", "--", "--run"]` |

Các lệnh trên chỉ phù hợp khi project có tool/script tương ứng. Runtime chạy
argv trực tiếp trong worktree. Không nhập chuỗi như `cd app && npm test` hoặc
`bash -c ...`; dùng executable hay script test đã có trong project.

## 3. Viết task có điều kiện hoàn thành rõ

Lưu JSON ở một thư mục quản lý task bên ngoài target repo. Ví dụ sau thêm một
hàm tiện ích mới vào repo Python hiện có:

```json
{
  "id": "normalize-display-name",
  "title": "Normalize whitespace in display names",
  "description": "Add normalize_display_name(value: str) -> str in name_utils.py and focused unittest coverage in tests/test_name_utils.py.",
  "acceptance_criteria": [
    "Remove leading and trailing whitespace.",
    "Collapse consecutive spaces, tabs and newlines into one space.",
    "Return an empty string for empty or whitespace-only input.",
    "Preserve the letter case and non-whitespace characters.",
    "Add tests using Python's standard library."
  ],
  "verification": [
    ["python3", "-m", "unittest", "discover", "-s", "tests", "-v"]
  ],
  "allowed_paths": ["name_utils.py", "tests/test_name_utils.py"],
  "requires_plan_approval": false
}
```

Đổi mô tả, file và lệnh theo codebase thực tế trước khi chạy. Với Eyeview/EOSS
hoặc một project Spring Boot + React, nên bắt đầu bằng một lỗi nhỏ đã tái hiện
được và chỉ định lệnh test của phần bị ảnh hưởng. `--repo` trỏ tới checkout
project ứng dụng, không bắt buộc là repo factory.

Các trường task:

| Trường | Ý nghĩa |
| --- | --- |
| `id` | Slug ổn định, tối đa 80 ký tự; dùng để đối chiếu task giữa các benchmark |
| `title`, `description` | Kết quả cụ thể cần tạo và bối cảnh cần thiết |
| `acceptance_criteria` | Danh sách kết quả quan sát được, không để trống |
| `verification` | Danh sách argv; nếu bỏ qua thì dùng lệnh trong config |
| `allowed_paths` | Danh sách path/glob tương đối để kiểm tra phạm vi diff; tùy chọn |
| `requires_plan_approval` | Có dừng chờ duyệt kế hoạch trước khi triển khai hay không |
| `source_url` | Link issue/yêu cầu để truy vết; tùy chọn |

Task nhỏ đã rõ có thể để `requires_plan_approval: false`. Planner vẫn có thể
yêu cầu quyết định nếu phát hiện câu hỏi chưa giải quyết được. Với thay đổi hợp
đồng API, dữ liệu hoặc thiết kế cần anh quyết định, đặt thành `true`.

### Nhập yêu cầu từ GitHub issue

Nếu đã có issue và GitHub CLI sẵn sàng, có thể nhập phần mô tả vào một task file
mới. Anh vẫn chỉ định acceptance criteria và lệnh kiểm chứng rõ ràng:

```sh
python3 factory.py import-issue 123 \
  --github-repo OWNER/REPOSITORY \
  --acceptance "The reported regression is fixed and existing tests remain passing." \
  --verification '[["python3","-m","unittest","discover","-s","tests","-v"]]' \
  --output ../factory-task.json
```

Đổi số issue, repo và các điều kiện theo công việc thực tế. Có thể lặp lại
`--acceptance` hoặc thêm `--allowed-path` và `--requires-plan-approval`.
`import-issue` chỉ đọc issue và tạo file mới; không gọi agent, không thực thi
command được viết trong issue và không ghi đè task file có sẵn.

## 4. Chạy trên target repo

Từ thư mục factory:

```sh
python3 factory.py run \
  --repo /absolute/path/to/target-project \
  --task /absolute/path/to/task.json \
  --config factory.toml \
  --runs-dir /absolute/path/to/factory-runs \
  --provider codex
```

Thư mục `factory-runs` phải nằm **ngoài target repo**. Runtime tạo nhánh riêng
và worktree riêng từ commit đã chọn. Mặc định là `HEAD`; có thể dùng
`--base-ref COMMIT_OR_BRANCH` để chọn mốc khác. Những thay đổi chưa commit trong
checkout gốc được giữ nguyên và không trở thành đầu vào của worktree mới.

Factory lần lượt nghiên cứu, lập kế hoạch, triển khai, commit bằng host, review
và chạy các lệnh kiểm chứng. Nếu cần sửa, nó quay lại implementer trong giới
hạn đã đặt. Output JSON chỉ ra run directory; dùng đường dẫn đó để xem tiếp:

```sh
python3 factory.py status /absolute/path/to/factory-runs/RUN_ID
python3 factory.py report /absolute/path/to/factory-runs/RUN_ID
```

### Khi chờ duyệt kế hoạch

Đọc kế hoạch đã lưu và digest được hiển thị. Duyệt đúng revision đó bằng:

```sh
python3 factory.py resume /absolute/path/to/factory-runs/RUN_ID \
  --approve-plan EXACT_PLAN_HASH
```

Một hash khác không phải là phê duyệt kế hoạch hiện tại. Nếu kế hoạch đổi,
quyết định cũ không tự chuyển sang kế hoạch mới. `resume` làm việc trên run đã
lưu, không tạo task hay nhánh mới chỉ để né bộ đếm vòng sửa.

Nếu run dừng vì công cụ kiểm thử chưa sẵn sàng, sửa điều kiện đó rồi `resume`
để kiểm chứng lại commit không đổi; việc này không cần thêm một vòng sửa code.
Riêng trường hợp tiến trình chết ngay sau Git commit nhưng trước khi lưu
`current_head`, runtime chặn resume vì HEAD thực tế khác trạng thái đã lưu.
Anh cần kiểm tra branch/diff/commit được giữ lại, hoàn tất thủ công hoặc tạo task
mới từ branch/base đã kiểm tra. Không sửa SHA hay approval trong `run.json` để
bỏ qua kiểm tra này. Xem [hướng dẫn phục hồi](operations.md#manual-recovery-boundary).

## 5. Đọc kết quả đúng mức bằng chứng

`completed` nghĩa là runtime đã có scope hợp lệ, review và verification cho
đúng current commit. Nó không tự động có nghĩa là PR đã merge hoặc production
đã được triển khai. `awaiting_approval` và `blocked` là các trạng thái cần xử lý
điều kiện còn thiếu; `failed` chỉ ra run thất bại.

Phần evaluation phân biệt:

- **Succeeded:** các check được ghi nhận đã pass tại commit hiện tại.
- **Failed:** có bằng chứng thất bại, timeout, workspace thay đổi hoặc evidence
  thuộc commit khác.
- **Unavailable:** thiếu kết quả hoặc không khởi chạy được lệnh kiểm chứng.

Báo cáo cũng ghi duration, repair count, số lần gọi agent và usage provider thực
sự trả về. Nếu chỉ có token count, USD vẫn là unknown. Một số CLI có trường ước
lượng chi phí riêng. Giá trị này được tổng hợp riêng ở `reported_cost_usd`, gắn
nhãn `provider_reported_not_invoice`; không được mặc nhiên xem là hóa đơn hoặc
số tiền thực tế tiết kiệm được.

## 6. Tạo draft PR khi cần

Chạy task với các flag bổ sung:

```sh
python3 factory.py run \
  --repo /absolute/path/to/target-project \
  --task /absolute/path/to/task.json \
  --config factory.toml \
  --runs-dir /absolute/path/to/factory-runs \
  --provider codex \
  --publish \
  --github-repo OWNER/REPOSITORY \
  --base-branch main
```

Cần GitHub CLI `gh` đã xác thực và quyền push/tạo PR. Publisher kiểm tra repo
remote, chỉ publish sau review và verification, rồi tạo hoặc dùng lại draft
PR của nhánh factory. Người phụ trách review và quyết định merge riêng.

Issue template của project giúp thu thập yêu cầu. Nó không phải GitHub webhook;
việc mở issue hoặc gắn label không tự khởi chạy factory này.

## 7. Benchmark và cải tiến sau khi có run thật

```sh
python3 factory.py metrics --runs-dir /absolute/path/to/factory-runs

python3 factory.py benchmark \
  --repo /absolute/path/to/target-project \
  --task /absolute/path/to/task-one.json \
  --task /absolute/path/to/task-two.json \
  --providers codex claude \
  --config factory.toml \
  --runs-dir /absolute/path/to/factory-runs
```

Benchmark pin cùng một base SHA trước khi chạy các provider. Mỗi task/provider
có run riêng; benchmark không publish PR. Đây là lời gọi model thật, có thể
phát sinh usage qua tài khoản provider đang dùng.

Output cho biết vị trí report và file JSON theo provider. Dùng các file đó:

```sh
python3 factory.py compare /path/to/codex.json /path/to/claude.json
```

So sánh yêu cầu cùng task IDs, không trùng/thiếu task, cùng toàn bộ task contract
và cùng base SHA cho từng task. Không được giảm acceptance criteria hoặc đổi lệnh
test để làm candidate dễ pass hơn. Cấu hình provider/model có thể khác nhau. Nếu duration hoặc cost thiếu ở một bên, delta tương ứng là unknown.
Đọc pass/blocked/fail cùng chất lượng evidence trước khi xem tốc độ hay chi phí.

Vòng cải tiến hiện tại có người phụ trách: đọc failure, xác định một nguyên
nhân, sửa prompt/runtime qua PR rồi chạy lại cùng bộ task. Không có agent nền
tự thay đổi chính nó hoặc tự merge cải tiến.

## 8. Những gì đã được kiểm chứng trong repository

Automated tests kiểm tra runtime bằng injected agents có output xác định và
Git repository tạm thật. CI được cấu hình cho Python 3.11–3.13. Những test này
kiểm chứng điều phối, bằng chứng, giới hạn và xử lý lỗi; không phải benchmark
chất lượng của model thật.

Flag Codex đã được kiểm tra qua CLI help tại môi trường triển khai. Flag Claude
được đối chiếu với tài liệu headless chính thức. Chưa xác nhận một run end-to-end
bằng model đã đăng nhập trong quá trình tạo project này.

Git worktree cô lập thay đổi Git. Các giới hạn tool của provider và timeout
không tạo thành môi trường cách ly đầy đủ cho toàn bộ hệ điều hành/mạng. Chọn
môi trường chạy phù hợp với repo và các command kiểm thử của anh.
