class NotFoundError(Exception):
    pass


class InvalidInputError(Exception):
    """Input that passed schema validation but breaks a service rule, keyed by field name."""

    def __init__(self, fields: dict[str, str]) -> None:
        super().__init__(fields)
        self.fields = fields


class ConflictError(Exception):
    """The request clashes with data that already exists, for example a taken e-mail."""
