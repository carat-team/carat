class NotFoundError(Exception):
    pass


class PhotoObjectMissingError(Exception):
    """Photo metadata exists but object storage no longer has the file."""


class InvalidInputError(Exception):
    """Input that passed schema validation but breaks a service rule, keyed by field name."""

    def __init__(self, fields: dict[str, str]) -> None:
        super().__init__(fields)
        self.fields = fields


class AuthenticationError(Exception):
    """The caller did not prove who they are: no credentials, wrong ones, or an expired token."""


class PermissionDeniedError(Exception):
    """The caller is known but may not do this."""


class ConflictError(Exception):
    """The request clashes with data that already exists, for example a taken e-mail."""


class RateLimitExceededError(Exception):
    """Too many attempts in a short time; retry_after is the wait in whole seconds."""

    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.retry_after = retry_after
