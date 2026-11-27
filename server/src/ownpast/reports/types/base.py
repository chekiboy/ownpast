from datetime import datetime
from typing import Annotated, Any

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    PlainSerializer,
    StringConstraints,
    WithJsonSchema,
    field_validator,
)

BODY_VERSION = 1

Text = Annotated[str, StringConstraints(min_length=1)]


def _atom(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


AtomDatetime = Annotated[
    AwareDatetime,
    PlainSerializer(_atom, return_type=str),
    WithJsonSchema({"type": "string", "format": "date-time"}),
]


class Strict(BaseModel):
    """A field the skill does not ask for is refused, so nothing is invented or misspelled silently."""

    model_config = ConfigDict(extra="forbid")


class NumberedRows(Strict):
    @field_validator("rows", check_fields=False)
    @classmethod
    def _numbers_are_unique(cls, rows: list[Any]) -> list[Any]:
        numbers = [row.n for row in rows]
        if len(numbers) != len(set(numbers)):
            raise ValueError("row numbers must be unique")
        return rows
