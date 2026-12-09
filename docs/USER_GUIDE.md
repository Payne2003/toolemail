# User Guide — HanaMedia Email Finder Pro v1.2.0

## 1. Super Admin Login
1. Launch **HanaMedia Email Finder Pro**.
2. Choose your real HanaMedia authentication mode:
   - **HanaMedia Super Admin Key (Ed25519 + Live Revocation — Default):** Pre-configured to `https://raw.githubusercontent.com/Payne2003/hanamedia/license-revocations/revoked.txt`. Paste your Super Admin `HANA1.*` key or click **signing.key...** to select your root `signing.key` file.
   - **HanaPower Supabase Auth (`system_admin`):** Enter your HanaPower URL (`https://hanapower.lan` or `https://<project-ref>.supabase.co`), paste your **Supabase Anon Key** (saved securely in Windows Credential Vault), and sign in with your `system_admin` email & password.
   - **HanaMedia Official Auth REST API:** Enter your HTTPS Auth REST API URL and sign in with your `SUPER_ADMIN` account.
3. Non-Super-Admin roles (`ADMIN`, `MANAGER`, `LEADER`, `STAFF`, `USER`, `GUEST`) are denied automatically. If your Super Admin role is revoked while working, active jobs halt immediately and the workspace locks.

## 2. Dashboard Overview (`01. Tổng quan`)
- View 10 real-time KPIs: Total Emails, Domains, Companies, Checked Emails, Unverified Emails, Duplicates, Online/Error Proxies, and Running/Completed Jobs.
- Monitor country distribution (bar chart) and 14-day collection trend (line chart).
- Toggle **Dark/Light Mode** or switch **Vietnamese / English** from the top bar at any time.

## 3. Domain Email Finder (`02. Tìm email theo tên miền`)
1. Paste one or more domains/websites (one per line) or click **Import (TXT/CSV/XLSX)**.
2. Configure **Max Depth**, **Max Pages / Domain**, **Rate Limit (req/s)**, and optionally **Require US Proxy**.
3. Click **Start** to run a background crawl. The crawler respects `robots.txt`, protects against SSRF, inspects Home/Contact/About/Support/Footer pages, and prioritizes corporate contact prefixes (`info@`, `contact@`, `support@`, `sales@`, `business@`, `marketing@`, `office@`, `service@`).

## 4. Country Email Finder (`03. Tìm email theo quốc gia`)
1. Choose a target **Country** (United States, Canada, United Kingdom, Australia, Germany, France, Vietnam).
2. For **United States**, select from all **50 states**, filter by major city, industry, category, and optionally enable **Require US Proxy**.
3. Select your configured **Licensed Directory API** (set in Settings) or **Direct Verified Business Website** and click **Start**.
4. Country attribution is verified strictly from the business's registered address metadata.

## 5. Proxy Manager (`04. Quản lý Proxy`)
- Add HTTP, HTTPS, or SOCKS5 proxies manually or import from TXT/CSV (`scheme://user:pass@host:port` or `host:port:user:pass`).
- Passwords are stored securely in Windows Credential Locker (`keyring`) and masked across all tables and logs.
- Use **Check** or **Check All** to test IP, country, state, city, latency, and status (`ONLINE`, `OFFLINE`, `TIMEOUT`, `AUTH FAILED`, `UNKNOWN LOCATION`).
- When **Require US Proxy** is enabled and no `ONLINE` US proxy exists, tasks stop safely instead of leaking your real IP.

## 6. Email Verification (`05. Kiểm tra Email`)
- Paste emails manually or click **Verify Unverified DB Records** to run a background verification job.
- Checks syntax, normalization, duplicates, business vs. disposable domains, DNS A/AAAA, MX records, and optionally a configured licensed verification API.
- **Important:** `MX AVAILABLE` confirms the domain accepts mail; it does not guarantee an individual mailbox exists. The app never sends test emails.

## 7. Email Database (`06. Cơ sở dữ liệu`)
- Search across email, domain, company, city, and industry; filter by country and status; sort and paginate.
- Double-click any row (or click **Details**) to view full metadata and source URL.
- Multi-select rows to **Copy**, **Export Selected**, or **Delete** (with confirmation and server authorization).
- Use **Deduplicate** and **Purge Expired Data** to maintain database hygiene.

## 8. Job Manager (`07. Quản lý tác vụ`)
- Track progress bars, found counts, and error logs for every background job.
- Control jobs with **Pause**, **Resume / Retry**, **Stop**, and **Cancel**. Jobs interrupted by a restart automatically recover into `PAUSED` state with checkpoints intact.

## 9. Export Manager (`08. Xuất dữ liệu`)
- Choose format: **Excel (`.xlsx`)**, **CSV (`.csv`)**, **TXT (`.txt`)**, or **JSON (`.json`)**.
- Scope by All Records, Domain, Country, Industry, Status, Job ID, or Selected Rows.
- Select an output directory and click **Export**. Spreadsheet formula-injection protection (`=`, `+`, `-`, `@`) is applied automatically.

## 10. Cloudflare Email Manager & Bulk Generator (`Cloudflare Email`)
1. Open **Cloudflare Email** in the sidebar. The default managed domain is pre-filled as **`xaykenhyoutube.vn`**.
2. Paste a least-privilege **Cloudflare Scoped API Token** (`Zone:Read`, `DNS:Read`, `Email Routing Rules:Edit`, `Email Routing Addresses:Edit`, `Analytics:Read`) and click **Save & Verify Token** (stored securely in Windows Credential Vault).
3. Click **Check Domain & Sync** to inspect zone status, Email Routing readiness, Catch-all status, required MX/SPF/TXT DNS records, forwarding rules, and verified destination addresses.
4. **Bulk Generation (`Tạo hàng loạt` tab):**
   - Set **Tiền tố** (e.g., `project`), **Số lượng** (e.g., `100`), **Kiểu tên** (`Số thứ tự`: `project001@xaykenhyoutube.vn`..`project100@xaykenhyoutube.vn`, or `Tên ngẫu nhiên`), and **Email đích** (verified inbox).
   - Choose **Catch-all** (automatically enables Cloudflare Catch-all forwarding, bypasses the 200 rules/domain limit) OR **Cloudflare API** (creates individual routing rules up to 200 rules/domain).
   - Click **Tạo hàng loạt** — duplicates are skipped automatically, all generated emails are persisted to SQLite, and can be copied or exported via **Xuất Excel (.xlsx)** (`Generated Bulk Emails` sheet).
5. Use **Quy tắc định tuyến**, **Địa chỉ nhận thư**, **Trạng thái & DNS**, and **Nhật ký nhận thư** tabs for granular management.
6. **Compliance:** This module manages Cloudflare Email Routing only and never creates Google or YouTube accounts automatically.

## 11. Settings & System Audit Logs
- Configure theme, language, Auth endpoint, licensed directory/verifier APIs (keys stored in OS vault), concurrency, rate limits, and data retention days.
- Inspect the redacted security & operational trail in **System Audit Logs**.
