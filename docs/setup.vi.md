# Cài đặt và chạy thử Thai Software Factory

Tài liệu kiểm tra ngày **12/12/2026**. Repo này chứa cấu hình native của Warp;
Warp cung cấp môi trường thực thi, work items, run history, metrics và benchmark.

## 1. Kiểm tra cấu hình trước khi liên kết

Clone repository, checkout nhánh chứa bản triển khai nếu PR đầu tiên chưa merge,
rồi chạy từ thư mục gốc:

```sh
make check
make validate
```

`make check` kiểm tra tính toàn vẹn của công cụ đã vendor. `make validate` gửi
các file định nghĩa tới parser công khai của Warp. Cần Python 3.12+, Make và
kết nối HTTPS. Không cần token để gọi parser này. Nếu mạng hoặc dịch vụ lỗi,
kết quả là **chưa xác minh**, không phải pass. Chi tiết: [Validation](validation.md).

## 2. Liên kết trong Warp

Theo [tài liệu chính thức](https://docs.warp.dev/factories/link-existing-definition/),
việc dùng repo của mình làm nguồn cấu hình cần:

- Tài khoản Warp và thành viên trong một Warp team.
- Quyền team/workspace admin hoặc factory Editor.
- Gói Warp Factories **Scale hoặc Enterprise**. Gói Start dùng định nghĩa do
  Warp quản lý; việc có repo GitHub không tự cung cấp quyền liên kết này.
- GitHub connection được cấp quyền truy cập `ngoluuduythai/Warp-Factories`.
- Alias `thai-software` chưa được factory khác trong workspace sử dụng. Alias
  không thể đổi sau khi tạo; nếu bị trùng, sửa trước khi import và đồng bộ label
  trong `factory.yaml`, `automations/` và các hướng dẫn liên quan.

Trong [Warp Factories](https://platform.warp.dev):

1. Hoàn tất onboarding tài khoản nếu đây là lần dùng đầu tiên. Luồng liên kết
   định nghĩa có sẵn nằm ở sidebar, không nằm trong onboarding đầu tiên.
2. Chọn **Create factory → Link an existing factory definition → GitHub**.
3. Chọn owner `ngoluuduythai`, repository `Warp-Factories`.
4. Chọn nhánh chứa `factory.yaml`. Dùng `main` sau khi PR triển khai đã merge;
   có thể dùng nhánh triển khai cho pilot nếu muốn thử trước khi merge.
5. Để **Factory folder trống** vì `factory.yaml` nằm ở root.
6. Chọn **Link and create factory** và đợi thông báo sync thành công.

Sau này, thay đổi được merge vào nhánh đã liên kết sẽ cập nhật cấu hình factory.
Một repo có YAML hợp lệ vẫn chưa chứng minh worker chạy được; cần chạy thử.

## 3. Kiểm tra compute và quyền

Runner `linux-python` dùng `python:3.12-bookworm`, Linux x86_64, 2 vCPU và 4 GiB.
Không có environment ID giả trong cấu hình; Warp chuẩn bị repository theo cấu
hình execution của team. Kiểm tra runner có Git, Python, Make và truy cập HTTPS
tới GitHub cùng `app.warp.dev`.

Factory bật managed GitHub MCP và sử dụng `EXECUTOR`: quyền chạy phụ thuộc
tài khoản thực hiện. Bắt đầu với đúng một repo được khai báo. Nếu thiếu quyền
push hoặc tạo PR, worker phải báo blocked, không đề nghị đưa token vào issue.

Quy tắc không merge/deploy trong worker là hướng dẫn. Nếu cần cưỡng chế ở cấp
hệ thống, cấu hình quyền connection và branch protection tương ứng trong
GitHub/Warp. Repo này không tự bật hoặc thay đổi các thiết lập tài khoản đó.

## 4. Chạy một task chỉ đọc trước

Tạo một work item trực tiếp trong Warp với nội dung sau:

> Audit the factory definition in ngoluuduythai/Warp-Factories. List the six
> workers, the issue trigger, the repair limit, and the exact validation commands.
> Cite repository paths. Do not edit files, create a PR, or change remote state.

Kết quả mong đợi: foreman giao investigator đọc repo rồi trả báo cáo có evidence.
Không cần gate duyệt kế hoạch hoặc PR cho task chỉ đọc. Xác minh ở run history
rằng đã đọc đúng repo, đúng revision và không báo chạy lệnh khi chưa chạy.

## 5. Thử luồng issue → code → review → kiểm chứng → draft PR

Trong GitHub, dùng issue template **Factory task**. Ví dụ task nhỏ đầu tiên:

```text
Title: Add JSON output to the validator integrity checker

Goal:
Add optional --json output to scripts/check_vendor.py for automation consumers.

Acceptance criteria:
- Keep the current text output as the default and preserve exit codes 0/1.
- With --json, emit one JSON object with status, expected_sha256,
  actual_sha256, and error (null when absent).
- Use only Python's standard library; no network calls or writes.
- Add focused tests for matching, modified, and missing validator files
  using temporary fixtures. Do not modify the vendored validator or its pin.
- Document the JSON contract and run the tests plus make check / make validate.

Scope:
Only ngoluuduythai/Warp-Factories. Reuse one draft PR. No merge or deployment.
```

Sau khi tạo issue, maintainer gắn label **`factory:thai-software`** để giao việc.
Nếu label chưa có, tạo label trong GitHub hoặc hoàn tất GitHub integration của
Warp trước. Việc áp dụng label là thao tác giao task; không gắn vào mọi issue.

Kiểm tra kết quả thực tế:

- Chỉ có một work item và một draft PR cho issue, kể cả khi delivery lặp lại.
- Reviewer và verifier độc lập chỉ ra cùng SHA với head hiện tại của PR.
- Test có output/exit status; validation thiếu hoặc lỗi không bị ghi là pass.
- Tối đa hai vòng repair sau lần triển khai đầu. Hết budget mà còn lỗi thì
  bàn giao draft bị blocked; sau lỗi hạ tầng vẫn có thể kiểm chứng lại patch cũ.
- Factory bàn giao PR để người phụ trách review và quyết định merge.

Task ví dụ chưa được tạo hay chạy tự động chỉ vì có mặt trong tài liệu này.

## 6. Chạy benchmark

Mở **Benchmarks → Configuration audit pilot** trong Warp. Suite có bốn task
chỉ đọc và hai cấu hình: `Baseline auto`, `Candidate efficient` (`auto-efficient`).
Judge correctness dùng `auto`, tách khỏi model đang được so sánh.

Kiểm tra `startingRepoRefs` trong task trước khi chạy: mỗi task cần cùng commit
40 ký tự của bản scaffold làm baseline. Lưu run ID, factory revision, model
resolution thực tế, correctness, chi phí và thời gian của mỗi lần chạy. Routing
alias `auto` có thể thay đổi theo nền tảng; không coi alias là model bất biến.

Kết quả suite này đo khả năng audit cấu hình, không đại diện cho chất lượng viết
code trên Eyeview, EOSS hay dự án khác. Sau vài PR thật, thêm các task đã có
acceptance criteria và baseline rõ ràng để đo workflow coding.

## 7. Bật cải tiến sau khi có dữ liệu

Hiện các scorer đều có `selfImprovement: false`. Đây là cách opt out khỏi vòng
cải tiến tự động; `self-improvement/agent.md` chỉ chứa hướng dẫn. Root policy
chuẩn bị threshold 5 failed runs và reviewer là admins cho khi được bật sau này.

Sau khi có baseline và các lỗi lặp lại đáng tin cậy, có thể sửa một scorer để
tham gia self-improvement, review diff, validate rồi cập nhật nhánh liên kết.
Mọi đề xuất phải dẫn run/failure thật, giữ nguyên tiêu chuẩn đánh giá và so sánh
trước/sau bằng benchmark. Không tự động merge thay đổi để làm điểm cao hơn.

## 8. Mở rộng sang repository ứng dụng

Khi muốn factory làm việc ở repo khác, cần thêm repo đó vào `repositories`, cấp
quyền connection tương ứng, cập nhật bộ lọc automation, hướng dẫn worker và runner
phù hợp stack. Định nghĩa `test/build/lint` cụ thể cho repo mới và thử task nhỏ
trước. Chỉ thêm tên repo vào prompt không cấp quyền hoặc cập nhật cấu hình.

Không có repo ứng dụng nào của người dùng được thêm tự động trong bản đầu này.
