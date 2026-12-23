from typing import Any


class DomainError(Exception):
    """Base application exception translated to structured HTTP JSON responses."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class NotFoundError(DomainError):
    def __init__(self, message: str = "请求的资源不存在", details: dict[str, Any] | None = None):
        super().__init__(code="not_found", message=message, status_code=404, details=details)


class UnauthorizedError(DomainError):
    def __init__(self, message: str = "未授权访问", details: dict[str, Any] | None = None):
        super().__init__(code="unauthorized", message=message, status_code=401, details=details)


class ForbiddenError(DomainError):
    def __init__(self, message: str = "无权限执行该操作", details: dict[str, Any] | None = None):
        super().__init__(code="forbidden", message=message, status_code=403, details=details)


class RevisionConflictError(DomainError):
    def __init__(
        self,
        message: str = "聚会条件已被更新，请刷新到最新状态后重试",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            code="revision_conflict",
            message=message,
            status_code=409,
            details=details,
        )


class RateLimitExceededError(DomainError):
    def __init__(
        self,
        message: str = "请求过于频繁，请稍后再试",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            code="rate_limit_exceeded",
            message=message,
            status_code=429,
            details=details,
        )


class ExternalProviderError(DomainError):
    def __init__(
        self,
        message: str = "外部服务暂时不可用",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            code="external_provider_error",
            message=message,
            status_code=502,
            details=details,
        )


class ValidationDomainError(DomainError):
    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(code="validation_error", message=message, status_code=422, details=details)
