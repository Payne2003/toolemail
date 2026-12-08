"""03. Country Email Finder page supporting priority countries, all 50 US states, cities, industries, and US proxy enforcement."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
)

from app.config.i18n import tr
from app.models.job import JobType
from app.modules.country_finder.geo_data import (
    BUSINESS_CATEGORIES,
    INDUSTRIES,
    PRIORITY_COUNTRIES,
    US_MAJOR_CITIES,
    US_STATES,
)
from app.repositories.email_repo import EmailFilter
from app.ui.pages.base_page import BasePage
from app.ui.widgets.empty_state import StateOverlayWidget


class CountryFinderPage(BasePage):
    """Regional B2B contact finder using licensed directory APIs & verified business addresses."""

    def __init__(self, container, runner, notify, parent=None) -> None:
        super().__init__(container, runner, notify, parent)

        self.start_btn = QPushButton(tr("btn.start"), self)
        self.start_btn.setObjectName("PrimaryButton")
        self.start_btn.clicked.connect(self._on_start)
        self.header_row.addWidget(self.start_btn)

        self.state_banner = StateOverlayWidget(self)
        self.root_layout.addWidget(self.state_banner)

        card = QFrame(self)
        card.setObjectName("Card")
        grid = QGridLayout(card)
        grid.setContentsMargins(14, 14, 14, 14)
        grid.setSpacing(10)

        self.country_combo = QComboBox(self)
        for code, name in PRIORITY_COUNTRIES:
            self.country_combo.addItem(f"{name} ({code})", name)
        self.country_combo.currentIndexChanged.connect(self._on_country_changed)

        self.state_combo = QComboBox(self)
        self.state_combo.setEditable(True)
        self.state_combo.currentTextChanged.connect(self._on_state_changed)

        self.city_combo = QComboBox(self)
        self.city_combo.setEditable(True)

        self.industry_combo = QComboBox(self)
        self.industry_combo.setEditable(True)
        self.industry_combo.addItem("")
        self.industry_combo.addItems(INDUSTRIES)

        self.category_combo = QComboBox(self)
        self.category_combo.setEditable(True)
        self.category_combo.addItem("")
        self.category_combo.addItems(BUSINESS_CATEGORIES)

        self.company_edit = QLineEdit(self)
        self.company_edit.setPlaceholderText("Optional company name filter")
        self.website_edit = QLineEdit(self)
        self.website_edit.setPlaceholderText("https://company.com or domain.com")

        self.source_combo = QComboBox(self)
        self.source_combo.addItem("Configured Licensed Directory API", "configured_directory_api")
        self.source_combo.addItem("Direct Verified Business Website", "direct_website")

        self.max_results_spin = QSpinBox(self)
        self.max_results_spin.setRange(1, 500)
        self.max_results_spin.setValue(25)

        self.us_proxy_chk = QCheckBox(tr("domain.require_us_proxy"), self)

        grid.addWidget(QLabel(tr("country.country"), self), 0, 0)
        grid.addWidget(self.country_combo, 0, 1)
        grid.addWidget(QLabel(tr("country.state"), self), 0, 2)
        grid.addWidget(self.state_combo, 0, 3)
        grid.addWidget(QLabel(tr("country.city"), self), 0, 4)
        grid.addWidget(self.city_combo, 0, 5)

        grid.addWidget(QLabel(tr("country.industry"), self), 1, 0)
        grid.addWidget(self.industry_combo, 1, 1)
        grid.addWidget(QLabel(tr("country.category"), self), 1, 2)
        grid.addWidget(self.category_combo, 1, 3)
        grid.addWidget(QLabel(tr("country.company"), self), 1, 4)
        grid.addWidget(self.company_edit, 1, 5)

        grid.addWidget(QLabel(tr("country.website"), self), 2, 0)
        grid.addWidget(self.website_edit, 2, 1)
        grid.addWidget(QLabel(tr("country.source"), self), 2, 2)
        grid.addWidget(self.source_combo, 2, 3)
        grid.addWidget(QLabel(tr("country.max_results"), self), 2, 4)
        grid.addWidget(self.max_results_spin, 2, 5)

        grid.addWidget(self.us_proxy_chk, 3, 0, 1, 6)
        self.root_layout.addWidget(card)

        self.note_lbl = QLabel(tr("country.us_proxy_note"), self)
        self.note_lbl.setObjectName("MutedNote")
        self.note_lbl.setWordWrap(True)
        self.root_layout.addWidget(self.note_lbl)

        self.table = QTableWidget(0, 7, self)
        self.table.setHorizontalHeaderLabels(
            ["Email", "Company", "Domain", "Country", "State", "City", "Industry"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.root_layout.addWidget(self.table, 1)

        self._on_country_changed()
        self.retranslate()
        self.refresh_data()

    def retranslate(self) -> None:
        self.title_lbl.setText(tr("nav.country_finder"))
        self.subtitle_lbl.setText("US (50 states), CA, UK, AU, DE, FR, VN — address-verified")
        self.start_btn.setText(tr("btn.start"))
        self.note_lbl.setText(tr("country.us_proxy_note"))

    def _on_country_changed(self) -> None:
        country = str(self.country_combo.currentData() or "")
        self.state_combo.clear()
        self.city_combo.clear()
        self.state_combo.addItem("")
        if country == "United States":
            for code, name in US_STATES:
                self.state_combo.addItem(f"{name} ({code})", name)
            self.us_proxy_chk.setEnabled(True)
        else:
            self.us_proxy_chk.setChecked(False)

    def _on_state_changed(self, text: str) -> None:
        self.city_combo.clear()
        self.city_combo.addItem("")
        state_name = text.split(" (", 1)[0].strip()
        for city in US_MAJOR_CITIES.get(state_name, []):
            self.city_combo.addItem(city)

    def _on_start(self) -> None:
        country = str(self.country_combo.currentData() or "")
        state_raw = self.state_combo.currentText().strip()
        state = state_raw.split(" (", 1)[0].strip() if state_raw else ""
        params = {
            "country": country,
            "state": state,
            "city": self.city_combo.currentText().strip(),
            "industry": self.industry_combo.currentText().strip(),
            "category": self.category_combo.currentText().strip(),
            "company_name": self.company_edit.text().strip(),
            "website": self.website_edit.text().strip(),
            "domain": self.website_edit.text().strip(),
            "data_source": str(self.source_combo.currentData()),
            "max_results": self.max_results_spin.value(),
            "require_us_proxy": self.us_proxy_chk.isChecked(),
        }
        job_name = f"Country Finder: {country}" + (f" / {state}" if state else "")
        self.start_btn.setEnabled(False)
        self.state_banner.show_loading(f"Running {job_name}...")

        async def _run():
            job = await self.container.job_manager.create_job(
                job_type=JobType.COUNTRY_FINDER,
                name=job_name,
                params=params,
                total_items=params["max_results"],
            )
            return await self.container.job_manager.execute_job(job.id)

        self.runner.submit(
            _run,
            on_success=self._on_done,
            on_error=self._on_error,
            on_done=lambda: self.start_btn.setEnabled(True),
        )

    def _on_done(self, job) -> None:
        self.state_banner.clear_state()
        self.refresh_data()
        if job.status == "COMPLETED":
            self.notify(f"Country job #{job.id} completed: {job.found_count} email(s) saved.", "success")
        else:
            self.state_banner.show_error(job.last_error or f"Job {job.status}")
            self.notify(job.last_error or f"Job #{job.id} {job.status}", "warning")

    def _on_error(self, msg: str) -> None:
        self.state_banner.show_error(msg)
        self.notify(msg, "error")

    def refresh_data(self) -> None:
        country = str(self.country_combo.currentData() or "")
        paged = self.container.email_repo.list_paged(EmailFilter(country=country, page=1, page_size=50))
        if not paged.items:
            paged = self.container.email_repo.list_paged(EmailFilter(page=1, page_size=50))
        self.table.setRowCount(len(paged.items))
        for r, item in enumerate(paged.items):
            self.table.setItem(r, 0, QTableWidgetItem(item.email))
            self.table.setItem(r, 1, QTableWidgetItem(item.company))
            self.table.setItem(r, 2, QTableWidgetItem(item.domain))
            self.table.setItem(r, 3, QTableWidgetItem(item.country))
            self.table.setItem(r, 4, QTableWidgetItem(item.state))
            self.table.setItem(r, 5, QTableWidgetItem(item.city))
            self.table.setItem(r, 6, QTableWidgetItem(item.industry))
