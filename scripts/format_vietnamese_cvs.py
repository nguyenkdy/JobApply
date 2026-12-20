"""Render cleanly structured, natural-Vietnamese CV PDFs in output/pdf preserving 100% of source professional facts."""

from pathlib import Path
import sys
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
PDF_DEMO_LIB = ROOT / ".tools" / "pdf-demo"
if PDF_DEMO_LIB.exists() and str(PDF_DEMO_LIB) not in sys.path:
    sys.path.insert(0, str(PDF_DEMO_LIB))

PDF_OUT = ROOT / "output" / "pdf"


CV_SPECS = [
    {
        "filename": "heldout-vi-accountant-cv158.pdf",
        "cv_id": "158",
        "full_name": "Trần Thu Phương",
        "headline": "Chuyên viên Kế toán Tổng hợp & Báo cáo Tài chính",
        "contact": "Email: thuphuong.acc@example.vn  |  Điện thoại: 0918 672 304  |  Địa chỉ: Quận 3, TP. Hồ Chí Minh",
        "summary": (
            "Chuyên viên kế toán với hơn 7 năm kinh nghiệm thực chiến trong kế toán tổng hợp, quản lý tài sản cố định, "
            "công nợ phải trả (Accounts Payable), kê khai thuế doanh nghiệp và kiểm soát hàng tồn kho tại các tập đoàn đa ngành. "
            "Thành thạo lập bút toán nhật ký, đối chiếu sổ cái và bảng cân đối kế toán cuối kỳ trên các hệ thống ERP lớn "
            "(SAP, JD Edwards, AS400, CAMS) với độ chính xác và tuân thủ cao."
        ),
        "skills": [
            ("Nghiệp vụ Kế toán & Tài chính", "Sổ cái tổng hợp (General Ledger), Bút toán nhật ký (Journal Entries), Trích trước chi phí (Accruals), Đối chiếu ngân hàng & Bảng cân đối kế toán (Bank & Account Reconciliation), Báo cáo tài chính"),
            ("Thuế, Công nợ & Tài sản", "Kế toán công nợ phải trả (Accounts Payable), Tài sản cố định (Fixed Assets & CIP), Kê khai & Quyết toán thuế doanh thu / thuế sử dụng (Sales & Use Tax), Kiểm toán chứng từ nội bộ"),
            ("Phần mềm ERP & Công cụ", "SAP, JD Edwards (JDE), IBM AS400, CAMS, Microsoft Office Suite (Excel nâng cao, Pivot Table), Kiểm soát ngân sách & Kiểm soát hàng tồn kho (Inventory Control)"),
        ],
        "experience": [
            {
                "role": "Chuyên viên Kế toán (Accountant)",
                "company": "The Southern Company — Albany, GA",
                "period": "01/2013 – 02/2014",
                "bullets": [
                    "Phê duyệt, thiết lập mã dự án đầu tư xây dựng cơ bản (CIP) trên hệ thống JD Edwards (JDE) và ghi nhận toàn bộ tài sản cố định mới vào JDE và CAMS sau khi nghiệm thu.",
                    "Theo dõi tiến độ giải ngân để đảm bảo tuân thủ ngân sách; phối hợp trực tiếp với các trưởng bộ phận rà soát chi phí vận hành và phổ biến chính sách tài chính hàng tháng.",
                    "Thực hiện kiểm toán định kỳ chứng từ thẻ mua hàng doanh nghiệp VISA, kiểm soát tính tuân thủ quy chế chi tiêu và hạch toán bút toán thuế sử dụng (Use Tax) cho các giao dịch mua ngoài.",
                    "Lập bút toán nhật ký, trích trước chi phí hàng tháng, đối chiếu bảng cân đối kế toán được phân công cho các pháp nhân (LLC, Cargill Inc., GP) và hoàn thiện hồ sơ báo cáo tuân thủ cơ quan nhà nước.",
                ],
            },
            {
                "role": "Kế toán Cơ sở Đào tạo (Campus Accountant)",
                "company": "Department of the Interior — Albuquerque, NM",
                "period": "06/2012 – 12/2012",
                "bullets": [
                    "Quản lý công nợ học viên, xử lý đa dạng phương thức thanh toán, theo dõi bảng cân đối thử theo tuổi nợ (Aged Trial Balance) và đối soát công nợ quá hạn.",
                    "Quản lý kho vật tư – giáo trình theo phương pháp Just-in-Time (JIT), thiết lập danh mục tài khoản và tồn kho cho chương trình đào tạo kỹ thuật mới.",
                    "Phụ trách kế toán công nợ phải trả (Accounts Payable): định khoản hóa đơn đầu vào, lập đơn đặt hàng (PO), xử lý chứng từ thanh toán, nộp tiền ngân hàng và khóa sổ cuối tháng.",
                ],
            },
            {
                "role": "Chuyên viên Kế toán Tổng hợp & Thuế (Staff Accountant)",
                "company": "Macquarie Group — San Diego, CA",
                "period": "12/2010 – 05/2012",
                "bullets": [
                    "Xây dựng và vận hành quy trình thu thập, kê khai báo cáo thuế doanh thu và thuế sử dụng hàng tháng tại 3 khu vực (KS, MO, OK); lập tờ khai điều chỉnh và làm việc trực tiếp với đoàn kiểm toán thuế.",
                    "Quản lý kế toán tài sản cố định cho mảng cho thuê thiết bị: lập bút toán nhật ký, giao dịch nội bộ liên công ty, tính khấu hao, ước tính dự phòng bảo hành, đối chiếu tài khoản và khóa sổ cuối tháng/năm.",
                ],
            },
            {
                "role": "Chuyên viên Tài chính – Công nợ Cao cấp (Senior Finance Associate)",
                "company": "Department of the Interior — Boise, ID",
                "period": "10/2008 – 11/2010",
                "bullets": [
                    "Xử lý hóa đơn và đối chiếu sao kê công nợ hàng tháng cho nhà cung cấp trong nước và quốc tế, bao gồm theo dõi biến động tỷ giá ngoại tệ và kiểm soát chứng từ thanh toán tồn đọng.",
                    "Đối chiếu chi phí sửa chữa, bảo hành và hàng hoàn trả so với định mức phê duyệt; lập bút toán điều chỉnh và tham gia chuyển đổi phương thức thanh toán nhà cung cấp từ séc giấy sang chuyển khoản điện tử ACH.",
                ],
            },
            {
                "role": "Kế toán Viên Hệ thống Bán lẻ (Staff Accountant)",
                "company": "Hệ thống Chuỗi 21 Cửa hàng Beauty First",
                "period": "06/2006 – 09/2008",
                "bullets": [
                    "Phụ trách toàn diện nghiệp vụ kế toán cho chuỗi 21 cửa hàng bán lẻ: giám sát quy trình kiểm kê tồn kho, phân tích chênh lệch vật tư và phối hợp kiểm toán định kỳ hàng năm.",
                    "Đối chiếu giá vốn hàng bán (COGS), tài khoản tiền gửi ngân hàng, tính toán và quyết toán thuế bán hàng cho toàn bộ các điểm kinh doanh vào cuối tháng và cuối năm tài chính.",
                ],
            },
        ],
        "projects": [],
        "education": [
            ("Cử nhân Quản trị Kinh doanh (BBA) — Chuyên ngành Kế toán", "Friends University (Wichita, KS)  |  Tốt nghiệp: 2009  |  GPA: 3.50 / 4.00"),
            ("Cử nhân Quản trị Kinh doanh", "Baker University (Wichita, KS)  |  GPA: 3.63 / 4.00"),
        ],
    },
    {
        "filename": "heldout-vi-data-analyst-cv192.pdf",
        "cv_id": "192",
        "full_name": "Nguyễn Minh Khôi",
        "headline": "Chuyên viên Phân tích Dữ liệu, Business Intelligence & Quản trị SQL Server",
        "contact": "Email: minhkhoi.data@example.vn  |  Điện thoại: 0903 458 219  |  Địa chỉ: Quận Hải Châu, Đà Nẵng",
        "summary": (
            "Thạc sĩ Hệ thống Thông tin Quản lý (chuyên sâu Business Intelligence) với hơn 5 năm kinh nghiệm làm việc ở vị trí "
            "Chuyên viên Phân tích Dữ liệu (Data Analyst), Kỹ sư Phát triển SQL và Quản trị Cơ sở dữ liệu (SQL DBA). "
            "Nắm vững hệ quản trị MS SQL Server, T-SQL, xây dựng kho dữ liệu & luồng tích hợp ETL bằng SSIS, cùng bộ công cụ "
            "phân tích – trực quan hóa dữ liệu chuyên sâu gồm SSRS, SSAS, Power BI, Tableau và Microsoft Excel."
        ),
        "skills": [
            ("Phân tích Dữ liệu & BI", "Power BI (Power Query, Power Pivot, Power View, Power Map), Tableau, MS SQL Server Analysis Services (SSAS), Reporting Services (SSRS), Microsoft Excel (Pivot Table, VBA, Macros)"),
            ("Tích hợp ETL & Khai phá Dữ liệu", "SQL Server Integration Services (SSIS), Data Quality Services (DQS), Thiết kế luồng ETL đa nguồn, Kho dữ liệu (Data Warehousing), Data Mining (RapidMiner, XLMiner)"),
            ("Cơ sở Dữ liệu & Hạ tầng", "MS SQL Server (2008 R2 / 2012), T-SQL (Stored Procedures, Functions, Triggers, Indexing), MySQL, MS Access, HADR (Failover Clustering, Mirroring, Log Shipping), AWS, Windows Azure"),
            ("Phát triển Web & Khác", "ASP.NET, HTML5, CSS3, JavaScript, PHP, WordPress, Quản trị Windows Server Active Directory (DNS, DHCP)"),
        ],
        "experience": [
            {
                "role": "Chuyên viên Phát triển SQL, DBA & Phân tích Dữ liệu (Data Analyst)",
                "company": "Market Footwear — Fred Lurie Associates Inc.",
                "period": "09/2012 – 03/2015",
                "bullets": [
                    "Thiết kế và vận hành các gói tích hợp dữ liệu ETL kết nối đa nguồn (SQL Server, Flat Files, Excel) bằng MS SSIS; triển khai giải pháp chuẩn hóa chất lượng dữ liệu với SQL Server Data Quality Services (DQS).",
                    "Phân tích dữ liệu kinh doanh bằng SSAS, Excel, Tableau và Power BI; xây dựng hệ thống dashboard BI tự phục vụ và báo cáo quản trị trên SSRS hỗ trợ ban lãnh đạo ra quyết định.",
                    "Thiết kế cấu trúc CSDL, viết truy vấn T-SQL phức tạp, View, Function, Stored Procedure và Trigger; phân tích và tối ưu hiệu năng truy vấn bằng Database Engine Tuning Advisor, SQL Profiler và Extended Events.",
                    "Quản trị bảo mật, phân quyền và thiết lập chiến lược sẵn sàng cao – khôi phục thảm họa (HADR: Failover Clustering, Database Mirroring, Log Shipping, Replication) cho hệ thống SQL Server 2012.",
                ],
            },
            {
                "role": "Chuyên viên Phát triển & Quản trị CSDL (SQL Server Developer / DBA)",
                "company": "Cifra Systems",
                "period": "07/2009 – 08/2012",
                "bullets": [
                    "Cài đặt, cấu hình, bảo mật và vận hành hệ thống máy chủ MS SQL Server 2008 / 2008 R2 ở cấp độ chuyên viên.",
                    "Thiết kế và tối ưu các đối tượng cơ sở dữ liệu (Tables, Views, Clustered & Non-clustered Indexes, Stored Procedures, Triggers) giúp tăng tốc các truy vấn đa bảng phức tạp.",
                    "Lập lịch tự động hóa kế hoạch bảo trì và sao lưu dữ liệu (Full, Differential, Transaction Log Backups) qua SQL Server Job Agent; giám sát cơ chế Mirroring, Replication và Log Shipping.",
                    "Thiết kế hệ thống báo cáo biểu đồ và bảng tổng hợp trên Microsoft Excel tích hợp tính năng khoan sâu dữ liệu (Drill-down).",
                ],
            },
            {
                "role": "Chuyên viên Quản trị CSDL & Phát triển Ứng dụng Web",
                "company": "Miami Christian Fellowship",
                "period": "02/2005 – 04/2009",
                "bullets": [
                    "Thiết kế ứng dụng cơ sở dữ liệu quản lý bằng MS Access kết hợp lập trình VBA và xây dựng hệ thống báo cáo tài chính trên MS Access & Excel.",
                    "Phát triển, bảo trì website tổ chức trên nền tảng HTML, CSS, PHP, WordPress kết nối cơ sở dữ liệu MS SQL Server và MySQL; đào tạo nhân sự vận hành phần mềm.",
                ],
            },
            {
                "role": "Lập trình viên Web & Hỗ trợ Cơ sở Dữ liệu",
                "company": "Hotsilhouette, Inc.",
                "period": "07/2003 – 01/2005",
                "bullets": [
                    "Phát triển ứng dụng web công ty bằng ASP.NET, JavaScript, HTML/CSS và quản trị cơ sở dữ liệu backend MS SQL Server.",
                    "Viết truy vấn T-SQL xử lý dữ liệu, tổng hợp dữ liệu doanh số bán hàng từ nhiều nguồn để thiết lập dashboard theo dõi trên MS Excel.",
                ],
            },
        ],
        "projects": [],
        "education": [
            ("Thạc sĩ Khoa học (MSc) — Hệ thống Thông tin Quản lý (Chuyên sâu Business Intelligence)", "Nova Southeastern University (Fort Lauderdale, FL)  |  2015"),
            ("Cao đẳng Khoa học (AS) — Lập trình và Phân tích Máy tính", "Miami Dade College (Miami, FL)"),
        ],
    },
    {
        "filename": "heldout-vi-dotnet-developer-cv403.pdf",
        "cv_id": "403",
        "full_name": "Lê Hoàng Nam",
        "headline": "Kỹ sư Phát triển Phần mềm .NET & Kiến trúc Ứng dụng Web",
        "contact": "Email: hoangnam.dev@example.vn  |  Điện thoại: 0984 512 790  |  Địa chỉ: Quận Hải Châu, Đà Nẵng",
        "summary": (
            "Kỹ sư phát triển phần mềm .NET với 8 năm kinh nghiệm chuyên sâu trên hệ sinh thái Microsoft, tập trung vào "
            "phát triển ứng dụng web doanh nghiệp và thiết kế kiến trúc phần mềm dễ bảo trì, mở rộng. Thành thạo C#, "
            "ASP.NET MVC, Web API RESTful, Entity Framework, Microsoft SQL Server kết hợp các công nghệ frontend hiện đại "
            "(AngularJS, Kendo UI, jQuery) trong quy trình phát triển Agile / Scrum."
        ),
        "skills": [
            ("Nền tảng Backend .NET", "C#, .NET Framework, ASP.NET MVC, ASP.NET Web API 2 (RESTful), WCF Services, Entity Framework, .NET WinForms, Classic ASP, Kiến trúc OOP & Repository Pattern"),
            ("Công nghệ Frontend & Web", "AngularJS, JavaScript, jQuery, BreezeJS, Kendo UI, Bootstrap, HTML5, CSS3, LESS, SASS, AJAX"),
            ("Cơ sở Dữ liệu & Thư viện", "Microsoft SQL Server, T-SQL (Stored Procedures), XML, JSON, XSLT, Unity (IoC / Dependency Injection), AutoMapper, NLog (Enterprise Error Logging)"),
            ("Công cụ & Quy trình", "Team Foundation Server (TFS 2015), Visual Studio 2015, Visual Studio Code, IIS, Agile / Scrum (Certified Scrum Master)"),
        ],
        "experience": [
            {
                "role": "Kỹ sư Phần mềm Web Cao cấp (Senior Web Software Engineer)",
                "company": "Twitter",
                "period": "07/2014 – 08/2016",
                "bullets": [
                    "Nâng cấp, quản trị hệ thống Team Foundation Server (TFS) và hỗ trợ đội ngũ kỹ thuật chuẩn hóa quy trình phát triển phần mềm linh hoạt Agile.",
                    "Tiên phong đưa AngularJS trở thành công nghệ client-side tiêu chuẩn kết nối với tầng dịch vụ backend ASP.NET Web API RESTful.",
                    "Thiết kế và duy trì bộ thư viện nền tảng doanh nghiệp (SD Enterprise Library) cung cấp các module dùng chung về ghi log lỗi (NLog), AutoMapper, IoC Container và WCF Services.",
                    "Xây dựng và vận hành các ứng dụng nghiệp vụ cốt lõi phục vụ hoạt động vận hành toàn doanh nghiệp.",
                ],
            },
            {
                "role": "Kỹ sư Phát triển Phần mềm (Software Engineer)",
                "company": "Vertiv Holdings, LLC (Dự án Tập đoàn Harris)",
                "period": "05/2010 – 08/2014",
                "bullets": [
                    "Phát triển và duy trì hệ thống cổng thông tin web công khai cùng các ứng dụng web nghiệp vụ của Tập đoàn Harris.",
                    "Dẫn dắt lộ trình chuyển đổi kiến trúc toàn nhóm từ Classic ASP / ASP.NET Web Forms sang ASP.NET MVC và Entity Framework cho toàn bộ dự án mới.",
                    "Ứng dụng chuẩn kiến trúc Repository Pattern, Dependency Injection (Unity), AutoMapper, jQuery, JSON và điều phối quy trình nhóm với chứng chỉ Certified Scrum Master.",
                ],
            },
            {
                "role": "Lập trình viên Phần mềm (Software Developer)",
                "company": "Nana Regional Corporation",
                "period": "06/2008 – 05/2010",
                "bullets": [
                    "Phát triển tính năng mở rộng và xử lý lỗi chuyên sâu cho hệ thống thanh toán (Billing Systems) sử dụng nhiều SQL Stored Procedures, C#, .NET WinForms, XML và T-SQL.",
                    "Phối hợp phát triển các phân hệ tự động hóa quy trình và quản lý hàng tồn kho (Inventory Management) trong môi trường Agile / Scrum theo chu kỳ Sprint.",
                ],
            },
        ],
        "projects": [],
        "education": [
            ("Cử nhân Khoa học (BSc) — Khoa học Máy tính và Toán học", "University of Central Missouri  |  Tốt nghiệp: 2008  |  Thành viên Hiệp hội Máy tính (ACM)"),
        ],
    },
    {
        "filename": "heldout-vi-electrical-engineer-cv110.pdf",
        "cv_id": "110",
        "full_name": "Đặng Quốc Tuấn",
        "headline": "Kỹ sư Điện, Điện tử & Hệ thống Điều khiển Công nghiệp",
        "contact": "Email: quoctuan.ee@example.vn  |  Điện thoại: 0975 309 641  |  Địa chỉ: TP. Thủ Đức, TP. Hồ Chí Minh",
        "summary": (
            "Kỹ sư Điện – Điện tử với gần 5 năm kinh nghiệm thiết kế tủ bảng điều khiển điện công nghiệp, thiết kế mạch điện tử "
            "tương tự/số (PCBA), phát triển hệ thống nhúng (Embedded Systems) và chẩn đoán – hiệu chuẩn thiết bị đo kiểm công nghiệp. "
            "Thành thạo thiết kế bản vẽ kỹ thuật điện trên SolidWorks Electrical, Altium Designer, mô phỏng PSPICE, lập trình C/C++ "
            "cho vi điều khiển và kiểm định tiêu chuẩn an toàn công nghiệp (UL 508A, IEC 60079)."
        ),
        "skills": [
            ("Thiết kế Điện & Tự động hóa", "Thiết kế mạch động lực & tủ bảng điều khiển điện (UL 508A, IEC 60079), SolidWorks Electrical, Đọc & lập sơ đồ nguyên lý điện (Electrical Schematics), Hệ thống đấu nối dây (Electrical Wiring), Tính toán công suất & tản nhiệt"),
            ("Điện tử & Hệ thống Nhúng", "Thiết kế mạch in PCBA (Altium Designer), Mô phỏng mạch PSPICE, Lập trình Firmware C/C++ trên vi điều khiển AVR & ARM (Arduino, Raspberry Pi), Thu thập dữ liệu (NI PXI, LabVIEW)"),
            ("Đo kiểm & Bảo trì Thiết bị", "Chẩn đoán sự cố cấp bo mạch, Hàn mẫu SMD / Through-hole, Hiệu chuẩn thiết bị (Calibration), Máy hiện sóng (Oscilloscope), Máy phân tích phổ, Đồng hồ vạn năng, Hệ thống X-Ray công nghiệp"),
        ],
        "experience": [
            {
                "role": "Kỹ sư Điện (Electrical Engineer)",
                "company": "General Electric (GE) — Bakersfield, CA",
                "period": "11/2017 – Hiện tại",
                "bullets": [
                    "Thiết kế mạch điện động lực và phát triển các dòng tủ bảng điều khiển điện tùy chỉnh cho hệ thống gia nhiệt công nghiệp tuân thủ tiêu chuẩn UL 508A và IEC 60079.",
                    "Biên soạn tài liệu đặc tả kỹ thuật sản phẩm, tính toán công suất tiêu thụ / tải nhiệt và thiết kế bản vẽ sơ đồ nguyên lý điện bằng phần mềm SolidWorks Electrical.",
                    "Hỗ trợ sản xuất, kiểm soát chất lượng lắp ráp và thực hiện thử nghiệm chức năng – nhiệt độ thực tế cho tủ điều khiển bằng hệ thống tải giả lập (Load Banks) và phần mềm ghi nhận dữ liệu.",
                ],
            },
            {
                "role": "Kỹ sư Ứng dụng Kỹ thuật (Application Engineer)",
                "company": "TIAA — Salt Lake City, UT",
                "period": "01/2017 – 11/2017",
                "bullets": [
                    "Chủ trì quy trình đánh giá và xin cấp chứng nhận an toàn cho các thiết bị cảm biến & thu thập dữ liệu hoạt động trong môi trường nguy hiểm cháy nổ (tiêu chuẩn UL, CSA, Intertek).",
                    "Thiết lập quy trình vận hành kỹ thuật, hỗ trợ giải pháp kỹ thuật cho khách hàng doanh nghiệp và quản trị hạ tầng thiết bị đo kiểm nội bộ.",
                ],
            },
            {
                "role": "Kỹ thuật viên Chẩn đoán & Hiệu chuẩn Thiết bị",
                "company": "GE Inspection Technologies, LLC",
                "period": "06/2016 – 01/2017",
                "bullets": [
                    "Đánh giá, chẩn đoán lỗi, sửa chữa và hiệu chuẩn các hệ thống thiết bị X-Ray kiểm tra không phá hủy (NDT) công nghiệp, bộ điều khiển, cáp tín hiệu và bo mạch điện tử PCBA.",
                    "Xây dựng cơ sở dữ liệu trực quan tra cứu sơ đồ lắp đặt, mã linh kiện và quy trình bảo trì dòng thiết bị GE ERESCO, giúp rút ngắn 20% thời gian hoàn thành sửa chữa.",
                ],
            },
            {
                "role": "Kỹ sư Điện tử & Hệ thống Nhúng (Electronics Engineer)",
                "company": "Leidos — Melbourne, FL",
                "period": "07/2013 – 01/2016",
                "bullets": [
                    "Thiết kế mạch điện tử tương tự/số và bo mạch in (PCBA) cho thiết bị quét X-Ray di động ngành dầu khí bằng Altium Designer; mô phỏng kiểm chứng mạch bằng PSPICE.",
                    "Phát triển hệ thống nhúng và lập trình firmware bằng C/C++ trên vi điều khiển AVR và vi xử lý ARM; quản lý hồ sơ bản vẽ cơ điện, sơ đồ đấu dây, danh mục vật tư (BOM) và hướng dẫn lắp ráp.",
                    "Chế tạo nguyên mẫu (Prototyping), hàn linh kiện dán SMD/xuyên lỗ và đo kiểm tín hiệu bằng máy hiện sóng, máy phát xung, máy phân tích phổ và đầu dò logic.",
                ],
            },
        ],
        "projects": [
            ("Hệ thống Chụp X-Ray Cầm tay OpenVision CF NDT", "Thiết kế lại hệ thống bó dây cáp, khối nguồn, mạch điều khiển ống phát tia X và mạch xử lý tín hiệu video tương tự phục vụ phát hiện ăn mòn đường ống dưới lớp bảo ôn."),
            ("Hệ thống Kiểm tra Ống X-Ray Tự động (NI PXI & LabVIEW)", "Phát triển trạm đo lường thời gian thực đọc nhiệt độ, dòng/áp phản hồi, tần số nguồn xung và năng lượng bức xạ để hiệu chuẩn chất lượng ống phát tia X."),
            ("Bộ Gá Kiểm tra Bo mạch PCBA & Bó Dây Cáp", "Thiết kế bàn gá kiểm tra thông mạch, ngắn mạch, điện trở, trở kháng cáp đồng trục và độ bền cách điện cho cụm bo mạch và cáp công nghiệp."),
        ],
        "education": [
            ("Cử nhân Khoa học (BSc) — Công nghệ Kỹ thuật Điện tử (Hệ thống Nhúng & Điều khiển Công nghiệp)", "DeVry University  |  Tốt nghiệp: 2011  |  GPA: 3.01 / 4.00"),
        ],
    },
    {
        "filename": "heldout-vi-qa-engineer-cv443.pdf",
        "cv_id": "443",
        "full_name": "Phạm Quang Huy",
        "headline": "Chuyên viên Phân tích Kiểm thử Phần mềm Cao cấp (Senior Software QA Analyst)",
        "contact": "Email: quanghuy.qa@example.vn  |  Điện thoại: 0937 814 526  |  Địa chỉ: Quận Cầu Giấy, Hà Nội",
        "summary": (
            "Chuyên viên Phân tích Kiểm thử Phần mềm Cao cấp (Senior QA Analyst) có chứng chỉ quốc tế ISTQB & Six Sigma với "
            "6 năm kinh nghiệm đảm bảo chất lượng phần mềm trong lĩnh vực hệ thống thanh toán ngân hàng và giao dịch tài chính quốc tế. "
            "Thế mạnh về phân tích yêu cầu nghiệp vụ, lập kế hoạch & chiến lược kiểm thử (Test Plan / Test Strategy), kiểm thử cơ sở dữ liệu SQL, "
            "kiểm thử tích hợp hệ thống và điều phối kiểm thử chấp nhận người dùng (UAT)."
        ),
        "skills": [
            ("Phương pháp & Nghiệp vụ Kiểm thử", "Unit Testing, System Testing, Functional Testing, Regression Testing, Database Testing, User Acceptance Testing (UAT), Lập Test Plan, Test Strategy, Ma trận truy vết yêu cầu (RTM) & Phân tích lỗi"),
            ("Công cụ Kiểm thử & Quản lý", "HP Quality Center (HP ALM 10), Bugzilla, MS Visio (Lưu đồ quy trình & Use Case), Tableau, IBM Mainframe (AS400), Quản lý dự án & Kiểm toán chất lượng (IQMS, RCSA)"),
            ("Ngôn ngữ, CSDL & Hệ điều hành", "SQL, PL/SQL, MySQL, Oracle SQL Developer, MS SQL, MS Access, Java (JavaFX, MVC), HTML, Windows, UNIX / Linux (Ubuntu, Fedora)"),
        ],
        "experience": [
            {
                "role": "Chuyên viên Phân tích Kiểm thử Phần mềm Cao cấp (Senior Software QA Analyst)",
                "company": "Conduent Incorporated — Khối Giải pháp Thanh toán Ngân hàng",
                "period": "01/2009 – 12/2015",
                "bullets": [
                    "Phối hợp với khách hàng ngân hàng, ban quản lý dự án và đội ngũ phát triển để phân tích yêu cầu nghiệp vụ, thiết kế lưu đồ quy trình (Business Process Flow) và sơ đồ Use Case bằng MS Visio.",
                    "Chủ trì xây dựng tài liệu Kế hoạch Kiểm thử (Test Plan), Chiến lược Kiểm thử (Test Strategy), ước lượng nguồn lực – thời gian cho từng giai đoạn và thiết lập Ma trận Truy vết Yêu cầu (RTM).",
                    "Thiết lập môi trường test và trực tiếp thực thi kiểm thử Chức năng, Hệ thống, Cơ sở dữ liệu (SQL), Hồi quy (Regression) và UAT trên HP Quality Center, Bugzilla, Oracle SQL Developer và MySQL.",
                    "Lập báo cáo Phân tích Lỗi (Defect Analysis) chi tiết, chủ trì cuộc họp rà soát tiến độ & lỗi hàng tuần với các bên liên quan; xử lý 100% sự cố ứng dụng web leo thang từ bộ phận hỗ trợ.",
                    "Đào tạo nhân sự QA mới về quy trình kiểm thử và nghiệp vụ thanh toán ngân hàng; phụ trách hồ sơ kiểm toán chất lượng nội bộ (IQMS, Risk Control & Self-Assessment).",
                ],
            },
        ],
        "projects": [
            ("Hệ thống Thanh toán Xuyên biên giới World Link", "Kiểm thử toàn diện luồng lệnh chuyển tiền điện tử quốc tế đa kênh hỗ trợ thanh toán trên hơn 135 loại tiền tệ."),
            ("Mạng Thanh toán Bù trừ Tự động (ACH) & Thanh toán Điện tử EDI", "Kiểm thử xử lý giao dịch tín dụng/ghi nợ theo lô lớn (lương, nhà cung cấp) và kênh trao đổi dữ liệu thanh toán tự động Straight-Through Processing (STP) 24/7."),
            ("Hệ thống Quản lý Cửa hàng (JavaFX & MySQL)", "Xây dựng ứng dụng theo kiến trúc MVC sử dụng JavaFX, Eclipse Scene Builder và cơ sở dữ liệu MySQL hỗ trợ đầy đủ nghiệp vụ CRUD."),
        ],
        "education": [
            ("Thạc sĩ Công nghệ Thông tin và Quản lý (Master of IT & Management)", "Illinois Institute of Technology (Chicago, IL)  |  2017  |  GPA: 4.00 / 4.00"),
            ("Thạc sĩ Quản trị Thông tin (Master of Information Management)", "Welingkar Institute — Đại học Mumbai  |  2014"),
            ("Cử nhân Khoa học — Công nghệ Thông tin", "Đại học Mumbai  |  GPA: 3.60 / 4.00"),
            ("Chứng chỉ Quốc tế", "ISTQB Certified Tester  |  Six Sigma  |  MS SQL  |  CompTIA A+"),
        ],
    },
    {
        "filename": "cv-gia-lap-nguyen-an-khe-data-analyst.pdf",
        "cv_id": "demo-an-khe",
        "full_name": "Nguyễn An Khê",
        "headline": "Chuyên viên Phân tích Dữ liệu Bán lẻ & Business Intelligence (Data Analyst)",
        "contact": "Email: ankhe@example.com  |  Điện thoại: 0909 312 408  |  Địa chỉ: TP. Hồ Chí Minh (Hồ sơ giả lập kiểm thử)",
        "summary": (
            "Chuyên viên Phân tích Dữ liệu (Data Analyst) với 4 năm kinh nghiệm phân tích dữ liệu thương mại, doanh thu và "
            "tồn kho chuỗi bán lẻ đa cửa hàng. Có 3 năm kinh nghiệm chuyên sâu truy vấn – đối soát dữ liệu bằng SQL / PostgreSQL "
            "và 2 năm thiết kế hệ thống báo cáo quản trị tương tác trên Power BI kết hợp tự động hóa luồng ETL bằng Python."
        ),
        "skills": [
            ("Truy vấn & Lập trình Dữ liệu", "SQL, PostgreSQL (Joins phức tạp, Window Functions, truy vấn đối soát tồn kho), Python (pandas, tự động hóa ETL, kiểm định chất lượng dữ liệu)"),
            ("Trực quan hóa & Báo cáo BI", "Power BI (DAX, Power Query, Data Modeling), Microsoft Excel (Pivot Table, XLOOKUP, phân tích biến động doanh thu – biên lợi nhuận)"),
            ("Nghiệp vụ Phân tích Bán lẻ", "Phân tích doanh thu thuần & tồn kho chuỗi cửa hàng, Cảnh báo điểm đặt hàng lại (Reorder Point), Đối chiếu dữ liệu quầy thu ngân POS và kho vận"),
        ],
        "experience": [
            {
                "role": "Chuyên viên Phân tích Dữ liệu (Data Analyst)",
                "company": "Công ty Bán lẻ Vệt Nắng — TP. Hồ Chí Minh",
                "period": "12/2024 – Hiện tại",
                "bullets": [
                    "Thiết kế và vận hành hệ thống dashboard Power BI theo dõi kinh doanh hàng ngày cho chuỗi 8 cửa hàng, bóc tách rõ doanh thu bán hàng, hàng hoàn trả và chương trình khuyến mãi.",
                    "Xây dựng và lập lịch tự động hóa luồng ETL bằng Python và PostgreSQL, rút ngắn thời gian tổng hợp báo cáo điều hành hàng tuần từ 4 giờ xuống còn 45 phút.",
                ],
            },
            {
                "role": "Chuyên viên Phân tích Dữ liệu (Junior Data Analyst)",
                "company": "Công ty Kho vận Cánh Diều — TP. Hồ Chí Minh",
                "period": "12/2022 – 11/2024",
                "bullets": [
                    "Đối chiếu dữ liệu phiếu xuất kho với số liệu bán hàng thực tế tại quầy bằng SQL và Microsoft Excel, xử lý triệt để sai lệch số liệu trước kỳ khóa sổ tháng.",
                    "Thiết lập bộ truy vấn kiểm tra chất lượng dữ liệu định kỳ giúp phát hiện sớm mã SKU trùng lặp và giao dịch điều chuyển kho chưa hạch toán.",
                ],
            },
        ],
        "projects": [
            ("Hệ thống Cảnh báo Thiếu hàng Theo Cửa hàng", "Kết hợp dữ liệu lịch sử bán hàng 12 tuần với lượng tồn kho thực tế và thời gian giao hàng bằng SQL & Power BI để hiệu chỉnh ngưỡng cảnh báo nhập hàng; giúp giảm số lượt đứt hàng từ 18 xuống 11 lượt/tuần trong 6 tuần thử nghiệm tại 3 cửa hàng."),
        ],
        "education": [
            ("Cử nhân Hệ thống Thông tin Quản lý", "Trường Đại học Kinh tế – Kỹ thuật (Hồ sơ giả lập)  |  Tốt nghiệp: 2022  |  Tiếng Anh B2"),
        ],
    },
]


def render_executive_vi_cv(spec: dict, out_path: Path) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    font_dir = Path("C:/Windows/Fonts")
    pdfmetrics.registerFont(TTFont("ArialVN", str(font_dir / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("ArialVNBold", str(font_dir / "arialbd.ttf")))
    pdfmetrics.registerFont(TTFont("ArialVNItalic", str(font_dir / "ariali.ttf")))

    page_w, _ = A4
    left_m = right_m = 16 * mm
    usable_w = page_w - left_m - right_m

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=left_m,
        rightMargin=right_m,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"{spec['full_name']} - {spec['headline']}",
    )

    st_name = ParagraphStyle(
        "Name", fontName="ArialVNBold", fontSize=17.5, leading=21, textColor=colors.HexColor("#0F172A"), spaceAfter=2
    )
    st_headline = ParagraphStyle(
        "Headline", fontName="ArialVNBold", fontSize=10.8, leading=14.5, textColor=colors.HexColor("#1D4ED8"), spaceAfter=3
    )
    st_contact = ParagraphStyle(
        "Contact", fontName="ArialVN", fontSize=8.8, leading=12.5, textColor=colors.HexColor("#475569")
    )
    st_sec = ParagraphStyle(
        "Section", fontName="ArialVNBold", fontSize=10.2, leading=13.5, textColor=colors.HexColor("#0F172A"), spaceBefore=8, spaceAfter=2
    )
    st_summary = ParagraphStyle(
        "Summary", fontName="ArialVN", fontSize=9.4, leading=13.8, textColor=colors.HexColor("#1E293B"), spaceAfter=3
    )
    st_skill = ParagraphStyle(
        "Skill", fontName="ArialVN", fontSize=9.2, leading=13.4, leftIndent=10, firstLineIndent=-10, textColor=colors.HexColor("#1E293B"), spaceAfter=2.5
    )
    st_role_left = ParagraphStyle(
        "RoleLeft", fontName="ArialVNBold", fontSize=9.8, leading=13.2, textColor=colors.HexColor("#0F172A")
    )
    st_role_right = ParagraphStyle(
        "RoleRight", fontName="ArialVNBold", fontSize=9.2, leading=13.2, alignment=2, textColor=colors.HexColor("#1D4ED8")
    )
    st_company = ParagraphStyle(
        "Company", fontName="ArialVNItalic", fontSize=9.1, leading=12.5, textColor=colors.HexColor("#475569"), spaceAfter=2.5
    )
    st_bullet = ParagraphStyle(
        "Bullet", fontName="ArialVN", fontSize=9.2, leading=13.4, leftIndent=11, firstLineIndent=-8, textColor=colors.HexColor("#1E293B"), spaceAfter=2.2
    )
    st_edu_title = ParagraphStyle(
        "EduTitle", fontName="ArialVNBold", fontSize=9.4, leading=13.0, textColor=colors.HexColor("#0F172A"), spaceAfter=1
    )
    st_edu_sub = ParagraphStyle(
        "EduSub", fontName="ArialVN", fontSize=9.0, leading=12.6, textColor=colors.HexColor("#475569"), spaceAfter=3.5
    )

    def section_header(title: str):
        return [
            Paragraph(escape(title), st_sec),
            HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#CBD5E1"), spaceBefore=0, spaceAfter=4),
        ]

    story = [
        Paragraph(escape(spec["full_name"]), st_name),
        Paragraph(escape(spec["headline"]), st_headline),
        Paragraph(escape(spec["contact"]), st_contact),
        Spacer(1, 2.5 * mm),
        HRFlowable(width="100%", thickness=1.1, color=colors.HexColor("#1E3A8A"), spaceAfter=3),
    ]

    # 1. Tóm tắt chuyên môn
    story.extend(section_header("TÓM TẮT CHUYÊN MÔN"))
    story.append(Paragraph(escape(spec["summary"]), st_summary))

    # 2. Kỹ năng chuyên môn
    story.extend(section_header("KỸ NĂNG CHUYÊN MÔN"))
    for group_name, items in spec["skills"]:
        story.append(
            Paragraph(f"• <b>{escape(group_name)}:</b> {escape(items)}", st_skill)
        )

    # 3. Kinh nghiệm làm việc
    exp_header = section_header("KINH NGHIỆM LÀM VIỆC")
    for idx, job in enumerate(spec["experience"]):
        tbl = Table(
            [[Paragraph(escape(job["role"]), st_role_left), Paragraph(escape(job["period"]), st_role_right)]],
            colWidths=[usable_w * 0.74, usable_w * 0.26],
        )
        tbl.setStyle(
            TableStyle(
                [
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 2 if idx > 0 else 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        entry_flow = [
            tbl,
            Paragraph(escape(job["company"]), st_company),
            *(Paragraph(f"• {escape(b)}", st_bullet) for b in job["bullets"]),
            Spacer(1, 1.5 * mm),
        ]
        if idx == 0:
            story.append(KeepTogether(exp_header + entry_flow))
        else:
            story.append(KeepTogether(entry_flow))

    # 4. Dự án tiêu biểu (nếu có)
    if spec["projects"]:
        proj_header = section_header("DỰ ÁN KỸ THUẬT TIÊU BIỂU")
        proj_items = [
            Paragraph(f"• <b>{escape(pname)}:</b> {escape(pdesc)}", st_bullet)
            for pname, pdesc in spec["projects"]
        ]
        story.append(KeepTogether(proj_header + proj_items[:2]))
        story.extend(proj_items[2:])

    # 5. Học vấn & Chứng chỉ
    edu_header = section_header("HỌC VẤN & CHỨNG CHỈ")
    edu_flow = []
    for deg, school in spec["education"]:
        edu_flow.append(Paragraph(escape(deg), st_edu_title))
        edu_flow.append(Paragraph(escape(school), st_edu_sub))
    story.append(KeepTogether(edu_header + edu_flow[:2]))
    story.extend(edu_flow[2:])

    doc.build(story)


def main():
    PDF_OUT.mkdir(parents=True, exist_ok=True)
    for spec in CV_SPECS:
        out_path = PDF_OUT / spec["filename"]
        render_executive_vi_cv(spec, out_path)
        print(f"Rendered {out_path.name} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
