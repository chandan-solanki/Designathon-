from pydantic import BaseModel


class MockUser(BaseModel):
    """Local dev-login seed data — see MockIdentityProvider (Sprint 8)."""

    id: str
    email: str
    display_name: str
    groups: list[str]


class UserContext(BaseModel):
    """The one type every IdentityProvider implementation produces, regardless
    of whether the token came from MockIdentityProvider or Entra ID. Retrieval
    and security-trimming code only ever depends on this type, never on how
    the identity was established."""

    user_id: str
    email: str
    groups: list[str]
