"""Bilingual localization engine (Vietnamese & English) for HanaMedia Email Finder Pro."""

from __future__ import annotations

from typing import Literal

LanguageCode = Literal["vi", "en"]

TRANSLATIONS: dict[str, dict[LanguageCode, str]] = {
    "app.title": {"vi": "HanaMedia Email Finder Pro", "en": "HanaMedia Email Finder Pro"},
    "app.subtitle": {"vi": "Hệ thống tìm kiếm & kiểm tra email B2B (Super Admin)", "en": "Enterprise B2B Email Discovery & Verification (Super Admin)"},
    # Navigation
    "nav.dashboard": {"vi": "Tổng quan", "en": "Overview"},
    "nav.domain_finder": {"vi": "Tìm email theo tên miền", "en": "Domain Email Finder"},
    "nav.country_finder": {"vi": "Tìm email theo quốc gia", "en": "Country Email Finder"},
    "nav.proxy_manager": {"vi": "Quản lý Proxy", "en": "Proxy Manager"},
    "nav.email_verify": {"vi": "Kiểm tra Email", "en": "Email Verification"},
    "nav.database": {"vi": "Cơ sở dữ liệu", "en": "Email Database"},
    "nav.job_manager": {"vi": "Quản lý tác vụ", "en": "Job Manager"},
    "nav.export": {"vi": "Xuất dữ liệu", "en": "Export Manager"},
    "nav.cloudflare_email": {"vi": "Cloudflare Email", "en": "Cloudflare Email"},
    "nav.settings": {"vi": "Cài đặt", "en": "Settings"},
    "nav.audit_logs": {"vi": "Nhật ký hệ thống", "en": "System Audit Logs"},
    # Top bar & auth
    "auth.login_title": {"vi": "Đăng nhập Super Admin — HanaMedia", "en": "Super Admin Sign In — HanaMedia"},
    "auth.login_subtitle": {
        "vi": "Chỉ tài khoản SUPER_ADMIN được xác thực trực tuyến với hệ thống HanaMedia mới được phép truy cập.",
        "en": "Only online-verified HanaMedia SUPER_ADMIN accounts are authorized to access this tool.",
    },
    "auth.api_url": {"vi": "URL xác thực HanaMedia (HTTPS)", "en": "HanaMedia Auth Endpoint (HTTPS)"},
    "auth.provider": {"vi": "Chế độ xác thực", "en": "Auth Provider"},
    "auth.anon_key": {"vi": "Supabase Anon Key (OS Vault)", "en": "Supabase Anon Key (OS Vault)"},
    "auth.license_key": {"vi": "Super Admin Key (HANA1 / signing.key)", "en": "Super Admin Key (HANA1 / signing.key)"},
    "auth.email": {"vi": "Email / Tài khoản", "en": "Email / Username"},
    "auth.password": {"vi": "Mật khẩu", "en": "Password"},
    "auth.sign_in": {"vi": "Đăng nhập", "en": "Sign In"},
    "auth.sign_out": {"vi": "Đăng xuất", "en": "Sign Out"},
    "auth.session_revoked": {
        "vi": "Phiên làm việc hoặc quyền Super Admin đã bị thu hồi. Mọi tác vụ đã dừng an toàn.",
        "en": "Session or Super Admin permission was revoked. All active jobs were safely stopped.",
    },
    "auth.api_not_configured": {
        "vi": "Chưa cấu hình URL API xác thực HanaMedia (HTTPS). Không hỗ trợ đăng nhập offline.",
        "en": "HanaMedia Auth API URL (HTTPS) is not configured. Offline authentication bypass is disabled.",
    },
    # Dashboard KPIs
    "kpi.total_emails": {"vi": "Tổng số email", "en": "Total Emails"},
    "kpi.total_domains": {"vi": "Tổng số tên miền", "en": "Total Domains"},
    "kpi.total_companies": {"vi": "Tổng số doanh nghiệp", "en": "Total Companies"},
    "kpi.verified_emails": {"vi": "Email đã kiểm tra", "en": "Checked Emails"},
    "kpi.unverified_emails": {"vi": "Email chưa xác minh", "en": "Unverified Emails"},
    "kpi.duplicate_emails": {"vi": "Email trùng lặp", "en": "Duplicate Emails"},
    "kpi.online_proxies": {"vi": "Proxy hoạt động", "en": "Online Proxies"},
    "kpi.error_proxies": {"vi": "Proxy lỗi", "en": "Failed Proxies"},
    "kpi.running_jobs": {"vi": "Tác vụ đang chạy", "en": "Running Jobs"},
    "kpi.completed_jobs": {"vi": "Tác vụ hoàn thành", "en": "Completed Jobs"},
    "chart.by_country": {"vi": "Email theo quốc gia", "en": "Emails by Country"},
    "chart.over_time": {"vi": "Thu thập theo thời gian (14 ngày)", "en": "Collection Over Time (14 Days)"},
    # Common buttons & labels
    "btn.refresh": {"vi": "Làm mới", "en": "Refresh"},
    "btn.start": {"vi": "Bắt đầu", "en": "Start"},
    "btn.pause": {"vi": "Tạm dừng", "en": "Pause"},
    "btn.resume": {"vi": "Tiếp tục", "en": "Resume"},
    "btn.cancel": {"vi": "Hủy", "en": "Cancel"},
    "btn.stop": {"vi": "Dừng", "en": "Stop"},
    "btn.retry": {"vi": "Thử lại", "en": "Retry"},
    "btn.add": {"vi": "Thêm", "en": "Add"},
    "btn.edit": {"vi": "Sửa", "en": "Edit"},
    "btn.delete": {"vi": "Xóa", "en": "Delete"},
    "btn.import": {"vi": "Nhập file", "en": "Import"},
    "btn.export": {"vi": "Xuất dữ liệu", "en": "Export"},
    "btn.save": {"vi": "Lưu cài đặt", "en": "Save Settings"},
    "btn.copy": {"vi": "Sao chép", "en": "Copy"},
    "btn.dedup": {"vi": "Loại bỏ trùng lặp", "en": "Deduplicate"},
    "btn.check": {"vi": "Kiểm tra", "en": "Check"},
    "btn.check_all": {"vi": "Kiểm tra tất cả", "en": "Check All"},
    "btn.verify": {"vi": "Kiểm tra Email", "en": "Verify Emails"},
    "btn.clear": {"vi": "Xóa trắng", "en": "Clear"},
    "btn.close": {"vi": "Đóng", "en": "Close"},
    "btn.browse": {"vi": "Chọn thư mục", "en": "Browse"},
    "btn.theme": {"vi": "Giao diện", "en": "Theme"},
    "btn.language": {"vi": "Ngôn ngữ", "en": "Language"},
    "btn.details": {"vi": "Chi tiết", "en": "Details"},
    "btn.purge_retention": {"vi": "Dọn dữ liệu quá hạn", "en": "Purge Expired Data"},
    # States
    "state.empty": {"vi": "Chưa có dữ liệu hiển thị.", "en": "No data available yet."},
    "state.loading": {"vi": "Đang xử lý dữ liệu...", "en": "Loading data..."},
    "state.error": {"vi": "Đã xảy ra lỗi khi tải dữ liệu.", "en": "An error occurred while loading data."},
    # Domain Finder
    "domain.input_hint": {
        "vi": "Nhập mỗi dòng một tên miền hoặc website (vd: example.com, https://company.com)...",
        "en": "Enter one domain or website per line (e.g., example.com, https://company.com)...",
    },
    "domain.max_depth": {"vi": "Độ sâu tối đa", "en": "Max Depth"},
    "domain.max_pages": {"vi": "Số trang / domain", "en": "Max Pages / Domain"},
    "domain.rate_limit": {"vi": "Tốc độ (req/s)", "en": "Rate Limit (req/s)"},
    "domain.proxy_mode": {"vi": "Chế độ Proxy", "en": "Proxy Mode"},
    "domain.require_us_proxy": {"vi": "Bắt buộc Proxy Mỹ (US)", "en": "Require US Proxy"},
    "domain.use_playwright": {"vi": "Dùng Playwright (web động nếu có)", "en": "Use Playwright (dynamic if installed)"},
    # Country Finder
    "country.country": {"vi": "Quốc gia", "en": "Country"},
    "country.state": {"vi": "Bang / Tỉnh", "en": "State / Region"},
    "country.city": {"vi": "Thành phố", "en": "City"},
    "country.industry": {"vi": "Ngành nghề", "en": "Industry"},
    "country.category": {"vi": "Danh mục doanh nghiệp", "en": "Business Category"},
    "country.company": {"vi": "Tên công ty", "en": "Company Name"},
    "country.website": {"vi": "Website / Tên miền", "en": "Website / Domain"},
    "country.source": {"vi": "Nguồn dữ liệu được phép", "en": "Authorized Data Source"},
    "country.max_results": {"vi": "Số kết quả tối đa", "en": "Max Results"},
    "country.us_proxy_note": {
        "vi": "Quốc gia được xác định từ địa chỉ & hồ sơ doanh nghiệp thực tế, không suy đoán từ IP proxy hay đuôi email.",
        "en": "Country is determined from verified business address/profile, never inferred from proxy IP or email TLD.",
    },
    # Email Verification
    "verify.note": {
        "vi": "Lưu ý kỹ thuật: MX AVAILABLE chỉ xác nhận tên miền có máy chủ nhận thư, không khẳng định 100% hộp thư tồn tại. Phần mềm không tự gửi email thử nghiệm.",
        "en": "Technical note: MX AVAILABLE confirms domain mail servers only, not guaranteed mailbox existence. No probe emails are sent.",
    },
    # Export
    "export.format": {"vi": "Định dạng xuất", "en": "Export Format"},
    "export.scope": {"vi": "Phạm vi dữ liệu", "en": "Data Scope"},
    "export.directory": {"vi": "Thư mục lưu file", "en": "Output Directory"},
    "export.filter_value": {"vi": "Giá trị lọc", "en": "Filter Value"},
    "export.security_note": {
        "vi": "Tự động bảo vệ chống CSV/Excel formula injection (=, +, -, @).",
        "en": "Automatic CSV/Excel formula injection neutralization (=, +, -, @) enabled.",
    },
}


class I18n:
    """Global reactive translation manager."""

    _lang: LanguageCode = "vi"

    @classmethod
    def language(cls) -> LanguageCode:
        return cls._lang

    @classmethod
    def set_language(cls, lang: LanguageCode) -> None:
        if lang in ("vi", "en"):
            cls._lang = lang

    @classmethod
    def t(cls, key: str, default: str | None = None) -> str:
        entry = TRANSLATIONS.get(key)
        if not entry:
            return default if default is not None else key
        return entry.get(cls._lang) or entry.get("en") or key


def tr(key: str, default: str | None = None) -> str:
    """Convenience shorthand for I18n.t()."""
    return I18n.t(key, default)
