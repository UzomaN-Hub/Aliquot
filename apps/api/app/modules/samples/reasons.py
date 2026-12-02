from enum import StrEnum


class RejectionReason(StrEnum):
    """Why a sample can't be used (FLOWS §4.1). The database CHECK keeps the same list."""

    HAEMOLYSED = "haemolysed"
    CLOTTED = "clotted"
    INSUFFICIENT = "insufficient"
    WRONG_CONTAINER = "wrong_container"
    UNLABELLED = "unlabelled"
    OTHER = "other"
