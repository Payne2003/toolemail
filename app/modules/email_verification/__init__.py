"""Email quality verification module (syntax, domain, DNS/MX, disposable, dedup, optional provider API)."""

from app.modules.email_verification.disposable import is_disposable_domain
from app.modules.email_verification.verifier import EmailVerificationResult, EmailVerifierService

__all__ = ["EmailVerificationResult", "EmailVerifierService", "is_disposable_domain"]
