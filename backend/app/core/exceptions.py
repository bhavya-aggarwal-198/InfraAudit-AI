"""Domain exceptions for InfraAudit AI."""


class InfraAuditError(Exception):
    """Base exception for all domain errors."""

    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(self, message: str, detail: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail


class NotFoundError(InfraAuditError):
    status_code = 404
    error_code = "NOT_FOUND"


class ValidationError(InfraAuditError):
    status_code = 400
    error_code = "VALIDATION_ERROR"


class SecurityError(InfraAuditError):
    status_code = 403
    error_code = "SECURITY_ERROR"


class DuplicateDocumentError(InfraAuditError):
    status_code = 409
    error_code = "DUPLICATE_DOCUMENT"


class AuditConflictError(InfraAuditError):
    status_code = 409
    error_code = "AUDIT_CONFLICT"


class IngestionError(InfraAuditError):
    status_code = 422
    error_code = "INGESTION_ERROR"
