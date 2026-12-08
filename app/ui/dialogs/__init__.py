"""Application modal dialogs."""

from app.ui.dialogs.confirm_dialog import EmailDetailDialog, confirm_action
from app.ui.dialogs.login_dialog import LoginDialog
from app.ui.dialogs.proxy_dialog import ProxyDialog

__all__ = ["EmailDetailDialog", "LoginDialog", "ProxyDialog", "confirm_action"]
