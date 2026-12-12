# Phân tích video Warp Factories và áp dụng vào repository

## Nguồn và phạm vi kiểm chứng

- **Video gốc:** [Warp Factories - the complete guide](https://www.youtube.com/watch?v=pkO1eHkr1v0), kênh Warp.
- **Ngày đăng hiển thị trên YouTube:** 28/09/2026. **Thời lượng:** 18 phút 47 giây.
- **Ngày phân tích:** 12/12/2026.
- Đã đọc toàn bộ transcript tiếng Anh hiển thị trực tiếp trong mục **Show transcript** của YouTube (**148 đoạn hiển thị**) và tải track phụ đề tiếng Anh gốc bằng `yt-dlp` (**262 cue SRT**, 29.882 byte). Hai số khác nhau vì giao diện YouTube nhóm các cue ngắn thành đoạn dài hơn. Đoạn đầu bắt đầu ở **00:00**, đoạn cuối bắt đầu ở **18:43**. Các mốc bên dưới lấy từ phụ đề và danh sách chương của chính video.
- Cue cuối trong SRT nguồn có thời gian kết thúc **19:13**, vượt thời lượng player **18:47**. Giữ nguyên dữ liệu nguồn; phân tích dùng mốc bắt đầu và không coi phần vượt thời lượng là nội dung video bổ sung.
- Caption inventory của `yt-dlp` liệt kê **English (`en`)** trong nhóm **Available subtitles**, tách khỏi nhóm **Available automatic captions**. Đây là phân biệt loại track do YouTube cung cấp, không phải khẳng định người nào đã biên soạn phụ đề.
- Đây là phân tích transcript và metadata của video, không phải kết quả kiểm chứng từng hình ảnh hay từng thao tác trong bản ghi màn hình. Tên sản phẩm/model trong transcript đôi chỗ bị nhận sai; không dùng những tên đó để cố định cấu hình model.
- Không đưa toàn bộ transcript hay video của bên thứ ba vào repository. Bài này diễn giải nội dung và dẫn link tới thời điểm tương ứng.

## Kết luận thiết kế

**Phạm vi triển khai của project:** chỉ lấy ý tưởng quy trình từ video. Factory chạy bằng Python CLI độc lập, gọi provider qua adapter Codex/Claude CLI, cô lập thay đổi bằng Git worktree và lưu trạng thái mỗi run trên máy chạy. Project không yêu cầu tài khoản, schema, dashboard, MCP hay hạ tầng Warp.

Video mô tả hai vòng vận hành liên kết với nhau. Vòng thứ nhất nhận yêu cầu, điều phối agent, triển khai, review và tạo PR. Vòng thứ hai đo chi phí và chất lượng, tìm lỗi lặp lại rồi thay đổi cấu hình factory thông qua PR. Vì vậy một factory đầy đủ cần cả quy trình phát triển phần mềm lẫn cơ chế đánh giá và cải tiến.

Đối với một repository mới, nên bắt đầu bằng một phạm vi nhỏ với dữ liệu kiểm thử có thể tái tạo, sau đó sử dụng các run thật làm benchmark. Các lựa chọn giới hạn phạm vi, số lần sửa lại và cách duyệt thay đổi trong project này là quyết định triển khai; video không áp đặt các giá trị đó.

## Những gì video thực sự trình bày

| Mốc | Nội dung được nói trong video | Áp dụng cho Warp-Factories |
| --- | --- | --- |
| [00:55–01:42](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=55s) | Kết nối code host, chọn repository được phép truy cập, chuẩn bị cloud environment và toolchain. | Nhận target repo trong task; kiểm tra Git và provider CLI trên máy chạy, tạo worktree riêng cho từng run. |
| [01:48–02:16](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=108s) | Foreman là đầu mối giao tiếp. Nó giao việc nghiên cứu cho triage, triển khai cho coding agent, rồi chạy các vòng code review. | Python orchestrator điều phối các vai trò qua provider adapter; verifier chạy lệnh kiểm thử và reviewer phải đánh giá đúng commit hiện tại. |
| [02:26–02:54](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=146s) | Mỗi vai trò có thể dùng model riêng; cân bằng chất lượng với hiệu quả và cập nhật lựa chọn bằng benchmark. | Provider adapter gọi Codex/Claude CLI theo cấu hình của người dùng; không sao chép tên model nhận sai hay khẳng định provider nào rẻ nhất khi chưa đo. |
| [03:22–04:39](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=202s) | Có thể tạo subagent chuyên biệt. Cấu hình agent và system prompt nằm trong Markdown, được quản lý bằng code và version control. | Lưu prompts và runtime Python trong Git; vai trò có đầu vào/đầu ra rõ để kiểm tra và thay đổi có lịch sử. |
| [04:42–06:17](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=282s) | Automation nối agent với Slack, lịch chạy hoặc GitHub. Ví dụ CI thất bại chỉ kích hoạt trên các PR phù hợp với bộ lọc của factory. | Điểm vào ban đầu là task qua CLI; tích hợp event là lớp bổ sung nếu cần, không phải điều kiện để chạy factory. |
| [06:25–08:01](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=385s) | Integrations, MCP và secrets được xác thực/quản lý ở cấp team, sau đó gắn vào agent cần dùng. | Tái sử dụng cơ chế xác thực của provider CLI trên máy chạy; không đặt token vào Git hay sao chép mô hình secrets của Warp. |
| [08:09–09:29](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=489s) | Người dùng có thể giao việc từ Slack; run có link theo dõi chi phí, session, timeline và tool calls. Chuỗi demo có research, implementation và review trước PR. | CLI và persisted run state ghi trạng thái từng bước, output, lệnh kiểm thử, review và số lần sửa; đọc lại bằng report command. |
| [09:38–10:39](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=578s) | Trang Runs liên kết nguồn kích hoạt, PR và artifacts. Computer use có thể tạo ảnh/video để người review kiểm chứng. Runner phụ thuộc nền tảng cần chạy. | Kết quả task phải có check evidence gắn với commit SHA. Nếu task cần UI, bằng chứng hình ảnh là bổ sung khi môi trường/provider hỗ trợ. |
| [10:48–12:05](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=648s) | Đo human interactions per PR, thời gian từ yêu cầu tới artifact/review/merge, số PR và số run theo agent. | Run record ghi status, latency, repair count và provider calls; aggregate phân biệt pass, blocked và fail. |
| [12:09–13:13](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=729s) | Theo dõi cost per PR và phân rã chi phí theo nguồn, agent, model; dùng scoring/benchmark để cải thiện. | Chỉ tổng hợp chi phí khi có dữ liệu được ghi nhận. Ước tính do provider trả về được tách thành `reported_cost_usd`; thiếu dữ liệu thì cost là unknown, không quy đổi token bằng giá đoán. |
| [13:18–15:17](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=798s) | Scoring agents đánh giá các cuộc hội thoại đã chạy. Ví dụ gồm task compliance, efficiency, code quality; mỗi scorer có rubric, judge model và sample rate. | Bản độc lập dùng hàm Python đánh giá bốn nhóm: evidence, scope, review và efficiency. Reviewer dùng model; evaluation kiểm tra bằng chứng theo quy tắc xác định. Chưa có hệ thống LLM judge riêng hay điểm chất lượng code tự động. |
| [15:26–16:51](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=926s) | Self-improvement chạy theo lịch, tìm failed scores và đề xuất sửa agent/skill bằng PR có dẫn chứng run trước đó. | Dùng run records để xác định failure và đề xuất thay đổi hẹp. Đề xuất cải tiến phải qua review; không tự sửa rubric để làm điểm đẹp hơn. |
| [16:57–18:30](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=1017s) | Benchmark replay các cuộc hội thoại cũ trên nhiều model. Factory MCP giúp chọn task dễ/vừa/khó; suite và task definitions được commit vào repo. | So sánh baseline/candidate chỉ khi cùng task IDs và cùng base SHA cho mỗi task. Task thiếu, trùng hoặc khác base bị từ chối; không suy ra model thắng từ các bộ không tương đương. |

## Quy trình làm việc đề xuất

1. **Nhận và kiểm tra yêu cầu.** CLI đọc task, xác nhận target repo, mục tiêu, điều kiện hoàn thành và các quyền đã được cấp.
2. **Triage và tìm hiểu code.** Orchestrator gọi provider adapter với prompt phù hợp; agent đọc hướng dẫn repo, xác định thành phần liên quan và tái hiện lỗi nếu có.
3. **Spec ngắn khi cần.** Định nghĩa hành vi mong muốn và cách kiểm chứng. Task nhỏ đã rõ không cần biến thành một vòng hỏi đáp dài.
4. **Triển khai.** Provider làm việc trong Git worktree của run; runtime lưu trạng thái và giới hạn phạm vi thay đổi.
5. **Review, kiểm thử và sửa.** Reviewer và verifier phải ghi bằng chứng đúng commit hiện tại. Commit thay đổi làm bằng chứng cũ hết hiệu lực. Vòng sửa có giới hạn; còn blocker thì ghi blocked hoặc failed.
6. **Handoff.** Báo cáo nêu branch/commit, thay đổi, check evidence, review và hạn chế. Tạo PR là thao tác riêng khi được yêu cầu và có GitHub CLI/quyền thích hợp.
7. **Đánh giá sau run.** Hàm evaluation xác minh evidence, scope, review theo quy tắc xác định; phân biệt validation succeeded, failed và unavailable. Không biến thiếu bằng chứng thành pass.
8. **Cải tiến bằng dữ liệu.** Aggregate run history và so sánh benchmark tương đương trước/sau thay đổi. Con người quyết định cải tiến; dữ liệu mô phỏng trong test không được gọi là hiệu quả của model thật.

Chuỗi trên là cách chuyển ý tưởng trong video thành một runtime độc lập. Mọi trạng thái thực thi, giới hạn vòng sửa và điều kiện hoàn tất do mã Python quản lý; transcript không được dùng như một API specification.

## Ba góc đánh giá từ video và cách áp dụng

Ba nhóm dưới đây là ví dụ trong video. Bản độc lập tách thêm chất lượng bằng
chứng để phát hiện lời khẳng định chưa được kiểm chứng. Bốn nhóm đánh giá được
cài đặt trong `src/software_factory/evaluation.py`; đây là kiểm tra bằng Python,
không phải bốn agent chấm điểm. Efficiency chỉ có điểm khi tồn tại mục tiêu đo
lường cụ thể; mặc định báo các số liệu quan sát được.

### Task compliance

Kiểm tra yêu cầu được đáp ứng tới đâu, có bỏ sót acceptance criteria hay không, có báo hoàn tất khi chưa có bằng chứng hay không. Một run kết thúc bằng câu trả lời nghe hợp lý nhưng không tạo ra thay đổi được yêu cầu không được coi là thành công.

### Efficiency

Đánh giá việc sử dụng tool và vòng lặp: đọc đúng phạm vi, tái sử dụng dữ liệu đã có, không chạy đi chạy lại cùng thao tác vô ích. Các bước kiểm chứng cần thiết không bị xem là lãng phí chỉ vì làm tăng số tool calls. Cần xem chi phí trong quan hệ với kết quả đạt được.

### Code quality

Đánh giá sự phù hợp với kiến trúc và hướng dẫn repo, khả năng bảo trì, tính đơn giản và bằng chứng chống regression. Ở bản độc lập, code quality là nội dung reviewer phải giải thích bằng finding và evidence. Hàm evaluation chỉ xác minh sự hiện diện và tính hợp lệ của review theo commit, không tuyên bố tự chấm được chất lượng code. CI và con người vẫn có vai trò riêng.

## Những điểm cần tránh khi sao chép demo

- **Không cố định các tên model chỉ dựa trên transcript.** Nhận dạng lời nói có thể sai tên riêng và các gợi ý model thay đổi theo thời gian.
- **Không coi screenshot demo là API schema.** Repo này tự định nghĩa task/run record và provider adapter, không import cấu hình lên Warp.
- **Không bật lịch chạy dày ngay từ đầu.** Demo nói về một factory nội bộ đã có nhiều dữ liệu; repo mới chưa có thất bại đủ đại diện để tối ưu.
- **Không xem giảm human interactions là bỏ kiểm soát.** Chỉ bỏ những lần hỏi lặp lại khi quyền và yêu cầu đã rõ; giữ việc duyệt ở những quyết định cần người phụ trách.
- **Không giả định mọi task cần human approval trước khi viết code.** Video trình bày điều phối và review; cách đặt gate là quyết định riêng của project và quyền người giao task.
- **Không gọi integration test là live model run.** Tests dùng adapter có output xác định để kiểm tra runtime; một run thật cần provider CLI đã cài, được xác thực và sẵn sàng trên máy chạy.

## Nguồn tham chiếu ý tưởng

- [Warp Factories](https://www.warp.dev/factories)
- [Factory definition as code](https://docs.warp.dev/factories/factory-as-code)
- [Factory benchmarks](https://docs.warp.dev/factories/benchmarks)
- [Factory MCP](https://docs.warp.dev/factories/factory-mcp)

Các trang Warp chỉ là tham chiếu cho sản phẩm và bối cảnh của video, không phải dependency hay hướng dẫn cài đặt của project này. Nội dung phân tích video phía trên dựa trên transcript gốc, không dựa trên bài tổng hợp của bên thứ ba.
