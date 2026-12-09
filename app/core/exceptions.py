"""Domain errors and their translation to HTTP status codes.

Class names and codes are in English. The messages are in Danish, because the
people who read them are caseworkers.
"""


class KleFindError(Exception):
    """Base class for all domain errors in KLE-Find."""

    status_code: int = 500
    code: str = "internal_error"


class NotFoundError(KleFindError):
    """No KLE element with the given number exists."""

    status_code = 404
    code = "not_found"


class CprFoundError(KleFindError):
    """The text contains CPR numbers and must not be sent on.

    Carries only the count and the positions, never the numbers themselves.
    """

    status_code = 422
    code = "cpr_found"

    def __init__(self, finding_count: int, positions: list[tuple[int, int]]) -> None:
        self.finding_count = finding_count
        self.positions = positions
        super().__init__(
            f"Teksten indeholder {finding_count} mulige CPR-numre og blev ikke sendt videre. "
            "Fjern dem og prøv igen."
        )


class UnsupportedFileTypeError(KleFindError):
    """The file type is not supported."""

    status_code = 415
    code = "unsupported_file_type"


class TooLargeError(KleFindError):
    """The file or the text exceeds the allowed size."""

    status_code = 413
    code = "too_large"


class UnreadableDocumentError(KleFindError):
    """The file has the right type but its content cannot be read."""

    status_code = 422
    code = "unreadable_document"


class LoadInProgressError(KleFindError):
    """A KLE load is already running."""

    status_code = 409
    code = "load_in_progress"


class LlmUnavailableError(KleFindError):
    """The chat needs the LLM, and it is switched off or has no key."""

    status_code = 503
    code = "llm_unavailable"

    def __init__(self) -> None:
        super().__init__("KI-chatten er ikke tilgængelig lige nu. Forslagene virker stadig.")
