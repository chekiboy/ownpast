from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from ownpast.config import IDENTITY_ID, IDENTITY_NAME

Language = Literal["en", "hu"]
OpenWith = Annotated[str, StringConstraints(pattern=f"^(last|{IDENTITY_NAME})$")]
IdentityId = Annotated[str, StringConstraints(pattern=IDENTITY_ID.pattern)]


class IdentityPreferences(BaseModel):
    open_with: OpenWith = Field(
        default="last", description='The identity the app opens with: "last", the one used last, or a fixed one.'
    )
    last: str | None = Field(default=None, description="The identity chosen last in the app; null before the first.")
    agents: dict[str, str] = Field(
        default_factory=dict,
        description="An identity's own Claude Code config dir: a session of that identity starts claude with it,"
        " ownpast's plugin and the identity's token.",
    )


class Preferences(BaseModel):
    """What the UI remembers, in one file per instance."""

    language: Language = "en"
    identity: IdentityPreferences = Field(default_factory=IdentityPreferences)


class IdentityPatch(BaseModel):
    open_with: OpenWith | None = None
    last: IdentityId | None = None
    agents: dict[IdentityId, str] | None = Field(default=None, description="An empty path takes an agent config off.")


class PreferencesPatch(BaseModel):
    language: Language | None = None
    identity: IdentityPatch | None = None
