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

Video mô tả hai vòng vận hành liên kết với nhau. Vòng thứ nhất nhận yêu cầu, điều phối agent, triển khai, review và tạo PR. Vòng thứ hai đo chi phí và chất lượng, tìm lỗi lặp lại rồi thay đổi cấu hình factory thông qua PR. Vì vậy một factory đầy đủ cần cả quy trình phát triển phần mềm lẫn cơ chế đánh giá và cải tiến.

Đối với một repository mới, nên bắt đầu bằng một phạm vi nhỏ với dữ liệu kiểm thử có thể tái tạo, sau đó sử dụng các run thật làm benchmark. Các lựa chọn giới hạn phạm vi, số lần sửa lại và cách duyệt thay đổi trong project này là quyết định triển khai; video không áp đặt các giá trị đó.

## Những gì video thực sự trình bày

| Mốc | Nội dung được nói trong video | Áp dụng cho Warp-Factories |
| --- | --- | --- |
| [00:55–01:42](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=55s) | Kết nối code host, chọn repository được phép truy cập, chuẩn bị cloud environment và toolchain. | Cấu hình source repo và compute; chỉ cấp quyền cho các repo thật sự cần thiết. |
| [01:48–02:16](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=108s) | Foreman là đầu mối giao tiếp. Nó giao việc nghiên cứu cho triage, triển khai cho coding agent, rồi chạy các vòng code review. | Tách trách nhiệm foreman, triage, spec, code và review; đưa kiểm thử vào điều kiện hoàn thành công việc. |
| [02:26–02:54](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=146s) | Mỗi vai trò có thể dùng model riêng; cân bằng chất lượng với hiệu quả và cập nhật lựa chọn bằng benchmark. | Dùng model hợp lệ theo cấu hình Warp hiện tại; không sao chép tên model bị lỗi trong transcript hay khẳng định model nào rẻ nhất khi chưa đo. |
| [03:22–04:39](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=202s) | Có thể tạo subagent chuyên biệt. Cấu hình agent và system prompt nằm trong Markdown, được quản lý bằng code và version control. | Lưu agent definitions trong repo; mỗi worker có đầu vào, đầu ra và trách nhiệm rõ ràng để dễ review thay đổi. |
| [04:42–06:17](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=282s) | Automation nối agent với Slack, lịch chạy hoặc GitHub. Ví dụ CI thất bại chỉ kích hoạt trên các PR phù hợp với bộ lọc của factory. | Tạo automation với event và filter theo đúng schema hiện hành; tránh tự xử lý mọi issue/PR trong repo chỉ vì có event. |
| [06:25–08:01](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=385s) | Integrations, MCP và secrets được xác thực/quản lý ở cấp team, sau đó gắn vào agent cần dùng. | Chỉ lưu tham chiếu cấu hình; bí mật và quyền kết nối được thiết lập trong Warp. Không đặt token vào Git. |
| [08:09–09:29](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=489s) | Người dùng có thể giao việc từ Slack; run có link theo dõi chi phí, session, timeline và tool calls. Chuỗi demo có research, implementation và review trước PR. | Chọn một entry point ban đầu, giữ evidence của từng run; không cần xây lại dashboard mà Warp đã cung cấp. |
| [09:38–10:39](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=578s) | Trang Runs liên kết nguồn kích hoạt, PR và artifacts. Computer use có thể tạo ảnh/video để người review kiểm chứng. Runner phụ thuộc nền tảng cần chạy. | Kết quả task phải có test evidence; task UI cần bằng chứng hình ảnh khi runner hỗ trợ. Chọn Linux cho pilot nếu không có nhu cầu native. |
| [10:48–12:05](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=648s) | Đo human interactions per PR, thời gian từ yêu cầu tới artifact/review/merge, số PR và số run theo agent. | Theo dõi cả mức độ cần can thiệp và thời gian chờ review; không chỉ đếm số task hoàn tất. |
| [12:09–13:13](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=729s) | Theo dõi cost per PR và phân rã chi phí theo nguồn, agent, model; dùng scoring/benchmark để cải thiện. | Đo chi phí trên kết quả review được; so sánh các thay đổi bằng cùng bộ task và ghi lại số lần phải sửa. |
| [13:18–15:17](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=798s) | Scoring agents đánh giá các cuộc hội thoại đã chạy. Ví dụ gồm task compliance, efficiency, code quality; mỗi scorer có rubric, judge model và sample rate. | Pilot cụ thể hóa thành bốn scorer: evidence quality, scope compliance, review quality và efficiency. Kiểm thử tự động là bằng chứng cho correctness; điểm LLM bổ sung góc nhìn về tuân thủ và chất lượng. |
| [15:26–16:51](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=926s) | Self-improvement chạy theo lịch, tìm failed scores và đề xuất sửa agent/skill bằng PR có dẫn chứng run trước đó. | Agent cải tiến cần viện dẫn failure và đề xuất thay đổi hẹp; không tự merge hay tự hạ chuẩn đánh giá để làm điểm đẹp hơn. |
| [16:57–18:30](https://www.youtube.com/watch?v=pkO1eHkr1v0&t=1017s) | Benchmark replay các cuộc hội thoại cũ trên nhiều model. Factory MCP giúp chọn task dễ/vừa/khó; suite và task definitions được commit vào repo. | Repo mới dùng task mẫu có acceptance criteria rõ ràng; sau khi có run thực tế, bổ sung benchmark từ lịch sử. Ghi rõ dữ liệu mẫu không phải bằng chứng hiệu quả thực tế. |

## Quy trình làm việc đề xuất

1. **Nhận và kiểm tra yêu cầu.** Foreman xác nhận repo, nguồn kích hoạt, mục tiêu, điều kiện hoàn thành và các quyền đã được cấp trong task.
2. **Triage và tìm hiểu code.** Đọc hướng dẫn của repo, xác định thành phần liên quan, tái hiện lỗi nếu có và nêu những thông tin thật sự còn thiếu.
3. **Spec ngắn khi cần.** Định nghĩa hành vi mong muốn và cách kiểm chứng. Task nhỏ đã rõ không cần biến thành một vòng hỏi đáp dài.
4. **Triển khai.** Code worker làm thay đổi có phạm vi rõ, giữ patch và các lệnh xác minh để người khác kiểm tra.
5. **Review và sửa.** Reviewer độc lập tìm lỗi logic, regression và rủi ro. Code worker sửa trong số vòng giới hạn; nếu còn blocker thì báo chính xác thay vì gắn trạng thái pass.
6. **PR và handoff.** PR giải thích vấn đề, thay đổi, test evidence và hạn chế còn lại; người phụ trách quyết định merge theo chính sách repo.
7. **Đánh giá sau run.** Scorers chấm kết quả theo rubric, phân biệt test thất bại, thiếu bằng chứng và chất lượng kém.
8. **Cải tiến bằng dữ liệu.** Self-improvement đề xuất thay đổi cấu hình/skill, benchmark so sánh trước và sau, rồi người phụ trách duyệt PR.

Chuỗi trên là cách chuyển các thành phần trong video thành một workflow cụ thể. Blueprint và cú pháp cấu hình cần tuân theo tài liệu Warp hiện hành; không suy ra tên field YAML từ lời nói trong video.

## Ba rubric nên giữ từ video

Ba nhóm dưới đây là ví dụ trong video. Cấu hình pilot tách thêm chất lượng bằng
chứng để phát hiện lời khẳng định chưa được kiểm chứng; vì vậy repo có bốn scorer
với tên và phạm vi cụ thể trong thư mục `scorers/`.

### Task compliance

Kiểm tra yêu cầu được đáp ứng tới đâu, có bỏ sót acceptance criteria hay không, có báo hoàn tất khi chưa có bằng chứng hay không. Một run kết thúc bằng câu trả lời nghe hợp lý nhưng không tạo ra thay đổi được yêu cầu không được coi là thành công.

### Efficiency

Đánh giá việc sử dụng tool và vòng lặp: đọc đúng phạm vi, tái sử dụng dữ liệu đã có, không chạy đi chạy lại cùng thao tác vô ích. Các bước kiểm chứng cần thiết không bị xem là lãng phí chỉ vì làm tăng số tool calls. Cần xem chi phí trong quan hệ với kết quả đạt được.

### Code quality

Đánh giá sự phù hợp với kiến trúc và hướng dẫn repo, khả năng bảo trì, tính đơn giản và bằng chứng chống regression. Scorer này không thay thế CI, review của con người hoặc các điều kiện kiểm tra có tính xác định.

## Những điểm cần tránh khi sao chép demo

- **Không cố định các tên model chỉ dựa trên transcript.** Nhận dạng lời nói có thể sai tên riêng và các gợi ý model thay đổi theo thời gian.
- **Không coi screenshot demo là API schema.** Dùng tài liệu và ví dụ chính thức để xác nhận các field trước khi import.
- **Không bật lịch chạy dày ngay từ đầu.** Demo nói về một factory nội bộ đã có nhiều dữ liệu; repo mới chưa có thất bại đủ đại diện để tối ưu.
- **Không xem giảm human interactions là bỏ kiểm soát.** Chỉ bỏ những lần hỏi lặp lại khi quyền và yêu cầu đã rõ; giữ việc duyệt ở những quyết định cần người phụ trách.
- **Không giả định mọi task cần human approval trước khi viết code.** Video trình bày điều phối và review; cách đặt gate là quyết định riêng của project và quyền người giao task.
- **Không gọi repository đã chứa cấu hình là factory đang chạy.** Sau khi commit, còn cần kết nối repo, chọn source revision/path, bind compute/integrations và chạy thử trong tài khoản Warp.

## Nguồn để kiểm tra cú pháp hiện hành

- [Warp Factories](https://www.warp.dev/factories)
- [Factory definition as code](https://docs.warp.dev/factories/factory-as-code)
- [Factory benchmarks](https://docs.warp.dev/factories/benchmarks)
- [Factory MCP](https://docs.warp.dev/factories/factory-mcp)

Các nguồn trên dùng để kiểm chứng cách triển khai hiện tại. Nội dung phân tích video phía trên dựa trên transcript gốc, không dựa trên bài tổng hợp của bên thứ ba.
