# User Guide — HanaMedia Email Finder Pro v1.0.0

## 1. Super Admin Login
1. Launch **HanaMedia Email Finder Pro**.
2. Enter the official **HanaMedia Auth API URL (HTTPS)** (e.g., `https://auth.hanamedia.vn`) and select the provider mode (`HanaMedia Official Auth API` or `HanaPower Supabase Auth`).
3. Sign in with your verified **SUPER_ADMIN** account credentials.
4. Non-Super-Admin accounts (`ADMIN`, `MANAGER`, `LEADER`, `STAFF`, `USER`, `GUEST`) are denied automatically. If your Super Admin role is revoked while working, active jobs halt immediately and the workspace locks.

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

## 10. Settings & System Audit Logs (`09` & `10`)
- Configure theme, language, Auth API URL, licensed directory/verifier APIs (keys stored in OS vault), concurrency, rate limits, and data retention days.
- Inspect the redacted security & operational trail in **System Audit Logs**.
