
# Giao hàng và báo giá — tài liệu demo

Các nội dung dưới đây là dữ liệu giả lập dùng học và đánh giá RAG.

## Thời gian giao hàng

Trong tình huống demo, thời gian giao hàng dự kiến là 2 đến 4 ngày làm việc sau khi đơn hàng được xác nhận.

Đây là thời gian dự kiến, cần nhân viên xác nhận lại khi có thông tin địa chỉ và tình trạng hàng thực tế.

## Phí vận chuyển

Phí vận chuyển được xác nhận riêng theo địa chỉ nhận hàng và phương thức giao hàng.

Tài liệu không quy định một mức phí cố định và không cam kết miễn phí cho mọi đơn hàng.

## Báo giá và phê duyệt

Báo giá là đề xuất giá, chưa phải đơn hàng được xác nhận giao.

Tổng tiền, chiết khấu và điều kiện phê duyệt phải được kiểm tra bởi API nghiệp vụ.

Nếu API trả pending_approval thì báo giá đã lưu và đang chờ quản lý duyệt.

Chatbot không tự phê duyệt hoặc thông báo đã giao hàng.
