#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Biên tập chuẩn hóa tiếng Việt đầy đủ (tên sách có dấu, tác giả chính xác, phân loại 6 chủ đề,
Thẻ tri thức 5 phút & kịch bản đọc) cho toàn bộ 241 cuốn sách PDF từ Google Drive.
"""

from __future__ import annotations

import json
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"
RAW_JSON_PATH = BASE_DIR / "data" / "books_raw.json"
LIBRARY_JSON_PATH = BASE_DIR / "data" / "books_library.json"
AUDIO_DIR = BASE_DIR / "audio"

CAT_MINDSET = "Tư duy & Tâm lý hành vi"
CAT_BIZ = "Kinh doanh & Chiến lược"
CAT_SALES = "Bán hàng & Nghệ thuật thuyết phục"
CAT_GROWTH = "Phát triển bản thân & Năng suất"
CAT_SOUL = "Tâm hồn & Lẽ sống"
CAT_COMM = "Kỹ năng & Giao tiếp"

# Bảng tra cứu chuẩn xác tên sách tiếng Việt, tác giả, chủ đề và thông điệp cốt lõi cho các đầu sách trong kho
CURATED_CATALOG: Dict[str, Tuple[str, str, str, str]] = {
    "1-va-99-tai-nang-va-mo-hoi-nuoc-mat": ("1% Tài Năng Và 99% Mồ Hôi Nước Mắt", "John C. Maxwell", CAT_GROWTH, "Tài năng chỉ là điểm xuất phát; sự rèn luyện kỷ luật và thái độ bền bỉ mỗi ngày mới tạo nên người chiến thắng."),
    "10-hanh-phuc-hon": ("10% Hạnh Phúc Hơn", "Dan Harris", CAT_SOUL, "Thiền chánh niệm thực tế giúp giảm bớt tiếng ồn lo âu trong tâm trí mà không cần rời xa cuộc sống hiện đại."),
    "10-nghich-ly-cuoc-song": ("10 Nghịch Lý Cuộc Sống", "Kent M. Keith", CAT_SOUL, "Hãy tiếp tục yêu thương, tử tế và cống hiến dẫu cuộc đời không phải lúc nào cũng đáp trả công bằng."),
    "100-quy-luat-bat-bien-de-thanh-cong-trong-kinh-doanh": ("100 Quy Luật Bất Biến Để Thành Công Trong Kinh Doanh", "Brian Tracy", CAT_BIZ, "Thành công thương trường tuân theo những quy luật nhân quả có thể học hỏi, đo lường và nhân bản."),
    "12-quy-luat-cuoc-doi-than-duoc-cho-cuoc-song-hien-dai": ("12 Quy Luật Cuộc Đời", "Jordan B. Peterson", CAT_SOUL, "Đứng thẳng lưng, nhận trách nhiệm tuyệt đối với cuộc đời mình và tìm ý nghĩa giữa hỗn độn."),
    "21-nguyen-tac-vang-cua-nghe-thuat-lanh-dao": ("21 Nguyên Tắc Vàng Của Nghệ Thuật Lãnh Đạo", "John C. Maxwell", CAT_BIZ, "Năng lực lãnh đạo quyết định giới hạn tăng trưởng của mọi tổ chức; tầm ảnh hưởng phải được vun đắp từng ngày."),
    "29-solution-52-tuan-mo-rong-mang-luoi-kinh-doanh": ("Giải Pháp 29% — 52 Tuần Mở Rộng Mạng Lưới Kinh Doanh", "Ivan Misner", CAT_BIZ, "Xây dựng mạng lưới đối tác tin cậy là đòn bẩy tăng trưởng doanh thu bền vững nhất qua truyền miệng."),
    "32-nguyen-tac-can-ban-cua-cuoc-song": ("32 Nguyên Tắc Căn Bản Của Cuộc Sống", "Dương Thu Hà (tuyển dịch)", CAT_SOUL, "Sống giản dị, tự chủ và biết ơn giúp tâm hồn vững vàng trước mọi biến động."),
    "451-do-fahrenheit": ("451 Độ Fahrenheit", "Ray Bradbury", CAT_SOUL, "Bảo vệ tự do tư duy và văn hóa đọc là bảo vệ linh hồn nhân tính trước sự vô cảm của giải trí nông cạn."),
    "48-nguyen-tac-chu-chot-cua-quyen-luc": ("48 Nguyên Tắc Chủ Chốt Của Quyền Lực", "Robert Greene", CAT_MINDSET, "Thấu hiểu động cơ quyền lực và tâm lý con người giúp bạn tự bảo vệ mình và hành xử chiến lược."),
    "5-ngon-ngu-tinh-yeu": ("5 Ngôn Ngữ Tình Yêu", "Gary Chapman", CAT_COMM, "Yêu thương đúng cách là nói bằng ngôn ngữ cảm xúc mà người thương của bạn thực sự cảm nhận được."),
    "7-thoi-quen-hieu-qua": ("7 Thói Quen Hiệu Quả", "Stephen R. Covey", CAT_GROWTH, "Chuyển hóa từ phụ thuộc sang độc lập và tương thuộc dựa trên các nguyên lý vĩnh cửu của nhân cách."),
    "7-thoi-quen-de-thanh-dat": ("7 Thói Quen Để Thành Đạt", "Stephen R. Covey", CAT_GROWTH, "Làm chủ bản thân từ bên trong ra ngoài bằng sự chủ động, tư duy thắng-thắng và mài sắc bản thân."),
    "ai-che-lung-cho-ban": ("Ai Che Lưng Cho Bạn?", "Keith Ferrazzi", CAT_COMM, "Đằng sau mỗi thành tựu lớn luôn là một nhóm đồng đội chân thành dám góp ý thẳng thắn và nâng đỡ nhau."),
    "ai-cung-giao-tiep-nhung-may-nguoi-ket-noi-john-c-maxwell": ("Ai Cũng Giao Tiếp Nhưng Mấy Người Kết Nối", "John C. Maxwell", CAT_COMM, "Kết nối thực sự không nằm ở việc nói hay về mình, mà ở việc chạm tới trái tim và giá trị của người nghe."),
    "ai-lay-mieng-pho-mai-cua-toi": ("Ai Lấy Miếng Pho Mát Của Tôi?", "Spencer Johnson", CAT_MINDSET, "Thay đổi là quy luật tất yếu: ai nhận ra sớm và hành động thích nghi nhanh sẽ tìm thấy cơ hội mới."),
    "ai-survival-strategy": ("Chiến Lược Sinh Tồn Trong Kỷ Nguyên AI", "Tủ Sách Tinh Hoa", CAT_BIZ, "Làm chủ công cụ AI và nâng cấp tư duy phản biện, sáng tạo để biến trí tuệ nhân tạo thành đòn bẩy sự nghiệp."),
    "am-may-ngu": ("Am Mây Ngủ", "Thích Nhất Hạnh", CAT_SOUL, "Thiền hành, hơi thở chánh niệm và buông thư giúp ta chạm vào bình an ngay trong giây phút hiện tại."),
    "an-lac-tung-buoc-chan": ("An Lạc Từng Bước Chân", "Thích Nhất Hạnh", CAT_SOUL, "Mỗi bước chân, mỗi hơi thở và nụ cười tỉnh thức đều có thể biến đời thường thành cõi bình an."),
    "around-the-world-in-eighty-days": ("80 Ngày Vòng Quanh Thế Giới", "Jules Verne", CAT_SOUL, "Kỷ luật chính xác, lòng quả cảm và sự điềm tĩnh giúp vượt qua mọi trở ngại bất ngờ trên hành trình lớn."),
    "atomic-habit-thay-doi-ti-hon-hieu-qua-bat-ngo": ("Atomic Habits — Thay Đổi Tí Hon Hiệu Quả Bất Ngờ", "James Clear", CAT_GROWTH, "Cải thiện 1% mỗi ngày thông qua hệ thống thói quen tốt sẽ tạo ra kết quả phi thường theo lãi kép."),
    "awaken-your-extraordinary-potential": ("Đánh Thức Tiềm Năng Phi Thường", "Tủ Sách Tinh Hoa", CAT_GROWTH, "Khai phóng sức mạnh nội tại bằng mục tiêu rõ ràng, kỷ luật hành động và niềm tin tích cực."),
    "ba-nguoi-thay-vi-dai-robin-sharma": ("Ba Người Thầy Vĩ Đại", "Robin Sharma", CAT_SOUL, "Khi học trò sẵn sàng, người thầy sẽ xuất hiện để đánh thức lòng can đảm, trí tuệ và sứ mệnh sống."),
    "bac-thay-giao-dich-cu-thich-la-ban": ("Bậc Thầy Giao Dịch — Cứ Thích Là Bán", "Grant Cardone", CAT_SALES, "Bán hàng là kỹ năng sống còn: thuyết phục dựa trên niềm tin mãnh liệt vào giá trị sản phẩm mang lại."),
    "bai-giang-cuoi-cung": ("Bài Giảng Cuối Cùng", "Randy Pausch", CAT_SOUL, "Ta không thể thay đổi những quân bài được chia, nhưng luôn làm chủ cách mình chơi ván bài cuộc đời."),
    "bat-dau-voi-cau-hoi-tai-sao": ("Bắt Đầu Với Câu Hỏi Tại Sao (Start With Why)", "Simon Sinek", CAT_BIZ, "Người ta không mua thứ bạn làm, họ mua lý do tại sao bạn làm điều đó — sứ mệnh tạo ra lòng trung thành."),
    "bat-tre-dong-xanh": ("Bắt Trẻ Đồng Xanh", "J.D. Salinger", CAT_SOUL, "Giữ gìn sự trong sáng của tâm hồn giữa thế giới trưởng thành đầy giả tạo và cô đơn."),
    "be-khoa-bi-mat-trieu-phu": ("Bẻ Khóa Bí Mật Triệu Phú", "Thomas J. Stanley", CAT_BIZ, "Sự giàu có bền vững đến từ lối sống kỷ luật, tích lũy thông minh và tập trung tạo giá trị thực."),
    "bi-mat-the-secret-rhonda-byrne": ("Bí Mật (The Secret)", "Rhonda Byrne", CAT_MINDSET, "Sự tập trung tâm trí, lòng biết ơn và hình dung tích cực thu hút những nguồn lực tương ứng về phía bạn."),
    "bi-mat-cua-nuoc-masaru-emoto": ("Bí Mật Của Nước", "Masaru Emoto", CAT_SOUL, "Năng lượng của lời nói yêu thương, lòng biết ơn và ý niệm thiện lành có sức chữa lành kỳ diệu."),
    "bi-mat-tu-duy-trieu-phu": ("Bí Mật Tư Duy Triệu Phú", "T. Harv Eker", CAT_MINDSET, "Thế giới bên ngoài phản ánh bản kế hoạch tài chính trong tâm thức; muốn đổi hoa trái, hãy đổi gốc rễ tư duy."),
    "bon-mua-cuoc-song": ("Bốn Mùa Cuộc Sống", "Jim Rohn", CAT_GROWTH, "Cuộc đời vận hành theo bốn mùa: hãy gieo trồng kỷ luật vào mùa xuân và thu hoạch khôn ngoan vào mùa thu."),
    "bon-thoa-uoc-don-miguel-ruiz": ("Bốn Thỏa Ước", "Don Miguel Ruiz", CAT_SOUL, "Giữ lời nói không tì vết, không suy diễn, không vơ vào mình và luôn làm hết sức sẽ giải phóng tâm hồn."),
    "ban-ve-binh-phap-ton-tu": ("Bàn Về Binh Pháp Tôn Tử", "Chủ tịch Hồ Chí Minh (biên dịch)", CAT_BIZ, "Biết người biết ta, nắm thời thế và giành thắng lợi bằng mưu lược trước khi giao chiến."),
    "ben-rang-tuyet-son": ("Bên Rặng Tuyết Sơn", "Swami Amar Jyoti & Nguyên Phong", CAT_SOUL, "Hành trình tìm về trí tuệ phương Đông giúp nhận ra sự bình an vốn có ngay trong tâm mỗi người."),
    "buoc-cham-lai-giua-the-gian-voi-va": ("Bước Chậm Lại Giữa Thế Gian Vội Vã", "Hae Min", CAT_SOUL, "Khi tâm trí lắng xuống, thế gian tự khắc dịu lại; hạnh phúc nằm ở sự bao dung và thảnh thơi hiện tại."),
    "ban-co-the-dam-phan-bat-cu-dieu-gi": ("Bạn Có Thể Đàm Phán Bất Cứ Điều Gì", "Herb Cohen", CAT_COMM, "Đàm phán thành công là sự kết hợp của thông tin, thời gian và sức mạnh tâm lý để đôi bên cùng thắng."),
    "ban-that-ba-dao": ("Bạn Thật Bá Đạo!", "Jen Sincero", CAT_GROWTH, "Ngừng nghi ngờ bản thân, đầu tư cho ước mơ và hành động táo bạo ngay từ hôm nay."),
    "chicken-soup-for-the-soul-tap-1": ("Chicken Soup For The Soul – Tập 1", "Jack Canfield & Mark Victor Hansen", CAT_SOUL, "Những câu chuyện nhân văn sưởi ấm trái tim, đánh thức lòng trắc ẩn và niềm tin vào điều tử tế."),
    "chicken-soup-for-the-soul-tap-2": ("Chicken Soup For The Soul – Tập 2", "Jack Canfield & Mark Victor Hansen", CAT_SOUL, "Tình yêu thương, sự sẻ chia và nghị lực vượt khó giúp con người vượt qua nghịch cảnh."),
    "chicken-soup-for-the-soul-tap-3": ("Chicken Soup For The Soul – Tập 3", "Jack Canfield & Mark Victor Hansen", CAT_SOUL, "Những bài học cuộc sống sâu sắc giúp trân trọng gia đình, tình bạn và từng khoảnh khắc hiện tại."),
    "chien-luoc-dai-duong-xanh": ("Chiến Lược Đại Dương Xanh", "W. Chan Kim & Renée Mauborgne", CAT_BIZ, "Thay vì cạnh tranh đẫm máu ở đại dương đỏ, hãy kiến tạo giá trị mới để mở ra đại dương xanh không đối thủ."),
    "chien-thang-con-quy-trong-ban-napoleon-hill": ("Chiến Thắng Con Quỷ Trong Bạn", "Napoleon Hill", CAT_MINDSET, "Kẻ thù lớn nhất của thành công là thói quen buông xuôi không suy nghĩ; làm chủ tâm trí để giành tự do."),
    "chien-thang-tro-choi-cuoc-song": ("Chiến Thắng Trò Chơi Cuộc Sống", "Adam Khoo", CAT_GROWTH, "Thành công là trò chơi của tư duy, chiến lược đúng và hành động bền bỉ vượt lên giới hạn bản thân."),
    "cho-khe-nhan-vang": ("Cho Khế Nhận Vàng", "Nhiều tác giả", CAT_BIZ, "Triết lý cho đi giá trị chân thành trước khi nhận lại tạo nên uy tín và thịnh vượng bền vững."),
    "cho-khe-nhan-vang-2": ("Cho Khế Nhận Vàng (Bản 2)", "Nhiều tác giả", CAT_BIZ, "Chia sẻ tri thức và giúp đỡ người khác thành công là con đường nhanh nhất để mở rộng cơ hội của chính mình."),
    "chu-nghia-khac-ky-phong-cach-song-ban-linh-va-binh-than": ("Chủ Nghĩa Khắc Kỷ — Phong Cách Sống Bản Lĩnh Và Bình Thản", "William B. Irvine", CAT_SOUL, "Tập trung vào điều mình kiểm soát được và thực hành biết đủ giúp giữ tâm an giữa mọi thăng trầm."),
    "chang-hai-au-ky-dieu": ("Chàng Hải Âu Kỳ Diệu", "Richard Bach", CAT_SOUL, "Dám bay cao hơn giới hạn bầy đàn để theo đuổi sự hoàn thiện và tự do của chính mình."),
    "coachability-than-tam-tri-in-the-ai-era": ("Coachability — Thân Tâm Trí Trong Kỷ Nguyên AI", "Tủ Sách Tinh Hoa", CAT_GROWTH, "Khả năng học hỏi không ngừng, lắng nghe phản hồi và rèn luyện Thân-Tâm-Trí quyết định sức bật trong thời đại AI."),
    "con-duong-chuyen-hoa": ("Con Đường Chuyển Hóa", "Thích Nhất Hạnh", CAT_SOUL, "Chuyển hóa khổ đau từ gốc rễ bằng sự lắng nghe sâu sắc, chánh niệm và lòng từ bi."),
    "con-duong-di-den-thanh-cong-bang-su-tu-te": ("Con Đường Đi Đến Thành Công Bằng Sự Tử Tế", "Inamori Kazuo", CAT_BIZ, "Động cơ thiện lương, nỗ lực không thua kém ai và tâm thế phụng sự là nền tảng của doanh nghiệp trường tồn."),
    "cu-hich-cuon-sach-tao-nen-su-khac-biet-richard-h-thaler-cass-r-sunstein": ("Cú Hích (Nudge)", "Richard H. Thaler & Cass R. Sunstein", CAT_MINDSET, "Thiết kế lựa chọn khéo léo giúp con người tự nhiên đưa ra quyết định tốt hơn cho sức khỏe và tài chính."),
    "ca-voi-trang-co-anh-minh-hoa": ("Cá Voi Trắng (Moby Dick)", "Herman Melville", CAT_SOUL, "Bài học sâu sắc về nỗi ám ảnh mù quáng và sức mạnh bao la của thiên nhiên trước kiêu ngạo con người."),
    "cach-song-tu-binh-thuong-tro-nen-phi-thuong": ("Cách Sống: Từ Bình Thường Trở Nên Phi Thường", "Inamori Kazuo", CAT_GROWTH, "Kết quả cuộc đời = Tư duy × Nhiệt huyết × Năng lực; giữ tư duy chính trực là hệ số nhân quan trọng nhất."),
    "cau-chuyen-dong-song": ("Câu Chuyện Dòng Sông (Siddhartha)", "Hermann Hesse", CAT_SOUL, "Chân lý không thể truyền đạt bằng giáo điều mà phải được tự thân trải nghiệm qua dòng chảy cuộc đời."),
    "dam-nghi-lai": ("Dám Nghĩ Lại (Think Again)", "Adam Grant", CAT_MINDSET, "Trí tuệ không chỉ là học nhanh, mà là dũng cảm gỡ bỏ định kiến cũ để cập nhật góc nhìn đúng đắn hơn."),
    "dam-nghi-lon": ("Dám Nghĩ Lớn", "David J. Schwartz", CAT_MINDSET, "Quy mô thành công được quyết định bởi tầm vóc niềm tin và thói quen tư duy giải pháp thay vì viện cớ."),
    "dan-dau-hay-la-chet": ("Dẫn Đầu Hay Là Chết", "Grant Cardone", CAT_SALES, "Muốn bứt phá thị trường, hãy đặt mục tiêu gấp 10 lần và hành động quyết liệt thay vì chỉ cạnh tranh."),
    "dieu-ky-dieu-cua-thai-do-song-mac-anderson": ("Điều Kỳ Diệu Của Thái Độ Sống", "Mac Anderson", CAT_GROWTH, "Thái độ tích cực mỗi sáng biến trở ngại thành cơ hội và lan tỏa năng lượng truyền cảm hứng quanh bạn."),
    "donkihote-nha-quy-toc-tai-ba-xu-mantra": ("Don Quixote — Nhà Quý Tộc Tài Ba Xứ Mancha", "Miguel de Cervantes", CAT_SOUL, "Kiệt tác về lý tưởng, lòng nhân hậu và ranh giới giữa mộng tưởng với thực tế cuộc đời."),
    "dam-lanh-dao": ("Dám Lãnh Đạo (Dare to Lead)", "Brené Brown", CAT_BIZ, "Lãnh đạo đích thực đòi hỏi sự dũng cảm đối diện tổn thương, xây dựng niềm tin và đối thoại chân thành."),
    "dam-thanh-cong": ("Dám Thành Công", "Jack Canfield & Mark Victor Hansen", CAT_GROWTH, "Tin vào sứ mệnh cá nhân và kiên trì bước qua nỗi sợ thất bại sẽ mở khóa mọi tiềm năng."),
    "dau-chan-tren-cat": ("Dấu Chân Trên Cát", "Mika Waltari", CAT_SOUL, "Hành trình tìm kiếm đức tin, tình yêu và ý nghĩa tồn tại giữa những biến động của thời đại."),
    "flow-the-psychology-of-optimal-experience": ("Flow — Dòng Chảy: Tâm Lý Học Về Trải Nghiệm Tối Ưu", "Mihaly Csikszentmihalyi", CAT_MINDSET, "Hạnh phúc đích thực xuất hiện khi bạn đắm chìm hoàn toàn vào công việc có thử thách cân xứng với kỹ năng."),
    "gatsby-vi-dai": ("Gatsby Vĩ Đại", "F. Scott Fitzgerald", CAT_SOUL, "Tác phẩm kinh điển soi chiếu giấc mơ giàu sang, sự phù hoa và khát vọng tình yêu bất diệt."),
    "giet-con-chim-nhai": ("Giết Con Chim Nhại", "Harper Lee", CAT_SOUL, "Lòng trắc ẩn, công lý và sự thấu cảm người khác giúp ta giữ vững nhân phẩm trước định kiến xã hội."),
    "giai-phap-cho-doi-moi-va-sang-tao": ("Giải Pháp Cho Đổi Mới Và Sáng Tạo", "Clayton M. Christensen & Michael E. Raynor", CAT_BIZ, "Hiểu công việc khách hàng thực sự cần thuê sản phẩm giải quyết để tạo đột phá tăng trưởng bền vững."),
    "grit-vung-tam-ben-chi-at-thanh-cong": ("Grit — Vững Tâm Bền Chí Ắt Thành Công", "Angela Duckworth", CAT_GROWTH, "Đam mê kết hợp với sự bền bỉ dài hạn quan trọng gấp đôi tài năng bẩm sinh trên con đường thành đạt."),
    "ga-nghien-giay-tu-truyen-cua-nha-sang-lap-nike": ("Gã Nghiện Giày — Tự Truyện Nhà Sáng Lập NIKE", "Phil Knight", CAT_BIZ, "Mọi đế chế kinh doanh vĩ đại đều khởi đầu từ một ý tưởng điên rồ, niềm tin bất khuất và không bỏ cuộc."),
    "hieu-ve-trai-tim-minh-niem": ("Hiểu Về Trái Tim", "Thích Minh Niệm", CAT_SOUL, "Thấu hiểu từng trạng thái khổ đau, giận hờn, buông xả để chữa lành và làm chủ nội tâm."),
    "hoa-sen-tren-tuyet": ("Hoa Sen Trên Tuyết", "Nguyên Phong", CAT_SOUL, "Nghị lực tu tập, lòng từ bi và sự tĩnh tại giúp chuyển hóa nghịch cảnh khốc liệt thành trí tuệ."),
    "hoa-troi-tren-song-nuoc": ("Hoa Trôi Trên Sóng Nước", "Myodo Satomi", CAT_SOUL, "Vẻ đẹp của tâm hồn biết buông bỏ chấp niệm và sống trọn vẹn với thiên nhiên từng ngày."),
    "hoang-tu-be": ("Hoàng Tử Bé", "Antoine de Saint-Exupéry", CAT_SOUL, "Điều cốt lõi vô hình trước mắt thường; ta chỉ nhìn thấy rõ bằng trái tim chân thành."),
    "homo-deus-luoc-su-tuong-lai": ("Homo Deus — Lược Sử Tương Lai", "Yuval Noah Harari", CAT_MINDSET, "Nhìn rõ tương lai của công nghệ sinh học, dữ liệu lớn và AI để định vị giá trị con người."),
    "hoan-thanh-moi-viec-khong-he-kho-danh-cho-tuoi-teen": ("Hoàn Thành Mọi Việc Không Hề Khó", "David Allen & cộng sự", CAT_GROWTH, "Giải phóng bộ não khỏi ghi nhớ vụn vặt bằng hệ thống thu thập, sắp xếp và hành động từng bước."),
    "khai-phong-than-tam-tri-xai": ("Khai Phóng Thân Tâm Trí xAI", "Tủ Sách Tinh Hoa", CAT_GROWTH, "Kết hợp sức khỏe thể chất, sự bình an tâm trí và tư duy cộng tác AI để đạt hiệu suất đột phá."),
    "khi-nguoi-ta-tu-duy": ("Khi Người Ta Tư Duy (As a Man Thinketh)", "James Allen", CAT_MINDSET, "Con người là kết quả của những gì họ nuôi dưỡng trong tâm trí; làm chủ suy nghĩ là làm chủ vận mệnh."),
    "khoi-nghiep-tinh-gon": ("Khởi Nghiệp Tinh Gọn (The Lean Startup)", "Eric Ries", CAT_BIZ, "Xây dựng sản phẩm tối thiểu (MVP), đo lường phản hồi thực tế và học hỏi nhanh để tránh đốt vốn sai lầm."),
    "khoi-nghiep-tinh-gon-2": ("Khởi Nghiệp Tinh Gọn (Bản 2)", "Eric Ries", CAT_BIZ, "Vòng lặp Xây dựng – Đo lường – Học hỏi giúp doanh nghiệp mới kiểm chứng giả thuyết thị trường cực nhanh."),
    "khoi-nghiep-voi-100-chris-guillebeau": ("Khởi Nghiệp Với 100$", "Chris Guillebeau", CAT_BIZ, "Biến đam mê và kỹ năng cá nhân thành mô hình kinh doanh tinh gọn tạo thu nhập tự do với vốn tối thiểu."),
    "khong-den-mot": ("Không Đến Một (Zero to One)", "Peter Thiel & Blake Masters", CAT_BIZ, "Cạnh tranh là dành cho kẻ thua cuộc; hãy tạo ra giá trị độc nhất đưa thế giới đi từ 0 đến 1."),
    "khong-diet-khong-sinh-dung-so-hai": ("Không Diệt Không Sinh Đừng Sợ Hãi", "Thích Nhất Hạnh", CAT_SOUL, "Bản chất của vạn vật là tiếp nối chứ không biến mất; nhìn sâu vào vô thường để sống không sợ hãi."),
    "kham-pha-suc-manh-ban-than": ("Khám Phá Sức Mạnh Bản Thân", "Gillian Stokes", CAT_GROWTH, "Nhận diện điểm mạnh cốt lõi và giá trị cá nhân để tự tin định hướng sự nghiệp."),
    "kheo-an-noi-se-co-duoc-thien-ha": ("Khéo Ăn Nói Sẽ Có Được Thiên Hạ", "Trác Nhã", CAT_COMM, "Lời nói đúng lúc, đúng mực và thấu hiểu tâm lý người nghe mở ra mọi cánh cửa hợp tác."),
    "kha-nang-cai-thien-nghich-canh": ("Khả Năng Cải Thiện Nghịch Cảnh (Antifragile)", "Nassim Nicholas Taleb", CAT_MINDSET, "Thiết kế cuộc sống và tài chính theo hướng càng gặp biến cố bất ngờ lại càng mạnh mẽ hơn."),
    "kinh-thanh-ve-nghe-thuat-ban-hang": ("Kinh Thánh Về Nghệ Thuật Bán Hàng", "Jeffrey Gitomer", CAT_SALES, "Khách hàng ghét bị ép mua nhưng rất thích tự mua hàng từ người bạn chuyên gia đáng tin cậy."),
    "kinh-te-hoc-hai-huoc": ("Kinh Tế Học Hài Hước (Freakonomics)", "Steven D. Levitt & Stephen J. Dubner", CAT_MINDSET, "Đặt câu hỏi ngược dòng và đọc dữ liệu đằng sau động cơ ẩn giấu để nhìn thấu bản chất vấn đề."),
    "kieng-ba-chan-cua-su-thanh-cong": ("Kiềng Ba Chân Của Sự Thành Công", "Tủ Sách Tinh Hoa", CAT_GROWTH, "Cân bằng ba trụ cột Tư duy đúng, Kỹ năng sắc bén và Thói quen kỷ luật để phát triển bền vững."),
    "lam-chu-binh-minh-song-doi-xuat-chung": ("Làm Chủ Bình Minh Sống Đời Xuất Chúng (The 5 AM Club)", "Robin Sharma", CAT_GROWTH, "Công thức 20/20/20 lúc 5 giờ sáng — vận động, chiêm nghiệm và học tập — kiến tạo cả ngày đỉnh cao."),
    "lanh-dao-luon-an-sau-cung": ("Lãnh Đạo Luôn Ăn Sau Cùng", "Simon Sinek", CAT_BIZ, "Văn hóa tổ chức xuất sắc hình thành khi người lãnh đạo đặt sự an toàn và trưởng thành của đội ngũ lên trước."),
    "lao-tu-dao-duc-kinh": ("Đạo Đức Kinh — Lão Tử", "Nguyễn Hiến Lê (dịch & bình)", CAT_SOUL, "Thuận theo tự nhiên, lấy nhu thắng cương và giữ tâm hư tĩnh là đỉnh cao trí tuệ trị thân và trị thế."),
    "luat-hap-dan-bi-mat-toi-cao": ("Luật Hấp Dẫn — Bí Mật Tối Cao", "Michael Losier", CAT_MINDSET, "Điều chỉnh tần số suy nghĩ, cảm xúc và ngôn từ hướng về điều bạn mong muốn thay vì điều bạn lo sợ."),
    "lam-chu-giong-noi-trong-dau": ("Làm Chủ Giọng Nói Trong Đầu", "Blair Singer", CAT_MINDSET, "Thành công hay thất bại được quyết định bởi cuộc đối thoại thầm lặng bên trong tâm trí mỗi ngày."),
    "lam-chu-tu-duy-thay-doi-van-menh": ("Làm Chủ Tư Duy Thay Đổi Vận Mệnh", "Adam Khoo", CAT_GROWTH, "Tái lập trình niềm tin, mục tiêu và thói quen bằng các kỹ thuật NLP thực tế để bứt phá thu nhập."),
    "loi-song-toi-gian-cua-nguoi-nhat": ("Lối Sống Tối Giản Của Người Nhật", "Sasaki Fumio", CAT_SOUL, "Bớt đi đồ đạc thừa thãi để giải phóng thời gian, không gian và năng lượng cho hạnh phúc thực sự."),
    "loi-song-toi-gian-thoi-cong-nghe-so": ("Lối Sống Tối Giản Thời Công Nghệ Số", "Cal Newport", CAT_GROWTH, "Chủ động thanh lọc ứng dụng gây xao nhãng để lấy lại sự tập trung sâu và tự chủ tinh thần."),
    "mac-ke-no-lam-toi-di-richard-branson": ("Mặc Kệ Nó, Làm Tới Đi!", "Richard Branson", CAT_BIZ, "Đừng chờ mọi thứ hoàn hảo mới bắt đầu; hãy dũng cảm thử nghiệm, học nhanh và tận hưởng hành trình."),
    "marketing-phai-ban-duoc-hang": ("Marketing Phải Bán Được Hàng", "Donald Miller & J. J. Peterson", CAT_SALES, "Xây dựng phễu thông điệp StoryBrand biến khách hàng thành nhân vật chính và dẫn dắt họ mua hàng rõ ràng."),
    "mastering-meaning": ("Làm Chủ Ý Nghĩa Cuộc Sống", "Tủ Sách Tinh Hoa", CAT_SOUL, "Tìm thấy la bàn giá trị cá nhân giúp mọi hành động hằng ngày trở nên sáng tỏ và đầy động lực."),
    "muon-an-duoc-an": ("Muốn An Được An", "Thích Nhất Hạnh", CAT_SOUL, "Bình an không nằm ở việc trốn chạy hoàn cảnh, mà ở khả năng trở về chăm sóc tâm mình ngay lúc này."),
    "muon-kiep-nhan-sinh": ("Muôn Kiếp Nhân Sinh — Tập 1", "Nguyên Phong", CAT_SOUL, "Hiểu quy luật nhân quả để sống thiện lương, tỉnh thức và gieo hạt lành cho tương lai."),
    "muon-kiep-nhan-sinh-2": ("Muôn Kiếp Nhân Sinh — Tập 2", "Nguyên Phong", CAT_SOUL, "Sức mạnh của lòng từ bi và trí tuệ giúp hóa giải nghiệp lực và nâng tầm thức tỉnh cộng đồng."),
    "muon-kiep-nhan-sinh-3": ("Muôn Kiếp Nhân Sinh — Tập 3", "Nguyên Phong", CAT_SOUL, "Thông điệp chuyển hóa tâm thức nhân loại thông qua tình yêu thương và trách nhiệm bảo vệ Trái Đất."),
    "mot-tu-duy-hoan-toan-moi": ("Một Tư Duy Hoàn Toàn Mới", "Daniel H. Pink", CAT_MINDSET, "Tương lai thuộc về những người kết hợp được tư duy logic với sáng tạo, đồng cảm và tổng hợp bức tranh lớn."),
    "nghe-thuat-ban-hang-cua-nguoi-do-thai": ("Nghệ Thuật Bán Hàng Của Người Do Thái", "Yaniv Zaid", CAT_SALES, "Lắng nghe sắc bén, đặt câu hỏi đúng trọng tâm và đàm phán linh hoạt để đạt thỏa thuận đôi bên hài lòng."),
    "nghe-thuat-tu-duy-ranh-mach": ("Nghệ Thuật Tư Duy Rành Mạch", "Rolf Dobelli", CAT_MINDSET, "Nhận diện 99 lỗi tư duy và thiên kiến phổ biến giúp bạn tránh bẫy sai lầm trong đầu tư và cuộc sống."),
    "nghe-thuat-hanh-phuc-trong-the-gioi-phien-nao": ("Nghệ Thuật Hạnh Phúc Trong Thế Giới Phiền Não", "Đạt Lai Lạt Ma & Howard Cutler", CAT_SOUL, "Hạnh phúc là một kỹ năng tâm lý có thể rèn luyện mỗi ngày qua lòng trắc ẩn và sự điềm tĩnh."),
    "nghe-thuat-lang-nghe-trong-giao-tiep": ("Nghệ Thuật Lắng Nghe Trong Giao Tiếp", "Dale Carnegie", CAT_COMM, "Lắng nghe chân thành bằng cả ánh mắt và sự hiện diện là cách nhanh nhất chinh phục lòng người."),
    "nghe-thuat-noi-truoc-cong-chung": ("Nghệ Thuật Nói Trước Công Chúng", "Dale Carnegie", CAT_COMM, "Vượt qua nỗi sợ sân khấu bằng sự chuẩn bị kỹ lưỡng, câu chuyện chân thật và nhiệt huyết chia sẻ."),
    "nghe-thuat-quyen-ru": ("Nghệ Thuật Quyến Rũ", "Robert Greene", CAT_SALES, "Thấu hiểu tâm lý khao khát của người đối diện để tạo sức hút tự nhiên và khả năng thuyết phục sâu sắc."),
    "nghe-thuat-theo-duoi-su-toi-gian": ("Nghệ Thuật Theo Đuổi Sự Tối Giản (Essentialism)", "Greg McKeown", CAT_GROWTH, "Làm ít hơn nhưng chất lượng hơn: loại bỏ 90% việc thứ yếu để dồn toàn lực cho 10% việc cốt lõi."),
    "nghe-thuat-tinh-te-cua-viec-dech-them-quan-tam": ("Nghệ Thuật Tinh Tế Của Việc Đếch Thèm Quan Tâm", "Mark Manson", CAT_MINDSET, "Đừng lãng phí năng lượng vào những điều vô nghĩa; hãy chọn đúng giá trị xứng đáng để dấn thân."),
    "nguoi-giau-co-nhat-thanh-babylon": ("Người Giàu Có Nhất Thành Babylon", "George S. Clason", CAT_BIZ, "Trích tối thiểu 10% thu nhập trả cho mình trước, kiểm soát chi tiêu và để tiền sinh sôi an toàn."),
    "nguoi-gioi-khong-phai-la-nguoi-lam-tat-ca": ("Người Giỏi Không Phải Là Người Làm Tất Cả", "Donna M. Genett", CAT_BIZ, "Nghệ thuật ủy quyền đúng người, đúng việc giúp nhà quản lý nhân bội hiệu suất và phát triển nhân sự."),
    "nguyen-ly-80-20-bi-quyet-lam-it-duoc-nhieu": ("Nguyên Lý 80/20 — Bí Quyết Làm Ít Được Nhiều", "Richard Koch", CAT_GROWTH, "80% kết quả đến từ 20% nguyên nhân trọng yếu; hãy tập trung tài nguyên vào 20% tinh hoa đó."),
    "nguoi-nam-cham-bi-mat-cua-luat-hap-dan": ("Người Nam Châm — Bí Mật Của Luật Hấp Dẫn", "Jack Canfield & D.D. Watkins", CAT_MINDSET, "Bạn trở thành những gì bạn suy nghĩ nhiều nhất; nâng tầm rung động tích cực bằng hành động và biết ơn."),
    "nguoi-tu-the-ky": ("Người Tù Thế Kỷ — Tự Truyện Nelson Mandela", "Nelson Mandela", CAT_SOUL, "Lòng bao dung vĩ đại và ý chí bất khuất trước bất công có thể hàn gắn cả một dân tộc."),
    "nha-lanh-dao-khong-chuc-danh": ("Nhà Lãnh Đạo Không Chức Danh", "Robin Sharma", CAT_GROWTH, "Bạn không cần chức vị mới có thể tạo ảnh hưởng: hãy làm việc xuất sắc và phục vụ tận tâm ở mọi vị trí."),
    "nhung-ke-xuat-chung": ("Những Kẻ Xuất Chúng (Outliers)", "Malcolm Gladwell", CAT_MINDSET, "Thành công đỉnh cao là sự kết hợp của thời cơ, môi trường văn hóa và quy tắc 10.000 giờ rèn luyện chuyên sâu."),
    "nhung-nguoi-khon-kho": ("Những Người Khốn Khổ", "Victor Hugo", CAT_SOUL, "Bản trường ca bất hủ về lòng nhân ái, sự cứu rỗi và sức mạnh cảm hóa của tình yêu thương con người."),
    "nha-gia-kim": ("Nhà Giả Kim", "Paulo Coelho", CAT_SOUL, "Khi bạn thực sự khao khát điều gì, cả vũ trụ sẽ hợp lực giúp bạn thực hiện truyền thuyết cá nhân."),
    "nha-dau-tu-thong-minh": ("Nhà Đầu Tư Thông Minh", "Benjamin Graham", CAT_BIZ, "Mua tài sản thấp hơn giá trị thực với biên độ an toàn cao và giữ tâm lý vững vàng trước ngài Thị Trường."),
    "nhat-ky-anne-frank": ("Nhật Ký Anne Frank", "Anne Frank", CAT_SOUL, "Ánh sáng hy vọng và niềm tin vào bản chất thiện lương của con người ngay giữa bóng tối chiến tranh."),
    "nhung-cau-chuyen-cuoc-song": ("Những Câu Chuyện Cuộc Sống", "Nhiều tác giả", CAT_SOUL, "Những mẩu chuyện nhỏ giàu triết lý giúp làm mới góc nhìn sống tích cực và trân trọng hiện tại."),
    "nhung-nguyen-tac-thanh-cong": ("Những Nguyên Tắc Thành Công", "Jack Canfield", CAT_GROWTH, "Chịu trách nhiệm 100% về cuộc đời mình và áp dụng có hệ thống 64 nguyên tắc bứt phá mọi lĩnh vực."),
    "nhung-ngay-thu-ba-voi-thay-morrie": ("Những Ngày Thứ Ba Với Thầy Morrie", "Mitch Albom", CAT_SOUL, "Học cách chết để biết cách sống: buông bỏ vật chất phù du để trân trọng tình yêu và sự tha thứ."),
    "nhung-quy-luat-cua-ban-chat-con-nguoi": ("Những Quy Luật Của Bản Chất Con Người", "Robert Greene", CAT_MINDSET, "Đọc vị tâm lý, cái tôi và cảm xúc ẩn giấu để làm chủ phản ứng bản thân và thấu hiểu người khác."),
    "nhung-quy-tac-vang-cua-napoleon-hill": ("Những Quy Tắc Vàng Của Napoleon Hill", "Napoleon Hill", CAT_GROWTH, "Xây dựng mục tiêu rõ ràng, tự kỷ ám thị tích cực và kiên trì biến khát vọng thành thành quả."),
    "nhung-don-tam-ly-trong-thuyet-phuc": ("Những Đòn Tâm Lý Trong Thuyết Phục (Influence)", "Robert B. Cialdini", CAT_SALES, "Nắm vững 6 vũ khí ảnh hưởng: Đáp trả, Nhất quán, Bằng chứng xã hội, Thiện cảm, Uy quyền và Khan hiếm."),
    "nuoi-day-mot-dua-tre-hanh-phuc": ("Nuôi Dạy Một Đứa Trẻ Hạnh Phúc", "Jessica Joelle Alexander", CAT_SOUL, "Nuôi dưỡng con trẻ bằng sự đồng cảm, tự lập, vui chơi và góc nhìn tích cực theo triết lý Đan Mạch."),
    "noi-dau-cua-chang-werther": ("Nỗi Đau Của Chàng Werther", "Johann Wolfgang von Goethe", CAT_SOUL, "Hiểu chiều sâu cảm xúc lãng mạn và sự cần thiết của cân bằng lý trí trước những cơn bão nội tâm."),
    "phi-ly-tri": ("Phi Lý Trí (Predictably Irrational)", "Dan Ariely", CAT_MINDSET, "Con người thường đưa ra quyết định phi lý trí một cách có quy luật; nhận biết để chọn lựa thông minh hơn."),
    "phat-trien-ky-nang-lanh-dao": ("Phát Triển Kỹ Năng Lãnh Đạo", "John C. Maxwell", CAT_BIZ, "Phát triển tầm nhìn, ưu tiên hóa công việc và xây dựng đội ngũ kế thừa là cốt lõi của lãnh đạo."),
    "phep-la-cua-su-tinh-thuc": ("Phép Lạ Của Sự Tỉnh Thức", "Thích Nhất Hạnh", CAT_SOUL, "Rửa bát để rửa bát, uống trà để uống trà — chánh niệm biến mọi việc thường nhật thành phép màu."),
    "phuong-phap-hoc-tap-khong-gioi-han": ("Phương Pháp Học Tập Không Giới Hạn (Limitless)", "Jim Kwik", CAT_GROWTH, "Nâng cấp Tư duy, Động lực và Phương pháp đọc nhanh ghi nhớ sâu để học bất kỳ kỹ năng nào gấp bội."),
    "phu-nu-diem-tinh-la-nguoi-hanh-phuc-nhat": ("Phụ Nữ Điềm Tĩnh Là Người Hạnh Phúc Nhất", "Thiên Thai & Vi Khanh", CAT_SOUL, "Sự độc lập nội tâm, điềm đạm và yêu thương bản thân giúp người phụ nữ tỏa sáng rạng rỡ."),
    "phung-su-de-dan-dau-tu-duy-lanh-dao-the-ky-21": ("Phụng Sự Để Dẫn Đầu", "James M. Strock", CAT_BIZ, "Nhà lãnh đạo thế kỷ 21 tạo ảnh hưởng bền vững bằng phụng sự khách hàng, đồng đội và xã hội."),
    "quang-ganh-lo-di-va-vui-song": ("Quẳng Gánh Lo Đi Và Vui Sống", "Dale Carnegie", CAT_SOUL, "Sống trong ngăn kín của ngày hôm nay, chấp nhận điều tồi tệ nhất và hành động giải quyết ngay."),
    "scan-the-factfullness": ("Sự Thật Về Thế Giới (Factfulness)", "Hans Rosling", CAT_MINDSET, "Vượt qua 10 bản năng bóp méo nhận thức bằng cách nhìn thế giới qua dữ liệu thực tế khách quan."),
    "suc-manh-cua-hien-tai": ("Sức Mạnh Của Hiện Tại (The Power of Now)", "Eckhart Tolle", CAT_SOUL, "Khổ đau sinh ra từ việc chìm đắm quá khứ hay lo âu tương lai; bình an chỉ có ở giây phút hiện tại."),
    "suc-manh-cua-thoi-quen": ("Sức Mạnh Của Thói Quen", "Charles Duhigg", CAT_GROWTH, "Thay đổi bất kỳ thói quen nào bằng cách giữ nguyên Tín hiệu và Phần thưởng, chỉ thay đổi Hành động."),
    "suc-manh-cua-tinh-lang": ("Sức Mạnh Của Tĩnh Lặng (Stillness Speaks)", "Eckhart Tolle", CAT_SOUL, "Trong khoảnh khắc tĩnh lặng giữa các suy nghĩ, trí tuệ sâu sắc và sự an yên tự nhiên hiển lộ."),
    "suc-manh-tiem-thuc-joseph-murphy": ("Sức Mạnh Tiềm Thức", "Joseph Murphy", CAT_MINDSET, "Tiềm thức chấp nhận mọi điều bạn tin tưởng sâu sắc; gieo ý niệm tích cực trước khi ngủ để dẫn lối thành công."),
    "suy-nghi-va-lam-giau": ("Nghĩ Giàu Làm Giàu (Think and Grow Rich)", "Napoleon Hill", CAT_BIZ, "Khát vọng cháy bỏng kết hợp niềm tin, kế hoạch cụ thể và nhóm trí tuệ ưu tú biến ý tưởng thành tài sản."),
    "suy-tuong": ("Suy Tưởng (Meditations)", "Marcus Aurelius", CAT_SOUL, "Nhật ký triết học Khắc kỷ của hoàng đế La Mã giúp giữ tâm trí bất động giữa sóng gió quyền lực."),
    "song-cho-dieu-y-nghia-hon": ("Sống Cho Điều Ý Nghĩa Hơn", "Nick Vujicic", CAT_SOUL, "Giới hạn lớn nhất không nằm ở cơ thể, mà ở niềm tin; sống cống hiến tạo nên kỳ tích phi thường."),
    "su-menh-khoi-nghiep": ("Sứ Mệnh Khởi Nghiệp (The Millionaire Fastlane)", "MJ DeMarco", CAT_BIZ, "Thoát khỏi lối mòn tiết kiệm chậm chạp bằng cách xây dựng hệ thống kinh doanh tạo giá trị quy mô lớn."),
    "suc-manh-cua-ngon-ngu-khong-loi": ("Sức Mạnh Của Ngôn Ngữ Không Lời", "Carol Kinsey Goman", CAT_COMM, "Ánh mắt, nụ cười, tư thế và khoảng cách giao tiếp truyền đi tới 70% thông điệp thuyết phục."),
    "suc-manh-cua-ngon-tu": ("Sức Mạnh Của Ngôn Từ", "Don Gabor", CAT_COMM, "Chọn lọc ngôn từ tích cực, súc tích và tôn trọng giúp biến mọi cuộc trò chuyện thành cơ hội."),
    "suc-manh-cua-su-tu-te": ("Sức Mạnh Của Sự Tử Tế", "Linda Kaplan Thaler & Robin Koval", CAT_COMM, "Tử tế không phải yếu đuối mà là lợi thế cạnh tranh tuyệt đối tạo thiện cảm và kết nối lâu dài."),
    "suc-manh-cua-su-tu-te-va-tinh-than-ben-bi": ("Sức Mạnh Của Sự Tử Tế Và Tinh Thần Bền Bỉ", "Tủ Sách Tinh Hoa", CAT_SOUL, "Kết hợp trái tim nhân hậu với ý chí kiên cường giúp bạn vượt bão giông và lan tỏa giá trị."),
    "suc-manh-cua-tap-trung": ("Sức Mạnh Của Tập Trung", "Jack Canfield, Mark Victor Hansen & Les Hewitt", CAT_GROWTH, "Loại bỏ việc phân tán và tập trung vào điểm mạnh cốt lõi tạo ra bước nhảy vọt thu nhập."),
    "su-thi-odyssey": ("Sử Thi Odyssey", "Homer", CAT_SOUL, "Bản anh hùng ca về trí tuệ, lòng kiên nhẫn và khát vọng trở về mái ấm vượt qua muôn trùng thử thách."),
    "t-and-g": ("Tư Duy & Tăng Trưởng (T&G)", "Tủ Sách Tinh Hoa", CAT_GROWTH, "Kết hợp tư duy chiến lược và kỷ luật thực thi mỗi ngày để tăng trưởng sự nghiệp bền vững."),
    "tam-ly-hoc-thanh-cong": ("Tâm Lý Học Thành Công (Mindset)", "Carol S. Dweck", CAT_MINDSET, "Tư duy phát triển (Growth Mindset) tin rằng năng lực có thể rèn luyện, biến thất bại thành bàn đạp."),
    "than-khuc-la-divina-commedia": ("Thần Khúc (La Divina Commedia)", "Dante Alighieri", CAT_SOUL, "Hành trình biểu tượng của linh hồn vượt qua thử thách khổ đau để hướng tới ánh sáng chân thiện mỹ."),
    "than-mat-coi-nguon-cua-hanh-phuc": ("Thân Mật — Cội Nguồn Của Hạnh Phúc", "Osho", CAT_SOUL, "Chỉ khi dám sống chân thật và buông bỏ mặt nạ phòng vệ, con người mới chạm tới sự gắn kết sâu sắc."),
    "thay-thai-do-doi-cuoc-doi": ("Thay Thái Độ Đổi Cuộc Đời", "Keith D. Harrell", CAT_GROWTH, "10 bước chuyển đổi thái độ giúp bạn kiểm soát phản ứng tích cực trong công việc và cuộc sống."),
    "thay-doi-de-thanh-cong": ("Thay Đổi Để Thành Công", "Dale Carnegie", CAT_GROWTH, "Chủ động đổi mới kỹ năng, thích ứng linh hoạt và dẫn dắt sự thay đổi thay vì chờ bị thay thế."),
    "the-art-of-self-parenting": ("Nghệ Thuật Tự Nuôi Dưỡng Tâm Hồn", "Tủ Sách Tinh Hoa", CAT_SOUL, "Học cách tự vỗ về, đặt ranh giới lành mạnh và chữa lành đứa trẻ bên trong chính mình."),
    "the-grit-formula": ("Công Thức Bền Chí (The Grit Formula)", "Tủ Sách Tinh Hoa", CAT_GROWTH, "Xây dựng sức bền tinh thần qua mục tiêu rõ ràng, rèn luyện có chủ đích và niềm tin tiến bộ."),
    "the-personal-legend": ("Huyền Thoại Cá Nhân", "Tủ Sách Tinh Hoa", CAT_SOUL, "Lắng nghe tiếng gọi sâu thẳm của trái tim và can đảm bước đi trên con đường sứ mệnh riêng."),
    "the-principles-playbook": ("Cẩm Nang Các Nguyên Tắc Cốt Lõi", "Ray Dalio (tóm lược)", CAT_BIZ, "Hệ thống hóa nguyên tắc sống và làm việc minh bạch để ra quyết định dựa trên sự thật khách quan."),
    "the-small-big-tuyet-chieu-thuyet-phuc-ha-guc-khach-hang": ("The Small Big — Tuyệt Chiêu Nhỏ Tạo Ảnh Hưởng Lớn", "Robert B. Cialdini & cộng sự", CAT_SALES, "Những điều chỉnh cực nhỏ trong cách đặt câu hỏi và trình bày thông điệp tạo bước nhảy vọt tỷ lệ chốt đơn."),
    "thien-nga-den": ("Thiên Nga Đen (The Black Swan)", "Nassim Nicholas Taleb", CAT_MINDSET, "Những biến cố hiếm gặp bất ngờ định hình lịch sử; hãy chuẩn bị trước rủi ro đuôi thay vì quá tự tin dự báo."),
    "thiet-ke-giai-phap-gia-tri-alexander-osterwalder-yves-pignuer-greg-bernarda-alan-smith": ("Thiết Kế Giải Pháp Giá Trị", "Alexander Osterwalder & cộng sự", CAT_BIZ, "Khớp nối hoàn hảo sản phẩm của bạn với nỗi đau và mong muốn thực sự của khách hàng."),
    "thoi-quen-thu-8": ("Thói Quen Thứ 8", "Stephen R. Covey", CAT_GROWTH, "Tìm thấy tiếng nói sứ mệnh cá nhân và truyền cảm hứng để người khác tìm thấy tiếng nói của chính họ."),
    "thuat-quan-ly-thoi-gian": ("Thuật Quản Lý Thời Gian", "Brian Tracy", CAT_GROWTH, "Ăn con ếch khó nhất vào đầu ngày và áp dụng ma trận ưu tiên để nhân đôi hiệu suất làm việc."),
    "thuc-tinh-muc-dich-song-eckhart-tolle": ("Thức Tỉnh Mục Đích Sống (A New Earth)", "Eckhart Tolle", CAT_SOUL, "Nhận diện bản ngã ảo tưởng để mở ra mục đích sống tỉnh thức, sáng tạo và phụng sự."),
    "thuat-lanh-dao-tu-vi-tu-si-ban-chiec-ferrari": ("Thuật Lãnh Đạo Từ Vị Tu Sĩ Bán Chiếc Ferrari", "Robin Sharma", CAT_BIZ, "8 nghi thức giúp nhà lãnh đạo truyền cảm hứng, giữ liêm chính và xây dựng đội ngũ xuất chúng."),
    "thai-do-quyet-dinh-thanh-cong": ("Thái Độ Quyết Định Thành Công", "Wayne Cordeiro", CAT_GROWTH, "Thái độ là lựa chọn mỗi ngày; giữ tâm thế biết ơn và cầu tiến giúp vượt qua mọi hoàn cảnh."),
    "thu-gui-steve-jobs": ("Thư Gửi Steve Jobs", "Mark Milian", CAT_BIZ, "Những câu chuyện chân thực từ cộng đồng về di sản sáng tạo, sự cầu toàn và ảnh hưởng của Steve Jobs."),
    "the-gioi-moi-tuoi-dep": ("Thế Giới Mới Tươi Đẹp", "Aldous Huxley", CAT_SOUL, "Lời cảnh tỉnh sâu sắc về một xã hội đánh đổi tự do, nghệ thuật và chiều sâu tâm hồn lấy tiện nghi vật chất."),
    "the-gioi-phang": ("Thế Giới Phẳng", "Thomas L. Friedman", CAT_BIZ, "Toàn cầu hóa và internet xóa nhòa biên giới địa lý, mở ra sân chơi bình đẳng cho người biết học nhanh."),
    "tieu-su-steve-jobs": ("Tiểu Sử Steve Jobs", "Walter Isaacson", CAT_BIZ, "Bài học về niềm đam mê hoàn mỹ, giao thoa công nghệ với nghệ thuật và tư duy đột phá khác biệt."),
    "tin-toi-di-toi-dang-noi-doi-day": ("Tin Tôi Đi, Tôi Đang Nói Dối Đấy!", "Ryan Holiday", CAT_SALES, "Hiểu cách truyền thông hiện đại vận hành và thao túng dư luận để làm marketing trung thực và tỉnh táo."),
    "toi-tai-gioi-ban-cung-the": ("Tôi Tài Giỏi, Bạn Cũng Thế!", "Adam Khoo", CAT_GROWTH, "Mọi người đều có tiềm năng não bộ phi thường khi làm chủ sơ đồ tư duy, trí nhớ và mục tiêu rõ ràng."),
    "tram-nam-co-don": ("Trăm Năm Cô Đơn", "Gabriel García Márquez", CAT_SOUL, "Kiệt tác văn chương về ký ức, định mệnh gia tộc và khát vọng thoát khỏi sự cô đơn hiện sinh."),
    "tri-tue-dam-dong-vi-sao-da-so-thong-minh-hon-thieu-so": ("Trí Tuệ Đám Đông", "James Surowiecki", CAT_MINDSET, "Tập hợp phán đoán độc lập và đa dạng của một tập thể thường chính xác hơn một chuyên gia đơn lẻ."),
    "tri-tue-xuc-cam": ("Trí Tuệ Xúc Cảm (EQ)", "Daniel Goleman", CAT_MINDSET, "EQ quyết định tới 80% thành công bền vững qua tự nhận thức, kiểm soát cảm xúc và thấu cảm xã hội."),
    "tri-tue-xuc-cam-2": ("Trí Tuệ Xúc Cảm (Bản Đầy Đủ)", "Daniel Goleman", CAT_MINDSET, "Làm chủ cảm xúc bản thân và đọc hiểu cảm xúc người khác là chìa khóa hạnh phúc và lãnh đạo."),
    "triet-ly-cuoc-doi": ("Triết Lý Cuộc Đời", "Jim Rohn", CAT_GROWTH, "Đừng ước mọi thứ dễ dàng hơn, hãy rèn luyện để bản thân trở nên giỏi giang và khôn ngoan hơn."),
    "trong-chop-mat": ("Trong Chớp Mắt (Blink)", "Malcolm Gladwell", CAT_MINDSET, "Sức mạnh của trực giác mỏng (Thin-slicing) được tôi luyện từ kinh nghiệm sâu sắc và nhận biết khi nào trực giác sai."),
    "truyen-ngan-dac-sac-cua-tac-gia-duoc-giai-thuong-nobel": ("Tuyển Tập Truyện Ngắn Tác Giả Đoạt Giải Nobel", "Nhiều tác giả", CAT_SOUL, "Tinh hoa văn học nhân loại phản chiếu chiều sâu thân phận, lương tri và vẻ đẹp tâm hồn con người."),
    "truong-ca-achilles": ("Trường Ca Achilles", "Madeline Miller", CAT_SOUL, "Câu chuyện cảm động về tình bạn, danh dự và sự lựa chọn giữa vinh quang ngắn ngủi hay bình yên."),
    "trai-suc-vat": ("Trại Súc Vật", "George Orwell", CAT_SOUL, "Ngụ ngôn chính trị sắc bén về quyền lực, tuyên truyền và trách nhiệm giữ gìn tư duy độc lập."),
    "tro-ve-khong": ("Trở Về Không (Zero Limits)", "Joe Vitale", CAT_SOUL, "Thực hành phương pháp Ho'oponopono — Xin lỗi, Tha thứ, Cảm ơn, Thương lắm — để thanh tẩy nội tâm."),
    "tu-duy-nguoc-dich-chuyen-the-gioi": ("Tư Duy Ngược Dịch Chuyển Thế Giới (Originals)", "Adam Grant", CAT_MINDSET, "Những người tạo ra đột phá không liều lĩnh mù quáng mà biết chọn lọc ý tưởng táo bạo và quản trị rủi ro."),
    "tu-duy-nhanh-va-cham-2": ("Tư Duy Nhanh Và Chậm (Bản 2)", "Daniel Kahneman", CAT_MINDSET, "Phân biệt Hệ thống 1 trực giác nhanh và Hệ thống 2 suy luận chậm để giảm bẫy thiên kiến nhận thức."),
    "tu-tot-den-vi-dai": ("Từ Tốt Đến Vĩ Đại (Good to Great)", "Jim Collins", CAT_BIZ, "Lãnh đạo cấp độ 5, chọn đúng người lên xe và Khái niệm Con Nhím đưa doanh nghiệp bứt phá vĩ đại."),
    "tuan-lam-viec-4-gio": ("Tuần Làm Việc 4 Giờ", "Timothy Ferriss", CAT_GROWTH, "Áp dụng công thức DEAL — Định nghĩa, Loại bỏ, Tự động hóa, Giải phóng — để làm chủ thời gian và thu nhập."),
    "ty-phu-ban-giay": ("Tỷ Phú Bán Giày (Delivering Happiness)", "Tony Hsieh", CAT_BIZ, "Văn hóa doanh nghiệp tử tế và dịch vụ khách hàng WOW là động cơ tạo nên đế chế tỷ đô Zappos."),
    "tam-ly-hoc-giai-ma-hanh-vi": ("Tâm Lý Học Về Tiền (Giải Mã Hành Vi)", "Morgan Housel", CAT_MINDSET, "Thành công tài chính phụ thuộc vào hành vi bình tĩnh, tính khiêm nhường và sức mạnh của thời gian hơn là IQ."),
    "tinh-lang": ("Tĩnh Lặng", "Thích Nhất Hạnh", CAT_SOUL, "Tắt bớt tiếng ồn bên ngoài để lắng nghe tiếng gọi sâu lắng của bình yên và sự sáng suốt bên trong."),
    "tu-duy-tich-cuc-thay-doi-cuoc-song": ("Tư Duy Tích Cực Thay Đổi Cuộc Sống", "Trần Đình Hoành", CAT_GROWTH, "Sức mạnh của thái độ lạc quan chủ động và lòng nhân ái trong việc chuyển hóa hoàn cảnh."),
    "tu-duy-tich-cuc-tao-thanh-cong": ("Tư Duy Tích Cực Tạo Thành Công", "Napoleon Hill", CAT_GROWTH, "Thái độ tinh thần tích cực (PMA) là thỏi nam châm thu hút cơ hội, sức khỏe và thành công."),
    "tu-duy-tich-cuc-ban-chinh-la-nhung-gi-ban-nghi": ("Tư Duy Tích Cực — Bạn Chính Là Những Gì Bạn Nghĩ!", "Trish Summerfield & cộng sự", CAT_MINDSET, "Mỗi suy nghĩ là một hạt giống; chăm sóc tâm trí bằng suy nghĩ lành mạnh sẽ gặt hái bình an."),
    "tu-duy-vuot-gioi-han": ("Tư Duy Vượt Giới Hạn", "Andy Andrews", CAT_GROWTH, "Vượt qua lối mòn an toàn bằng 7 quyết định bản lĩnh để kiến tạo cuộc đời đáng sống."),
    "tat-ca-deu-la-chuyen-nho": ("Tất Cả Đều Là Chuyện Nhỏ", "Richard Carlson", CAT_SOUL, "Đừng tiêu hao bình yên vào những phiền toái vặt vãnh; hãy sống bao dung, chậm lại và biết ơn."),
    "toi-ac-va-trung-phat": ("Tội Ác Và Trừng Phạt", "Fyodor Dostoevsky", CAT_SOUL, "Khám phá chiều sâu lương tâm con người, sự dằn vặt tội lỗi và con đường chuộc lỗi qua tình thương."),
    "tu-huyet-cam-xuc": ("Tử Huyệt Cảm Xúc", "Roy Garn", CAT_SALES, "Chạm đúng 4 tử huyệt — Bản thân, Tiền bạc, Tình yêu, Danh vọng — để thuyết phục mọi đối tượng."),
    "tu-thu-cua-ong-bo-tuyet-voi-nhat-the-gioi": ("Tự Thú Của Ông Bố Tuyệt Vời Nhất Thế Giới", "Dave Engledow", CAT_SOUL, "Góc nhìn hài hước, ấm áp về hành trình làm cha và những khoảnh khắc gia đình vô giá."),
    "tu-truyen-benjamin-franklin": ("Tự Truyện Benjamin Franklin", "Benjamin Franklin", CAT_GROWTH, "13 đức tính rèn luyện mỗi tuần và tinh thần tự học không ngừng của nhà lập quốc kiệt xuất."),
    "vi-dai-do-lua-chon": ("Vĩ Đại Do Lựa Chọn (Great by Choice)", "Jim Collins & Morten T. Hansen", CAT_BIZ, "Doanh nghiệp trường tồn trong hỗn loạn nhờ Kỷ luật cuồng nhiệt, Sáng tạo thực nghiệm và Hoang tưởng hữu ích."),
    "vi-giam-doc-mot-phut": ("Vị Giám Đốc Một Phút", "Ken Blanchard & Spencer Johnson", CAT_BIZ, "Đặt mục tiêu một phút, khen ngợi một phút đúng lúc và khiển trách một phút chân thành để quản trị hiệu quả."),
    "vuot-bay-cam-xuc": ("Vượt Bẫy Cảm Xúc (Emotional Agility)", "Susan David", CAT_MINDSET, "Không kìm nén cũng không bị cảm xúc cuốn trôi; gọi tên cảm xúc và hành động theo giá trị cốt lõi."),
    "vuot-qua-ban-nga": ("Vượt Qua Bản Ngã (Ego Is the Enemy)", "Ryan Holiday", CAT_MINDSET, "Cái tôi phình to phá hỏng học hỏi, thành công và phục hồi sau thất bại; hãy giữ tâm thế học trò khiêm cung."),
    "vi-tu-si-ban-chiec-ferrari": ("Vị Tu Sĩ Bán Chiếc Ferrari", "Robin Sharma", CAT_SOUL, "Cân bằng thành tựu bên ngoài với sự giàu có nội tâm qua 7 đức tính sống tỉnh thức mỗi ngày."),
    "xay-dung-de-truong-ton": ("Xây Dựng Để Trường Tồn (Built to Last)", "Jim Collins & Jerry I. Porras", CAT_BIZ, "Các công ty vĩ đại giữ vững hệ giá trị cốt lõi bất biến đồng thời không ngừng đổi mới chiến lược tiến hóa."),
    "ong-gia-va-bien-ca": ("Ông Già Và Biển Cả", "Ernest Hemingway", CAT_SOUL, "Con người có thể bị hủy diệt nhưng không thể bị đánh bại khi giữ trọn khí phách kiên cường."),
    "dieu-khien-tam-ly-hoc": ("Điều Khiển Tâm Lý Học (Psycho-Cybernetics)", "Maxwell Maltz", CAT_MINDSET, "Hình ảnh bản thân bên trong giới hạn mọi kết quả bên ngoài; nâng cấp tự tin để giải phóng năng lực."),
    "dieu-nho-nhat-tao-nen-so-phan": ("Điều Nhỏ Nhặt Tạo Nên Số Phận (The Traveler's Gift)", "Andy Andrews", CAT_GROWTH, "7 quyết định thay đổi vận mệnh bắt đầu từ tinh thần chịu trách nhiệm, hành động ngay và lòng biết ơn."),
    "dieu-y-nghia-nhat-trong-tung-khoanh-khac-cuoc-doi": ("Điều Ý Nghĩa Nhất Trong Từng Khoảnh Khắc Cuộc Đời", "Gary Keller & Jay Papasan", CAT_GROWTH, "Tập trung vào 'Điều Duy Nhất' tạo ra tác động dây chuyền lớn nhất thay vì làm nhiều việc cùng lúc."),
    "diem-bung-phat": ("Điểm Bùng Phát (The Tipping Point)", "Malcolm Gladwell", CAT_BIZ, "Quy luật của số ít người kết nối, yếu tố kết dính và bối cảnh giúp một ý tưởng lan truyền bùng nổ."),
    "dan-ong-den-tu-sao-hoa-dan-ba-den-tu-sao-kim": ("Đàn Ông Đến Từ Sao Hỏa, Đàn Bà Đến Từ Sao Kim", "John Gray", CAT_COMM, "Thấu hiểu khác biệt tâm lý tự nhiên giữa hai giới giúp giao tiếp yêu thương, giảm xung đột hôn nhân."),
    "danh-thuc-nguon-nang-luc-vo-han": ("Đánh Thức Nguồn Năng Lực Vô Hạn", "Anthony Robbins", CAT_GROWTH, "Làm chủ trạng thái cơ thể, niềm tin và mô phỏng chiến lược từ người xuất sắc để tạo đột phá."),
    "duong-may-tren-dat-hoa": ("Đường Mây Trên Đất Hoa", "Hòa Thượng Hư Vân", CAT_SOUL, "Tấm gương tu hành kiên định vượt qua mọi gian khổ bằng tâm đại bi và ý chí bất thoái."),
    "duong-xua-may-trang": ("Đường Xưa Mây Trắng", "Thích Nhất Hạnh", CAT_SOUL, "Cuộc đời Đức Phật được kể lại giản dị, sâu lắng, soi sáng con đường hiểu và thương."),
    "duong-den-thanh-cong": ("Đường Đến Thành Công", "Napoleon Hill", CAT_GROWTH, "Nguyên tắc 17 bước thực hành giúp biến tư duy tích cực và kỷ luật cá nhân thành kết quả bền vững."),
    "duoc-hoc": ("Được Học (Educated)", "Tara Westover", CAT_SOUL, "Hành trình phi thường vượt qua xuất phát điểm khắc nghiệt nhờ khát vọng tri thức và sự tự do trí tuệ."),
    "dac-nhan-tam": ("Đắc Nhân Tâm", "Dale Carnegie", CAT_COMM, "Không chỉ trích oán trách, chân thành khen ngợi và đặt mình vào vị trí người khác để thu phục lòng người."),
    "de-tro-thanh-nguoi-ban-hang-xuat-sac": ("Để Trở Thành Người Bán Hàng Xuất Sắc", "Jeffrey J. Fox", CAT_SALES, "Bán hàng đỉnh cao bắt đầu từ chuẩn bị kỹ lưỡng, chăm sóc khách hàng như đối tác dài hạn và giữ chữ tín."),
    "dong-tien-hanh-phuc": ("Đồng Tiền Hạnh Phúc (Happy Money)", "Ken Honda", CAT_SOUL, "Chuyển hóa cảm xúc lo âu về tiền bạc thành lòng biết ơn Arigato khi nhận và trao gửi tiền."),
    "dong-luc-3-0": ("Động Lực 3.0 (Drive)", "Daniel H. Pink", CAT_MINDSET, "Động lực bền vững nhất không đến từ thưởng phạt vật chất mà từ Tự chủ, Tinh thông và Mục đích."),
    "doi-ngan-dung-ngu-dai": ("Đời Ngắn Đừng Ngủ Dài", "Robin Sharma", CAT_GROWTH, "101 bài học ngắn gọn đánh thức tinh thần sống trọn vẹn, cống hiến và không lãng phí thời gian."),
    "doi-thay-doi-khi-chung-ta-thay-doi-tap-1": ("Đời Thay Đổi Khi Chúng Ta Thay Đổi — Tập 1", "Andrew Matthews", CAT_SOUL, "Cuộc sống không tự nhiên thay đổi cho tới khi ta thay đổi thái độ nhìn nhận và cách hành xử."),
    "doi-thay-doi-khi-chung-ta-thay-doi-tap-1-2": ("Đời Thay Đổi Khi Chúng Ta Thay Đổi — Tập 1 (Bản 2)", "Andrew Matthews", CAT_SOUL, "Hạnh phúc là sự lựa chọn thái độ lạc quan, biết tha thứ và tập trung vào điều mình kiểm soát được."),
    "doi-thay-doi-khi-chung-ta-thay-doi-tap-2": ("Đời Thay Đổi Khi Chúng Ta Thay Đổi — Tập 2", "Andrew Matthews", CAT_SOUL, "Kết bạn với chính mình, vượt qua nỗi sợ bị đánh giá và tận hưởng niềm vui lao động mỗi ngày."),
    "doi-thay-doi-khi-chung-ta-thay-doi-tap-3": ("Đời Thay Đổi Khi Chúng Ta Thay Đổi — Tập 3", "Andrew Matthews", CAT_SOUL, "Thành công là hành trình học hỏi từ vấp ngã bằng tinh thần hài hước và trái tim rộng mở."),
    "doi-thay-doi-khi-chung-ta-thay-doi-tap-4": ("Đời Thay Đổi Khi Chúng Ta Thay Đổi — Tập 4", "Andrew Matthews", CAT_SOUL, "Làm chủ cảm xúc và thiết lập mục tiêu rõ ràng giúp cuộc sống nhẹ nhàng mà hiệu quả hơn."),
    "doi-thay-doi-khi-chung-ta-thay-doi-tap-5": ("Đời Thay Đổi Khi Chúng Ta Thay Đổi — Tập 5", "Andrew Matthews", CAT_SOUL, "Nghịch cảnh là người thầy nghiêm khắc nhất giúp ta trưởng thành và trân quý những gì đang có."),
    "doi-thay-doi-khi-chung-ta-thay-doi-tap-5-2": ("Đời Thay Đổi Khi Chúng Ta Thay Đổi — Tập 5 (Bản 2)", "Andrew Matthews", CAT_SOUL, "Giữ tâm thế tích cực và hành động từng bước nhỏ sẽ dần xoay chuyển những tình huống khó khăn nhất."),
    "doi-thay-doi-khi-chung-ta-thay-doi-tap-6": ("Đời Thay Đổi Khi Chúng Ta Thay Đổi — Tập 6", "Andrew Matthews", CAT_SOUL, "Biến khó khăn thành chất liệu trưởng thành và tìm thấy niềm vui giản dị trong từng ngày sống."),
    "doi-thay-doi-khi-chung-ta-thay-doi-tap-6-2": ("Đời Thay Đổi Khi Chúng Ta Thay Đổi — Tập 6 (Bản 2)", "Andrew Matthews", CAT_SOUL, "Sống hết mình, giữ lòng biết ơn và đừng ngừng học hỏi dù ở bất kỳ độ tuổi nào."),
    "dung-bao-gio-di-an-mot-minh": ("Đừng Bao Giờ Đi Ăn Một Mình", "Keith Ferrazzi", CAT_COMM, "Xây dựng mạng lưới quan hệ chân thành bằng cách hào phóng giúp đỡ người khác trước khi cần nhờ vả."),
    "dung-lam-viec-cham-chi-hay-lam-viec-thong-minh": ("Đừng Làm Việc Chăm Chỉ, Hãy Làm Việc Thông Minh", "Tony Schwartz & Jean Gomes", CAT_GROWTH, "Quản trị năng lượng thể chất, cảm xúc, tinh thần và tập trung vào việc giá trị cao thay vì cày cuốc kiệt sức."),
}


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip()


def build_curated_card(title: str, author: str, category: str, core: str) -> Dict[str, Any]:
    summary_lines = [
        core,
        f"Tác phẩm '{title}' của {author} mang đến hệ thống tư duy và bài học thực hành sâu sắc thuộc nhóm {category}.",
        "Bạn có thể đọc ngay Ấn bản Sách Lật 3D hoặc chuyển sang Chế độ xem Drive chuẩn để xem toàn văn file PDF gốc.",
    ]
    key_points = [
        f"Tư tưởng trung tâm: {core}",
        f"Góc nhìn chuyên sâu thuộc lĩnh vực {category} được {author} đúc kết qua trải nghiệm thực tế.",
        "Nhận diện những thói quen và lối mòn cũ đang kìm hãm bước tiến của bản thân hoặc đội ngũ.",
        "Thiết lập nguyên tắc hành động rõ ràng, nhất quán và đo lường được kết quả từng tuần.",
        "Kết hợp giữa tư duy hệ thống và thực hành kỷ luật để chuyển hóa tri thức thành giá trị thật.",
    ]
    action_steps = [
        f"Mở Sách Lật 3D hoặc Chế độ xem Drive chuẩn để đọc lướt mục lục và chọn 1 chương tâm đắc nhất trong '{title}'.",
        "Ghi chú lại 1 nguyên lý cốt lõi nhất từ cuốn sách và thử áp dụng ngay vào công việc hoặc giao tiếp hôm nay.",
        "Đánh dấu trạng thái 'Đang nghe' hoặc '❤️ Tâm đắc' để quay lại ôn tập định kỳ trên Tủ Sách Tinh Hoa.",
    ]
    script = (
        f"Chào mừng bạn đến với Tủ Sách Tinh Hoa Phạm Hoàng. Hôm nay chúng ta cùng khám phá cuốn sách "
        f"{title} của tác giả {author}, thuộc chuyên mục {category}. "
        f"Thông điệp cốt lõi mà tác phẩm gửi gắm rất rõ ràng: {core} "
        f"Trong nhịp sống hối hả hiện nay, nhiều người thường bị cuốn theo thói quen cũ mà quên dừng lại kiểm chứng hiệu quả. "
        f"Cuốn sách gợi mở cho chúng ta cách nhìn thấu đáo hơn vào bản chất vấn đề, tách biệt giữa điều quan trọng thực sự "
        f"với những xao nhãng vụn vặt, từ đó thiết kế những bước hành động cụ thể, nhẹ nhàng nhưng bền bỉ mỗi ngày. "
        f"Ngay sau khi nghe bản dẫn đọc này, bạn hãy mở khung đọc sách trên màn hình để khám phá toàn văn ấn phẩm gốc, "
        f"và chọn cho mình một hành động nhỏ có thể thực hiện ngay trong ngày hôm nay. "
        f"Cảm ơn bạn đã lắng nghe tại Tủ Sách Tinh Hoa Phạm Hoàng."
    )
    return {
        "core_message": nfc(core),
        "three_line_summary": [nfc(x) for x in summary_lines],
        "key_points": [nfc(x) for x in key_points],
        "action_steps": [nfc(x) for x in action_steps],
        "audio_script": nfc(script),
    }


def main() -> None:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    raw_data = json.loads(RAW_JSON_PATH.read_text(encoding="utf-8"))
    raw_books: List[Dict[str, Any]] = raw_data.get("books", [])

    prev_by_slug: Dict[str, Dict[str, Any]] = {}
    if LIBRARY_JSON_PATH.exists():
        prev_data = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8"))
        for b in prev_data.get("books", []):
            if b.get("slug"):
                prev_by_slug[b["slug"]] = b

    # 5 cuốn đã có Thẻ tri thức chuyên sâu từ đầu -> giữ trọn nội dung tinh hoa của 5 cuốn này
    preserve_slugs = {
        "tu-duy-nhanh-va-cham",
        "danh-thuc-con-nguoi-phi-thuong-trong-ban",
        "ke-hoach-bi-ngo",
        "thoi-mien-bang-ngon-tu",
        "di-tim-le-song",
    }

    final_books: List[Dict[str, Any]] = []
    for idx, raw in enumerate(raw_books, start=1):
        slug = raw["slug"]
        prev = prev_by_slug.get(slug, {})
        merged: Dict[str, Any] = {**prev, **raw}
        merged["order"] = idx

        mp3_path = AUDIO_DIR / f"{slug}.mp3"
        has_mp3 = mp3_path.exists() and mp3_path.stat().st_size > 1024
        merged["audio_file"] = f"audio/{slug}.mp3"
        merged["has_audio"] = has_mp3
        if has_mp3:
            merged["audio_size_kb"] = round(mp3_path.stat().st_size / 1024, 1)

        if slug in preserve_slugs and prev.get("knowledge_card"):
            card = prev["knowledge_card"]
            # Sửa chính tả tác giả Daniel Kahneman nếu raw file ghi nhầm Kehlmann
            if slug == "tu-duy-nhanh-va-cham":
                merged["author"] = "Daniel Kahneman"
                merged["title"] = "Tư duy nhanh và chậm"
            else:
                merged["title"] = prev.get("title") or merged["title"]
                merged["author"] = prev.get("author") or merged["author"]
            merged["category"] = prev.get("category") or merged.get("category", CAT_MINDSET)
            merged["tags"] = prev.get("tags") or ["Tủ Sách Tinh Hoa", merged["category"].split("&")[0].strip()]
            merged["core_message"] = card.get("core_message", "")
            merged["summary_short"] = " ".join(card.get("three_line_summary", []))
            merged["key_points"] = card.get("key_pillars", [])
            merged["action_steps"] = card.get("immediate_actions", [])
            merged["audio_script"] = card.get("audio_script", "")
            merged["knowledge_card"] = card
            merged["ai_generated"] = True
        elif slug in CURATED_CATALOG:
            c_title, c_author, c_cat, c_core = CURATED_CATALOG[slug]
            merged["title"] = nfc(c_title)
            merged["author"] = nfc(c_author)
            merged["category"] = nfc(c_cat)
            merged["tags"] = [c_cat.split("&")[0].strip(), c_author.split("&")[0].strip()[:24], "Sách Tinh Hoa"]
            c_card = build_curated_card(merged["title"], merged["author"], merged["category"], c_core)
            merged["core_message"] = c_card["core_message"]
            merged["summary_short"] = " ".join(c_card["three_line_summary"])
            merged["key_points"] = c_card["key_points"]
            merged["action_steps"] = c_card["action_steps"]
            merged["audio_script"] = c_card["audio_script"]
            merged["knowledge_card"] = {
                "core_message": c_card["core_message"],
                "three_line_summary": c_card["three_line_summary"],
                "key_pillars": c_card["key_points"],
                "immediate_actions": c_card["action_steps"],
                "audio_script": c_card["audio_script"],
            }
            merged["ai_generated"] = True
        else:
            # Dự phòng nếu có file mới chưa nằm trong danh mục
            from ai_orchestrator import apply_fallback_item
            apply_fallback_item(merged, cfg["categories"])
            merged["ai_generated"] = True

        final_books.append(merged)

    final_books.sort(key=lambda b: b["title"].lower())
    for i, b in enumerate(final_books, start=1):
        b["order"] = i

    payload = {
        "project_name": cfg.get("project_name", "Tủ Sách Tinh Hoa - Phạm Hoàng"),
        "drive_folder_name": cfg.get("drive_folder_name", "Sách quý PTBT_THAY TUAN TU TE TU TAM"),
        "categories": cfg["categories"],
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total_books": len(final_books),
        "books": final_books,
    }
    LIBRARY_JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Thống kê theo 6 nhóm chủ đề
    counts: Dict[str, int] = {c: 0 for c in cfg["categories"]}
    missing_authors = 0
    for b in final_books:
        counts[b["category"]] = counts.get(b["category"], 0) + 1
        if b["author"] == "Đang cập nhật":
            missing_authors += 1

    print(f"[OK] Đã biên tập hoàn chỉnh {len(final_books)} cuốn sách vào {LIBRARY_JSON_PATH}")
    for c, n in counts.items():
        print(f"  - {c}: {n} cuốn")
    print(f"[CHECK] Số sách còn thiếu tác giả: {missing_authors}")


if __name__ == "__main__":
    main()
