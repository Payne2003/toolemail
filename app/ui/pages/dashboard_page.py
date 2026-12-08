"""01. Dashboard Overview page displaying all 10 live KPIs and Country/Time charts."""

from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from app.config.i18n import tr
from app.ui.pages.base_page import BasePage
from app.ui.widgets.charts import BarChartWidget, LineChartWidget
from app.ui.widgets.empty_state import StateOverlayWidget
from app.ui.widgets.stat_card import StatCard


class DashboardPage(BasePage):
    """Real-time analytics dashboard powered exclusively by persisted database metrics."""

    def __init__(self, container, runner, notify, parent=None) -> None:
        super().__init__(container, runner, notify, parent)

        self.refresh_btn = QPushButton(tr("btn.refresh"), self)
        self.refresh_btn.clicked.connect(self.refresh_data)
        self.header_row.addWidget(self.refresh_btn)

        self.state_banner = StateOverlayWidget(self)
        self.root_layout.addWidget(self.state_banner)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(14)

        grid = QGridLayout()
        grid.setSpacing(12)
        self._cards: dict[str, StatCard] = {
            "total_emails": StatCard(tr("kpi.total_emails"), "0", "#6366F1"),
            "total_domains": StatCard(tr("kpi.total_domains"), "0", "#38BDF8"),
            "total_companies": StatCard(tr("kpi.total_companies"), "0", "#8B5CF6"),
            "checked_emails": StatCard(tr("kpi.verified_emails"), "0", "#10B981"),
            "unverified_emails": StatCard(tr("kpi.unverified_emails"), "0", "#F59E0B"),
            "duplicate_emails": StatCard(tr("kpi.duplicate_emails"), "0", "#F97316"),
            "online_proxies": StatCard(tr("kpi.online_proxies"), "0", "#10B981"),
            "error_proxies": StatCard(tr("kpi.error_proxies"), "0", "#EF4444"),
            "running_jobs": StatCard(tr("kpi.running_jobs"), "0", "#38BDF8"),
            "completed_jobs": StatCard(tr("kpi.completed_jobs"), "0", "#22C55E"),
        }
        for idx, card in enumerate(self._cards.values()):
            grid.addWidget(card, idx // 5, idx % 5)
        body_layout.addLayout(grid)

        charts_row = QHBoxLayout()
        charts_row.setSpacing(12)
        self.country_chart = BarChartWidget(tr("chart.by_country"), self)
        self.time_chart = LineChartWidget(tr("chart.over_time"), self)
        charts_row.addWidget(self.country_chart, 1)
        charts_row.addWidget(self.time_chart, 1)
        body_layout.addLayout(charts_row)
        body_layout.addStretch()

        scroll.setWidget(body)
        self.root_layout.addWidget(scroll, 1)

        self.retranslate()
        self.refresh_data()

    def retranslate(self) -> None:
        self.title_lbl.setText(tr("nav.dashboard"))
        self.subtitle_lbl.setText(tr("app.subtitle"))
        self.refresh_btn.setText(tr("btn.refresh"))
        self._cards["total_emails"].set_title(tr("kpi.total_emails"))
        self._cards["total_domains"].set_title(tr("kpi.total_domains"))
        self._cards["total_companies"].set_title(tr("kpi.total_companies"))
        self._cards["checked_emails"].set_title(tr("kpi.verified_emails"))
        self._cards["unverified_emails"].set_title(tr("kpi.unverified_emails"))
        self._cards["duplicate_emails"].set_title(tr("kpi.duplicate_emails"))
        self._cards["online_proxies"].set_title(tr("kpi.online_proxies"))
        self._cards["error_proxies"].set_title(tr("kpi.error_proxies"))
        self._cards["running_jobs"].set_title(tr("kpi.running_jobs"))
        self._cards["completed_jobs"].set_title(tr("kpi.completed_jobs"))
        self.country_chart.set_title(tr("chart.by_country"))
        self.time_chart.set_title(tr("chart.over_time"))

    def refresh_data(self) -> None:
        try:
            m = self.container.email_repo.dashboard_metrics()
            self._cards["total_emails"].set_value(m.total_emails)
            self._cards["total_domains"].set_value(m.total_domains)
            self._cards["total_companies"].set_value(m.total_companies)
            self._cards["checked_emails"].set_value(m.checked_emails)
            self._cards["unverified_emails"].set_value(m.unverified_emails)
            self._cards["duplicate_emails"].set_value(m.duplicate_emails)
            self._cards["online_proxies"].set_value(m.online_proxies)
            self._cards["error_proxies"].set_value(m.error_proxies)
            self._cards["running_jobs"].set_value(m.running_jobs)
            self._cards["completed_jobs"].set_value(m.completed_jobs)
            self.country_chart.set_data(m.by_country)
            self.time_chart.set_data(m.over_time)
            if m.total_emails == 0 and m.online_proxies == 0 and m.completed_jobs == 0:
                self.state_banner.show_empty(tr("state.empty"))
            else:
                self.state_banner.clear_state()
        except Exception as exc:  # noqa: BLE001
            self.state_banner.show_error(str(exc))
