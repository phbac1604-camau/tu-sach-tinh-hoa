#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Khởi tạo bộ dữ liệu mẫu chuẩn UTF-8 gồm 5 đầu sách kinh điển đại diện cho 5 nhóm chủ đề
trong thư mục "Sách quý PTBT_THAY TUAN TU TE TU TAM" kèm Thẻ tri thức 5 phút đầy đủ.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_JSON_PATH = DATA_DIR / "books_raw.json"
LIBRARY_JSON_PATH = DATA_DIR / "books_library.json"

FOLDER_NAME = "Sách quý PTBT_THAY TUAN TU TE TU TAM"


def drive_search_link(title: str) -> str:
    q = quote(f'"{title}" type:pdf')
    return f"https://drive.google.com/drive/search?q={q}"


SAMPLE_BOOKS = [
    {
        "order": 1,
        "book_id": "bk-tu-duy-nhanh-va-cham",
        "drive_id": "",
        "slug": "tu-duy-nhanh-va-cham",
        "title": "Tư duy nhanh và chậm",
        "author": "Daniel Kahneman",
        "file_name": "Tư duy nhanh và chậm - Daniel Kahneman.pdf",
        "size_bytes": 6815744,
        "size_mb": 6.5,
        "size_display": "6.50 MB",
        "updated_at": "2026-12-07T14:00:00Z",
        "drive_url": drive_search_link("Tư duy nhanh và chậm"),
        "folder_path": FOLDER_NAME,
        "category": "Tư duy & Tâm lý hành vi",
        "tags": ["Tâm lý học hành vi", "Ra quyết định", "Thiên kiến nhận thức", "Nobel Kinh tế"],
        "audio_file": "audio/tu-duy-nhanh-va-cham.mp3",
        "ai_generated": True,
        "knowledge_card": {
            "core_message": "Con người không lý trí như ta tưởng: làm chủ ranh giới giữa trực giác phản xạ (Hệ thống 1) và tư duy phân tích chậm rãi (Hệ thống 2) chính là chìa khóa để đưa ra những quyết định sáng suốt trong đời.",
            "three_line_summary": [
                "Tâm trí chúng ta vận hành qua hai cơ chế: Hệ thống 1 nhanh, tự động, cảm tính và Hệ thống 2 chậm, tốn năng lượng nhưng logic, chặt chẽ.",
                "Phần lớn sai lầm trong đầu tư, kinh doanh và đời sống xuất phát từ việc Hệ thống 2 lười biếng buông xuôi theo các ảo giác và thiên kiến của Hệ thống 1.",
                "Hiểu rõ các bẫy nhận thức như hiệu ứng mỏ neo, ác cảm mất mát và ngụy biện chi phí chìm giúp bạn thiết kế quy trình ra quyết định chuẩn xác hơn."
            ],
            "key_pillars": [
                "Hai hệ thống tư duy: Hệ thống 1 hoạt động tức thì bằng liên tưởng và trực giác; Hệ thống 2 đảm nhiệm tính toán, suy luận sâu và kiểm soát bản thân.",
                "Ảo tưởng 'Những gì bạn thấy là tất cả những gì tồn tại' (WYSIATI): Não bộ vội vàng kết luận dựa trên thông tin bề nổi sẵn có mà bỏ quên dữ kiện bị khuất lấp.",
                "Hiệu ứng Mỏ neo (Anchoring): Con số hoặc ấn tượng đầu tiên xuất hiện sẽ neo chặt phán đoán giá trị về sau, ngay cả khi con số đó hoàn toàn ngẫu nhiên.",
                "Ác cảm mất mát (Loss Aversion): Nỗi đau mất đi một trăm đồng mạnh gấp khoảng hai lần niềm vui nhận được một trăm đồng, khiến con người vừa sợ rủi ro đúng lúc vừa liều lĩnh sai chỗ.",
                "Ảo tưởng tự tin quá mức: Các chuyên gia thường đánh giá quá cao khả năng dự báo của mình trong môi trường biến động ngẫu nhiên so với các thuật toán đơn giản.",
                "Hai bản ngã Trải nghiệm và Ký ức: Chúng ta không ra quyết định dựa trên toàn bộ trải nghiệm thực tế, mà dựa trên câu chuyện đọng lại ở đỉnh điểm và khoảnh khắc kết thúc."
            ],
            "immediate_actions": [
                "Áp dụng quy tắc 'Tạm dừng 60 giây kích hoạt Hệ thống 2' trước mọi quyết định tài chính, ký kết hoặc phản hồi cảm xúc quan trọng.",
                "Thực hành phương pháp 'Khám nghiệm trước thất bại' (Pre-mortem): Giả định dự án đã thất bại sau 1 năm và liệt kê mọi nguyên nhân có thể xảy ra trước khi bắt đầu.",
                "Đánh giá quyết định quan trọng bằng bảng tiêu chí khách quan thay vì chỉ dựa vào cảm giác quen thuộc hay ấn tượng ban đầu."
            ],
            "audio_script": (
                "Chào mừng bạn đến với Tủ Sách Tinh Hoa Phạm Hoàng. Hôm nay, chúng ta cùng khám phá kiệt tác "
                "Tư duy nhanh và chậm của nhà tâm lý học đoạt giải Nobel Kinh tế Daniel Kahneman. "
                "Bạn đã bao giờ tự hỏi vì sao những người thông minh nhất vẫn mắc phải những sai lầm ngớ ngẩn trong đầu tư, "
                "mua sắm hay đánh giá con người hay chưa? Câu trả lời nằm ở cấu trúc kỳ diệu nhưng cũng đầy cạm bẫy của bộ não chúng ta. "
                "Daniel Kahneman chỉ ra rằng tâm trí con người được điều khiển bởi hai nhân vật. "
                "Nhân vật thứ nhất là Hệ thống một, tư duy nhanh. Nó hoạt động hoàn toàn tự động, không tốn sức lực, dựa trên bản năng, cảm xúc và kinh nghiệm quen thuộc. "
                "Nhờ Hệ thống một, bạn nhận ra ngay nét giận dữ trên gương mặt người đối diện hay phanh xe kịp thời khi có chướng ngại vật. "
                "Nhân vật thứ hai là Hệ thống hai, tư duy chậm. Đây là phần tâm trí có ý thức, chuyên phân tích logic, tính toán phức tạp và kiểm soát hành vi. "
                "Tuy nhiên, Hệ thống hai lại tiêu tốn rất nhiều năng lượng và vốn dĩ lười biếng. Trong phần lớn thời gian, Hệ thống hai chỉ đóng vai người gật đầu phê duyệt "
                "những phán đoán vội vã do Hệ thống một đệ trình. "
                "Chính sự lười biếng này mở đường cho hàng loạt thiên kiến nhận thức thao túng cuộc sống của chúng ta. "
                "Đầu tiên là hiệu ứng mỏ neo. Khi đàm phán giá cả, con số đầu tiên được đưa ra sẽ neo chặt tâm trí bạn, làm lệch mọi ước tính tiếp theo. "
                "Thứ hai là quy luật những gì bạn thấy là tất cả những gì tồn tại. Hệ thống một rất giỏi thêu dệt một câu chuyện hợp lý từ vài mảnh ghép ít ỏi, "
                "khiến ta vô cùng tự tin dù đang thiếu dữ kiện trầm trọng. "
                "Thứ ba là ác cảm mất mát. Nỗi đau bị mất một triệu đồng lớn gấp đôi niềm vui kiếm được một triệu đồng. "
                "Vì sợ mất mát, nhiều người ôm khư khư khoản đầu tư thua lỗ hoặc một dự án sai lầm chỉ vì tiếc công sức đã bỏ ra. "
                "Cuối cùng, Kahneman phân biệt giữa bản ngã trải nghiệm và bản ngã ký ức. Ký ức của chúng ta không đo đếm tổng thời gian hạnh phúc, "
                "mà chỉ chấm điểm dựa trên khoảnh khắc đỉnh cao và đoạn kết của trải nghiệm đó. "
                "Làm sao để ứng dụng cuốn sách này ngay hôm nay? Bạn không thể tắt bỏ Hệ thống một, nhưng bạn có thể nhận diện những khoảnh khắc nguy hiểm để đánh thức Hệ thống hai. "
                "Trước mỗi quyết định lớn, hãy chậm lại, viết các tiêu chí đánh giá ra giấy để thoát khỏi cảm tính. "
                "Hãy tập thói quen khám nghiệm trước thất bại bằng cách tự hỏi: nếu kế hoạch này đổ vỡ sau sáu tháng nữa, nguyên nhân thực sự sẽ là gì? "
                "Khi biết nghi ngờ trực giác đúng lúc và rèn luyện kỷ luật tư duy phản biện, bạn sẽ nắm lại quyền làm chủ vận mệnh trí tuệ của chính mình. "
                "Cảm ơn bạn đã lắng nghe tại Tủ Sách Tinh Hoa Phạm Hoàng."
            )
        }
    },
    {
        "order": 2,
        "book_id": "bk-danh-thuc-con-nguoi-phi-thuong-trong-ban",
        "drive_id": "",
        "slug": "danh-thuc-con-nguoi-phi-thuong-trong-ban",
        "title": "Đánh thức con người phi thường trong bạn",
        "author": "Tony Robbins",
        "file_name": "Đánh thức con người phi thường trong bạn - Tony Robbins.pdf",
        "size_bytes": 7549747,
        "size_mb": 7.2,
        "size_display": "7.20 MB",
        "updated_at": "2026-12-07T14:00:00Z",
        "drive_url": drive_search_link("Đánh thức con người phi thường trong bạn"),
        "folder_path": FOLDER_NAME,
        "category": "Phát triển bản thân & Năng suất",
        "tags": ["Làm chủ bản thân", "Năng lượng đỉnh cao", "Quyết định", "Thay đổi thói quen"],
        "audio_file": "audio/danh-thuc-con-nguoi-phi-thuong-trong-ban.mp3",
        "ai_generated": True,
        "knowledge_card": {
            "core_message": "Vận mệnh của bạn không được định đoạt bởi hoàn cảnh, mà được nhào nặn ngay trong khoảnh khắc bạn đưa ra quyết định thực sự, nâng cao tiêu chuẩn sống và làm chủ cảm xúc của chính mình.",
            "three_line_summary": [
                "Mọi bước ngoặt vĩ đại đều khởi nguồn từ việc nâng cao tiêu chuẩn cá nhân, thay đổi niềm tin giới hạn và áp dụng chiến lược hành động đúng đắn.",
                "Con người hành động dựa trên hai động lực sinh tồn là né tránh nỗi đau và tìm kiếm niềm vui; muốn đổi thói quen, hãy đổi cách gắn kết nỗi đau và niềm vui.",
                "Làm chủ trạng thái cơ thể, câu hỏi tự vấn mỗi ngày, hệ giá trị cốt lõi và từ vựng cảm xúc sẽ giúp bạn kiến tạo nguồn năng lượng đỉnh cao bền vững."
            ],
            "key_pillars": [
                "Ba bước thay đổi bền vững: Nâng tầm tiêu chuẩn đòi hỏi ở bản thân, phá bỏ các niềm tin giới hạn bên trong và sao chép chiến lược của những người xuất sắc nhất.",
                "Sức mạnh của Quyết định thực sự: Quyết định nghĩa là cắt đứt mọi đường lùi, kèm theo một hành động cụ thể ngay lập tức tại hiện trường.",
                "Đòn bẩy Nỗi đau và Niềm vui: Trì hoãn xảy ra khi ta gắn việc thay đổi với nỗi đau; đột phá xảy ra khi ta gắn sự trì trệ với nỗi đau tột cùng và hành động mới với niềm sướng vui.",
                "Chất lượng cuộc sống bằng chất lượng câu hỏi: Thay vì hỏi 'Sao mình xui xẻo thế?', hãy hỏi 'Bài học giá trị nào ở đây và mình có thể làm gì ngay lúc này để xoay chuyển tình thế?'.",
                "Từ vựng chuyển hóa cảm xúc: Ngôn từ bạn dùng tạo ra sinh hóa trong cơ thể; hạ cấp từ ngữ tiêu cực và nâng cấp từ ngữ tích cực sẽ lập tức đổi trạng thái tinh thần.",
                "Thiết kế la bàn Giá trị & Quy tắc sống: Sắp xếp lại thứ tự giá trị ưu tiên để bạn dễ dàng cảm thấy hạnh phúc nhưng vẫn giữ khát vọng vươn lên mỗi ngày."
            ],
            "immediate_actions": [
                "Viết ra 1 lĩnh vực bạn quyết tâm nâng tiêu chuẩn ngay hôm nay, cắt bỏ phương án thoái lui và thực hiện 1 hành động đầu tiên trong vòng 10 phút tới.",
                "Áp dụng đòn bẩy cảm xúc cho 1 thói quen xấu: viết rõ cái giá đắt phải trả sau 5 năm nếu không đổi và phần thưởng rực rỡ nếu thay đổi ngay hôm nay.",
                "Thực hành bộ 3 câu hỏi quyền năng mỗi sáng: Mình biết ơn điều gì nhất? Mình tự hào về điều gì? Hôm nay mình cam kết hoàn thành xuất sắc việc gì?"
            ],
            "audio_script": (
                "Chào mừng bạn đến với Tủ Sách Tinh Hoa Phạm Hoàng. Trong bản tóm tắt hôm nay, chúng ta cùng thắp lên nguồn năng lượng mạnh mẽ "
                "từ cuốn sách kinh điển Đánh thức con người phi thường trong bạn của bậc thầy huấn luyện tiềm năng con người Tony Robbins. "
                "Thông điệp xuyên suốt cuốn sách vô cùng rõ ràng: không phải hoàn cảnh, mà chính những quyết định của bạn mới là thứ định hình nên số phận của bạn. "
                "Tony Robbins mở đầu bằng câu hỏi: điều gì tạo nên sự khác biệt lâu dài giữa người thành tựu phi thường và người sống dưới mức tiềm năng? "
                "Đó không phải là may mắn, mà là ba bước chuyển hóa cốt lõi. "
                "Bước một, nâng cao tiêu chuẩn của chính bạn. Con người hiếm khi đạt được những gì họ chỉ mong ước, nhưng họ luôn đạt được những gì họ xem là điều bắt buộc phải có. "
                "Bước hai, thay đổi hệ thống niềm tin giới hạn. Niềm tin giống như chiếc bàn có bốn chân được củng cố bởi các trải nghiệm tham chiếu; "
                "khi bạn chủ động nạp vào những trải nghiệm mới và niềm tin kiến tạo, bạn mở khóa toàn bộ nguồn lực ngủ quên. "
                "Bước ba, áp dụng chiến lược tối ưu bằng cách học hỏi quy trình của những người đã thành công thực tế. "
                "Trọng tâm thứ hai của cuốn sách là nghệ thuật sử dụng đòn bẩy nỗi đau và niềm vui. "
                "Mọi hành vi của con người đều nhằm thoát khỏi nỗi đau hoặc hướng tới sự sung sướng. "
                "Nếu bạn biết tập thể dục là tốt mà vẫn không làm, đó là vì sâu trong tiềm thức bạn đang gắn việc dậy sớm với nỗi đau mệt mỏi nhiều hơn là nỗi đau bệnh tật trong tương lai. "
                "Bí quyết của Tony Robbins là đảo chiều đòn bẩy: hãy hình dung thật sống động cái giá đắt đỏ về sức khỏe, tài chính và lòng tự trọng nếu bạn tiếp tục trì hoãn, "
                "đồng thời gắn kết cảm giác tự hào, hứng khởi ngay trong từng bước hành động mới. "
                "Trọng tâm thứ ba là làm chủ trạng thái tâm trí thông qua cơ thể, câu hỏi và ngôn từ. "
                "Bộ não luôn trả lời đúng câu hỏi bạn đặt ra. Nếu bạn hỏi tại sao mình luôn thất bại, não sẽ tìm ra hàng chục lý do chứng minh bạn kém cỏi. "
                "Ngược lại, khi bạn hỏi làm thế nào để mình biến thử thách này thành bàn đạp lớn nhất cuộc đời, trí tuệ sáng tạo lập tức khai mở. "
                "Kết hợp với tư thế cơ thể hiên ngang, hơi thở sâu và vốn từ vựng giàu sinh lực, bạn có thể chuyển hóa cảm xúc chỉ trong vài chục giây. "
                "Ngay sau khi nghe xong bản tóm tắt này, Tony Robbins khuyên bạn đừng bao giờ rời khỏi khoảnh khắc ra quyết định mà không thực hiện ngay một hành động cụ thể. "
                "Hãy chọn một mục tiêu quan trọng nhất của bạn trong năm nay, gọi một cuộc điện thoại, viết trang kế hoạch đầu tiên hoặc xóa bỏ ngay một thói quen gây xao nhãng. "
                "Con người phi thường vốn đã ở sẵn bên trong bạn, chỉ chờ một quyết định dứt khoát để bừng tỉnh. "
                "Cảm ơn bạn đã đồng hành cùng Tủ Sách Tinh Hoa Phạm Hoàng."
            )
        }
    },
    {
        "order": 3,
        "book_id": "bk-ke-hoach-bi-ngo",
        "drive_id": "",
        "slug": "ke-hoach-bi-ngo",
        "title": "Kế hoạch Bí ngô",
        "author": "Mike Michalowicz",
        "file_name": "Kế hoạch Bí ngô - Mike Michalowicz.pdf",
        "size_bytes": 5452595,
        "size_mb": 5.2,
        "size_display": "5.20 MB",
        "updated_at": "2026-12-07T14:00:00Z",
        "drive_url": drive_search_link("Kế hoạch Bí ngô"),
        "folder_path": FOLDER_NAME,
        "category": "Kinh doanh & Chiến lược",
        "tags": ["Chiến lược tăng trưởng", "Khách hàng VIP", "Khác biệt hóa", "Tối ưu doanh nghiệp"],
        "audio_file": "audio/ke-hoach-bi-ngo.mp3",
        "ai_generated": True,
        "knowledge_card": {
            "core_message": "Muốn nuôi dưỡng một doanh nghiệp khổng lồ và tự vận hành bền vững, hãy dũng cảm cắt bỏ những khách hàng độc hại, ngừng ôm đồm đại trà để dồn toàn bộ dinh dưỡng phục vụ nhóm khách hàng tinh hoa tại giao điểm thế mạnh độc nhất của bạn.",
            "three_line_summary": [
                "Người nông dân trồng bí ngô khổng lồ đoạt giải không dàn trải chăm cả vườn bí còi cọc, mà chọn hạt giống đột biến, nhổ sạch cỏ dại và cắt bỏ những quả phụ để dồn toàn lực cho quả lớn nhất.",
                "Phần lớn chủ doanh nghiệp kiệt sức vì cố chiều lòng mọi khách hàng, đặc biệt là nhóm khách hàng đòi hỏi nhiều nhất nhưng mang lại lợi nhuận thấp nhất.",
                "Tập trung vào Điểm Ngọt chiến lược — giao điểm giữa Khách hàng hạng A, Năng lực độc nhất và Hệ thống quy trình chuẩn hóa — sẽ giúp doanh nghiệp bứt phá lợi nhuận."
            ],
            "key_pillars": [
                "Gieo hạt giống đột biến (Điểm Ngọt Chiến Lược): Kết hợp 3 vòng tròn gồm Nhóm khách hàng tuyệt vời nhất, Lợi thế độc nhất không ai sao chép được và Hệ thống hóa quy trình.",
                "Bảng chấm điểm phân loại khách hàng: Xếp hạng khách hàng từ A đến F dựa trên lợi nhuận đóng góp, tốc độ thanh toán, sự tôn trọng và khả năng lặp lại.",
                "Cắt tỉa cành phụ không thương tiếc: Lịch sự từ chối hoặc ngừng phục vụ nhóm khách hàng độc hại đang hút cạn 80% thời gian và năng lượng của đội ngũ.",
                "Phỏng vấn & Thấu hiểu danh sách mong ước (Wish List): Trò chuyện sâu với nhóm khách hàng hạng A để khám phá những nỗi đau ngầm họ khao khát được giải quyết.",
                "Quy tắc nhân bản khách hàng lý tưởng: Khách hàng tuyệt vời luôn chơi cùng những người giống họ; thiết kế trải nghiệm vượt kỳ vọng sẽ biến họ thành đại sứ mang về thêm nhiều khách hạng A.",
                "Xây dựng quy trình không phụ thuộc cá nhân chủ doanh nghiệp: Chuẩn hóa dịch vụ thành cẩm nang vận hành để chủ doanh nghiệp thoát khỏi bẫy làm thuê cho chính mình."
            ],
            "immediate_actions": [
                "Lập danh sách 10 khách hàng (hoặc đối tác/dự án) hiện tại, chấm điểm theo lợi nhuận và mức độ hợp tác để xác định 20% nhóm Hạng A cốt lõi.",
                "Chọn 1 khách hàng hoặc đầu việc gây hao tổn năng lượng nhưng không sinh lời để cắt giảm, chuyển giao hoặc điều chỉnh điều khoản trong tuần này.",
                "Đặt lịch trò chuyện 15 phút với 2 khách hàng tốt nhất để hỏi: 'Thử thách lớn nhất sắp tới của anh/chị là gì và chúng tôi có thể hỗ trợ sâu hơn ở điểm nào?'."
            ],
            "audio_script": (
                "Chào mừng bạn đến với Tủ Sách Tinh Hoa Phạm Hoàng. Hôm nay chúng ta cùng nghiên cứu một cuốn sách kinh doanh cực kỳ thực chiến, "
                "hài hước và sắc bén mang tên Kế hoạch Bí ngô của tác giả Mike Michalowicz. "
                "Nếu bạn đang điều hành một doanh nghiệp, một đội nhóm hay phát triển sự nghiệp tự do mà luôn cảm thấy làm việc quần quật từ sáng đến khuya "
                "nhưng lợi nhuận vẫn giậm chân tại chỗ, thì cuốn sách này chính là liều thuốc giải cứu dành cho bạn. "
                "Mike Michalowicz lấy cảm hứng từ những người nông dân trồng được những quả bí ngô khổng lồ nặng hàng trăm ký lô gam. "
                "Họ không chăm sóc giống như cách trồng bí thông thường. Quy trình của họ gồm năm bước sống còn. "
                "Một là chọn đúng hạt giống đột biến có tiềm năng phát triển vượt trội chứ không gieo hạt đại trà. "
                "Hai là tưới nước chăm bẵm định kỳ. Ba là nhổ sạch mọi cọng cỏ dại ăn bám quanh gốc. "
                "Bốn là khi dây bí ra quả, họ giữ lại quả khỏe mạnh nhất và thẳng tay cắt bỏ toàn bộ những quả bí nhỏ khác trên cùng một thân dây. "
                "Và năm là dồn toàn bộ dinh dưỡng của cả khu vườn nuôi lớn duy nhất quả bí ngô vô địch đó. "
                "Đưa nguyên lý này vào kinh doanh, tác giả chỉ ra sai lầm chết người của hầu hết doanh nhân là hội chứng nói có với tất cả mọi người. "
                "Vì sợ mất doanh thu ngắn hạn, chúng ta nhận cả những khách hàng cò kè từng đồng, thanh toán chậm trễ, đòi hỏi vô lý và rút cạn tinh thần nhân sự. "
                "Khi bạn bận rộn chữa cháy cho những khách hàng tồi, bạn không còn thời gian và sự sáng tạo để chăm sóc những khách hàng tuyệt vời nhất, "
                "khiến những khách hàng hạng A lặng lẽ rời bỏ bạn. "
                "Để áp dụng Kế hoạch Bí ngô, trước hết bạn cần lập bảng đánh giá bất biến nhằm xếp hạng toàn bộ tệp khách hàng. "
                "Hãy dũng cảm cắt bỏ những cỏ dại độc hại để giải phóng nguồn lực. "
                "Tiếp theo, hãy định vị Điểm Ngọt của doanh nghiệp nằm tại giao điểm của ba yếu tố: "
                "nhóm khách hàng hạng A yêu thích bạn và sẵn sàng chi trả xứng đáng, lợi thế độc đáo mà chỉ bạn mới làm tốt nhất thị trường, "
                "và khả năng chuẩn hóa thành hệ thống vận hành trơn tru không phụ thuộc vào việc bạn phải trực tiếp làm mọi khâu. "
                "Sau đó, hãy lắng nghe sâu sắc danh sách mong ước của nhóm khách hàng hạng A, thiết kế sản phẩm giải quyết trọn vẹn nỗi đau của họ "
                "với chất lượng vượt xa mong đợi. Bởi vì những khách hàng tinh hoa luôn có mạng lưới quan hệ cùng đẳng cấp, "
                "chính họ sẽ thu hút thêm hàng loạt khách hàng hạng A mới tìm đến với bạn. "
                "Hành động ngay hôm nay: hãy mở danh sách khách hàng hoặc các dự án bạn đang gánh vác, khoanh tròn hai mươi phần trăm tinh hoa nhất để chăm sóc gấp đôi, "
                "và mạnh dạn cắt tỉa một nhánh công việc đang làm bạn kiệt sức mà không tạo ra giá trị. "
                "Cảm ơn bạn đã lắng nghe tại Tủ Sách Tinh Hoa Phạm Hoàng."
            )
        }
    },
    {
        "order": 4,
        "book_id": "bk-thoi-mien-bang-ngon-tu",
        "drive_id": "",
        "slug": "thoi-mien-bang-ngon-tu",
        "title": "Thôi miên bằng ngôn từ",
        "author": "Joe Vitale",
        "file_name": "Thôi miên bằng ngôn từ - Joe Vitale.pdf",
        "size_bytes": 4928307,
        "size_mb": 4.7,
        "size_display": "4.70 MB",
        "updated_at": "2026-12-07T14:00:00Z",
        "drive_url": drive_search_link("Thôi miên bằng ngôn từ"),
        "folder_path": FOLDER_NAME,
        "category": "Bán hàng & Nghệ thuật thuyết phục",
        "tags": ["Copywriting", "Nghệ thuật thuyết phục", "Tâm lý khách hàng", "Ngôn từ bán hàng"],
        "audio_file": "audio/thoi-mien-bang-ngon-tu.mp3",
        "ai_generated": True,
        "knowledge_card": {
            "core_message": "Thôi miên bằng ngôn từ không phải là thao túng người khác, mà là nghệ thuật đánh thức sự tập trung cao độ thông qua sự đồng cảm chân thành, hình ảnh sống động và lợi ích chạm đúng khát khao sâu thẳm của người đọc.",
            "three_line_summary": [
                "Mọi người đều đang sống trong trạng thái mơ màng bận rộn; bài viết hay lời chào hàng xuất sắc phải dẫn dắt họ từ mối bận tâm hiện tại sang bức tranh giải pháp đầy cuốn hút.",
                "Khách hàng không mua tính năng kỹ thuật khô khan, họ mua kết quả chuyển hóa cảm xúc và câu trả lời cho câu hỏi 'Điều này mang lại lợi ích gì cho tôi?'.",
                "Kết hợp tiêu đề khơi gợi tò mò, câu chuyện giàu giác quan, bằng chứng xác thực và lời kêu gọi hành động rõ ràng sẽ nhân bội tỷ lệ thuyết phục."
            ],
            "key_pillars": [
                "Bắt nhịp và Dẫn dắt (Pacing & Leading): Mở đầu bằng những sự thật mà người đọc gật đầu đồng tình ngay lập tức, sau đó mới dẫn họ sang góc nhìn và đề xuất của bạn.",
                "Đài phát thanh WIIFM (Trong đó có lợi gì cho tôi?): Chuyển toàn bộ đại từ từ 'Chúng tôi tự hào...' sang 'Bạn sẽ nhận được...' và dịch mọi tính năng thành lợi ích thiết thực.",
                "Sức mạnh của Tiêu đề quyết định 80% thành bại: Tiêu đề phải hứa hẹn một lợi ích cụ thể, đánh trúng nỗi trăn trở hoặc khơi dậy sự tò mò không thể bỏ qua.",
                "Ngôn từ giàu hình ảnh và đa giác quan: Sử dụng những động từ mạnh, câu chuyện cụ thể và từ ngữ gợi mở thị giác, thính giác, cảm xúc như 'Hãy tưởng tượng...', 'Hãy hình dung khi...'.",
                "Xóa bỏ rào cản nghi ngờ bằng bằng chứng và cam kết: Đưa số liệu thật, câu chuyện khách hàng thực tế và chính sách bảo đảm rủi ro để tâm trí logic của người mua hoàn toàn yên tâm.",
                "Viết nháp bằng trái tim, biên tập bằng khối óc: Cắt bỏ từ ngữ sáo rỗng, chia đoạn ngắn thoáng mắt, giữ nhịp câu ngắn gọn giàu nhạc tính và chốt bằng một lời kêu gọi hành động dứt khoát."
            ],
            "immediate_actions": [
                "Lấy 1 email, bài đăng hoặc lời giới thiệu sản phẩm gần nhất của bạn ra kiểm tra: thay thế tối thiểu 5 chỗ nói về 'tôi/chúng tôi' thành lợi ích trực tiếp cho 'bạn/anh chị'.",
                "Viết 5 phương án tiêu đề khác nhau cho cùng một nội dung (dạng câu hỏi, dạng con số cụ thể, dạng bí quyết) trước khi chọn tiêu đề tốt nhất.",
                "Bổ sung 1 đoạn mở đầu 'Bắt nhịp đồng cảm' mô tả chính xác vấn đề khách hàng đang trăn trở kèm 1 lời kêu gọi hành động (CTA) thật rõ ràng ở cuối bài."
            ],
            "audio_script": (
                "Chào mừng bạn đến với Tủ Sách Tinh Hoa Phạm Hoàng. Hôm nay chúng ta cùng khám phá bí mật của những bậc thầy thuyết phục "
                "qua cuốn sách nổi tiếng Thôi miên bằng ngôn từ của tác giả Joe Vitale. "
                "Nghe đến hai chữ thôi miên, nhiều người lầm tưởng đây là thủ thuật ép buộc ai đó làm điều họ không muốn. "
                "Joe Vitale khẳng định điều ngược lại: thôi miên bằng ngôn từ thực chất là trạng thái tập trung sự chú ý có chủ đích. "
                "Giữa thế giới ngập tràn thông tin, khách hàng và độc giả luôn lướt qua mọi thứ trong trạng thái phân tâm. "
                "Nhiệm vụ của người viết, người bán hàng hay nhà lãnh đạo là dùng ngôn từ trong sáng, chân thành và cuốn hút "
                "để giữ chân người đọc từ dòng đầu tiên cho tới tận dòng cuối cùng. "
                "Nguyên lý cốt lõi đầu tiên là đài phát thanh mang tên điều này có lợi ích gì cho tôi. "
                "Sai lầm phổ biến nhất trong giao tiếp kinh doanh là nói quá nhiều về bản thân doanh nghiệp, về lịch sử công ty hay thông số kỹ thuật khô cứng. "
                "Khách hàng không mua chiếc mũi khoan sáu mi li mét, họ mua cái lỗ gọn đẹp trên tường để treo bức ảnh gia đình ấm áp. "
                "Vì vậy, mỗi câu chữ bạn viết ra phải xoay quanh thế giới của người đọc, chạm vào nỗi đau họ muốn thoát khỏi và ước mơ họ khao khát chạm tới. "
                "Nguyên lý thứ hai là kỹ thuật bắt nhịp rồi mới dẫn dắt. "
                "Nếu bạn vừa gặp khách hàng đã vội vàng quảng cáo sản phẩm tuyệt vời ra sao, rào cản phòng vệ của họ sẽ bật lên ngay lập tức. "
                "Thay vào đó, hãy bắt đầu bằng hai hoặc ba câu mô tả đúng thực tế và cảm xúc mà họ đang trải qua để tâm trí họ thầm gật đầu đồng ý. "
                "Khi nhịp cầu đồng cảm đã hình thành, lời đề xuất giải pháp của bạn sẽ được đón nhận một cách tự nhiên nhất. "
                "Nguyên lý thứ ba là sức mạnh của tiêu đề và ngôn từ khơi gợi trí tưởng tượng. "
                "Tiêu đề gánh vác tám mươi phần trăm sự thành công của một bức thư bán hàng. Một tiêu đề sắc bén cần đánh thức sự tò mò hoặc nêu bật một lợi ích cụ thể, đo đếm được. "
                "Bên trong nội dung, hãy dùng những cụm từ đánh thức giác quan như hãy thử hình dung, hãy cảm nhận khoảnh khắc, "
                "kết hợp với những câu chuyện người thật việc thật và số liệu chứng minh cụ thể để hóa giải mọi hoài nghi. "
                "Cuối cùng, Joe Vitale nhắc nhở rằng sự rõ ràng luôn chiến thắng sự hoa mỹ. Hãy viết như đang trò chuyện tâm tình với một người bạn thân, "
                "dùng câu văn ngắn gọn, đoạn văn thoáng đãng, và luôn kết thúc bằng một lời kêu gọi hành động rõ ràng kèm lý do vì sao họ nên bắt đầu ngay hôm nay. "
                "Ngay bây giờ, bạn hãy mở lại bài giới thiệu sản phẩm hoặc bức thư công việc quan trọng nhất của mình, "
                "đổi góc nhìn từ chúng tôi sang bạn, gọt bỏ những từ ngữ sáo rỗng và thổi vào đó một bức tranh lợi ích sống động. "
                "Cảm ơn bạn đã lắng nghe tại Tủ Sách Tinh Hoa Phạm Hoàng."
            )
        }
    },
    {
        "order": 5,
        "book_id": "bk-di-tim-le-song",
        "drive_id": "",
        "slug": "di-tim-le-song",
        "title": "Đi tìm lẽ sống",
        "author": "Viktor E. Frankl",
        "file_name": "Đi tìm lẽ sống - Viktor E. Frankl.pdf",
        "size_bytes": 4404019,
        "size_mb": 4.2,
        "size_display": "4.20 MB",
        "updated_at": "2026-12-07T14:00:00Z",
        "drive_url": drive_search_link("Đi tìm lẽ sống"),
        "folder_path": FOLDER_NAME,
        "category": "Tâm hồn & Lẽ sống",
        "tags": ["Ý nghĩa cuộc đời", "Nghị lực sống", "Liệu pháp ý nghĩa", "Tự do nội tâm"],
        "audio_file": "audio/di-tim-le-song.mp3",
        "ai_generated": True,
        "knowledge_card": {
            "core_message": "Con người có thể bị tước đoạt mọi thứ trên đời, trừ một quyền tự do tối thượng cuối cùng: quyền lựa chọn thái độ và tìm thấy ý nghĩa sống của chính mình trước bất kỳ nghịch cảnh nào.",
            "three_line_summary": [
                "Từ trải nghiệm sinh tồn khốc liệt trong trại tập trung Auschwitz, bác sĩ tâm thần học Viktor Frankl nhận ra những người vượt qua được tận cùng khổ đau là những người có một lý do sống lớn lao ở phía trước.",
                "Động lực sâu thẳm nhất của con người không chỉ là khoái lạc hay quyền lực, mà là 'Ý chí hướng tới ý nghĩa' (Logotherapy — Liệu pháp Ý nghĩa).",
                "Hạnh phúc và thành công không thể săn đuổi trực tiếp; chúng tự khắc nảy nở như hệ quả tất yếu khi ta dấn thân phụng sự một công việc ý nghĩa hoặc yêu thương trọn vẹn một con người."
            ],
            "key_pillars": [
                "Quyền tự do cuối cùng của con người: Giữa kích thích từ hoàn cảnh bên ngoài và phản ứng của ta luôn có một khoảng trống; trong khoảng trống đó nằm trọn quyền tự do lựa chọn thái độ sống.",
                "Câu nói bất hủ của Nietzsche được chứng nghiệm: 'Người nào có một lý do đủ lớn để sống thì có thể chịu đựng được hầu hết mọi hoàn cảnh khắc nghiệt như thế nào'.",
                "Ba con đường tìm thấy lẽ sống: Sáng tạo và cống hiến qua công việc; Trải nghiệm tình yêu thương sâu sắc và vẻ đẹp cuộc sống; Và giữ phẩm giá kiên cường trước nghịch cảnh không thể tránh khỏi.",
                "Đảo chiều câu hỏi cuộc đời: Đừng chỉ đòi hỏi cuộc đời phải ban tặng gì cho mình, hãy lắng nghe xem cuộc đời đang đặt ra câu hỏi và trách nhiệm nào chờ chính mình hồi đáp.",
                "Nghịch lý của Hạnh phúc: Càng ám ảnh theo đuổi sự sướng vui cho riêng mình, hạnh phúc càng lẩn tránh; hạnh phúc chỉ đến như món quà phụ khi bạn hiến dâng tâm sức cho điều lớn hơn bản thân.",
                "Khoảng trống hiện sinh thời hiện đại: Khi đủ đầy vật chất nhưng thiếu mục đích sống, con người dễ rơi vào trống rỗng; trách nhiệm và tình thương chính là ngọn hải đăng lấp đầy khoảng trống ấy."
            ],
            "immediate_actions": [
                "Viết ra giấy câu trả lời cho câu hỏi: 'Ai đang cần mình nhất, và công việc ý nghĩa nào đang chờ bàn tay mình hoàn thành trong giai đoạn này của cuộc đời?'.",
                "Trước một khó khăn hoặc bực dọc xảy ra hôm nay, thực hành dừng lại 5 giây để chọn thái độ điềm tĩnh và tự hỏi: 'Nghịch cảnh này đang rèn luyện phẩm chất quý giá nào cho mình?'.",
                "Thực hiện một hành động tử tế hoặc phụng sự trọn tâm cho người thân, đồng nghiệp hay cộng đồng hôm nay mà không toan tính nhận lại."
            ],
            "audio_script": (
                "Chào mừng bạn đến với Tủ Sách Tinh Hoa Phạm Hoàng. Khép lại chuỗi năm tác phẩm nền tảng hôm nay là một cuốn sách nhỏ bé về số trang "
                "nhưng vĩ đại bậc nhất trong lịch sử nhân loại, cuốn Đi tìm lẽ sống của bác sĩ tâm thần học người Áo Viktor Frankl. "
                "Cuốn sách không được viết trong phòng nghiên cứu êm ấm, mà được chưng cất bằng máu, nước mắt và nghị lực phi thường "
                "trong những năm tháng tác giả bị giam cầm tại các trại tập trung phát xít khắc nghiệt nhất Thế chiến thứ hai. "
                "Giữa nơi cái chết rình rập từng giờ, gia đình ly tán, đói rét và sự sỉ nhục tước đi mọi tài sản, tên tuổi lẫn hy vọng thông thường, "
                "Viktor Frankl vừa là một tù nhân mang mã số, vừa quan sát tâm lý con người bằng đôi mắt của một thầy thuốc nhân từ. "
                "Ông đặt ra câu hỏi: tại sao cùng chịu đựng một hoàn cảnh tàn khốc như nhau, có những người gục ngã rất nhanh dù thể chất khỏe mạnh, "
                "trong khi những người mảnh khảnh hơn lại giữ được ánh sáng nhân phẩm và sống sót đến ngày tự do? "
                "Câu trả lời nằm ở lẽ sống. Frankl trích dẫn tư tưởng sâu sắc rằng người nào có một lý do để sống thì có thể vượt qua hầu như mọi nghịch cảnh. "
                "Một người còn sống vì đứa con thơ đang chờ đợi ở phương xa, một người khác gắng gượng sống để hoàn thành bộ bản thảo khoa học dở dang cho nhân loại. "
                "Khi tâm trí hướng về một sứ mệnh có ý nghĩa trong tương lai, con người có được sức mạnh nội tâm kỳ diệu vượt lên trên giới hạn sinh học. "
                "Từ trải nghiệm đó, Viktor Frankl sáng lập ra Liệu pháp Ý nghĩa. Ông khẳng định mọi thứ đều có thể bị cướp khỏi tay một con người, "
                "duy chỉ có một điều không thế lực nào tước đoạt được, đó là quyền tự do lựa chọn thái độ của mình trước bất kỳ hoàn cảnh nào. "
                "Theo ông, chúng ta khám phá ra ý nghĩa cuộc đời qua ba con đường. "
                "Thứ nhất là qua lao động sáng tạo, khi ta tận tâm tạo ra một tác phẩm hay hoàn thành xuất sắc một công việc phụng sự xã hội. "
                "Thứ hai là qua sự đón nhận vẻ đẹp của thiên nhiên, nghệ thuật và đặc biệt là tình yêu thương chân thành dành cho một con người khác. "
                "Và thứ ba, ngay cả khi đối diện với khổ đau không thể thay đổi, ta vẫn tìm thấy ý nghĩa cao quý thông qua thái độ can đảm, bao dung và giữ trọn phẩm giá. "
                "Frankl cũng nhắn nhủ thế hệ hiện đại một chân lý giản dị: đừng cố săn đuổi thành công hay hạnh phúc một cách ích kỷ. "
                "Càng nhắm thẳng vào chúng, bạn càng dễ hụt hẫng và rơi vào trạng thái trống rỗng hiện sinh. "
                "Hãy quên bớt cái tôi nhỏ bé để dấn thân cho một lý tưởng tử tế hoặc chăm lo cho người mình thương yêu, "
                "rồi hạnh phúc và thành công sẽ tự tìm đến đậu trên vai bạn một cách tự nhiên nhất. "
                "Hôm nay, giữa bộn bề lo toan, hãy dành vài phút lắng lòng tự hỏi: cuộc đời đang trao gửi cho bạn trách nhiệm yêu thương và cống hiến nào? "
                "Cảm ơn bạn đã lắng nghe tại Tủ Sách Tinh Hoa Phạm Hoàng."
            )
        }
    },
]


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).isoformat()

    raw_books = [
        {
            "book_id": b["book_id"],
            "drive_id": b["drive_id"],
            "slug": b["slug"],
            "title": b["title"],
            "author": b["author"],
            "file_name": b["file_name"],
            "size_bytes": b["size_bytes"],
            "size_mb": b["size_mb"],
            "size_display": b["size_display"],
            "updated_at": b["updated_at"],
            "drive_url": b["drive_url"],
            "folder_path": b["folder_path"],
            "category": b["category"],
            "audio_file": b["audio_file"],
        }
        for b in SAMPLE_BOOKS
    ]

    RAW_JSON_PATH.write_text(
        json.dumps(
            {
                "project_name": "Tủ Sách Tinh Hoa - Phạm Hoàng",
                "source_folder_name": FOLDER_NAME,
                "sync_source": "seed_sample_data",
                "synced_at": now_iso,
                "total_books": len(raw_books),
                "books": raw_books,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    LIBRARY_JSON_PATH.write_text(
        json.dumps(
            {
                "project_name": "Tủ Sách Tinh Hoa - Phạm Hoàng",
                "drive_folder_name": FOLDER_NAME,
                "categories": [
                    "Tư duy & Tâm lý hành vi",
                    "Kinh doanh & Chiến lược",
                    "Bán hàng & Nghệ thuật thuyết phục",
                    "Phát triển bản thân & Năng suất",
                    "Tâm hồn & Lẽ sống",
                ],
                "updated_at": now_iso,
                "total_books": len(SAMPLE_BOOKS),
                "books": SAMPLE_BOOKS,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(f"[OK] Đã khởi tạo 5 đầu sách mẫu chuẩn UTF-8 tại {LIBRARY_JSON_PATH}")


if __name__ == "__main__":
    main()
