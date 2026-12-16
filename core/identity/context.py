"""Stable owner identity, kept separate from conversational memory.

Read-only: nothing in core.memory can change it.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from ..memory.permissions import MemoryAccess, MemoryPermissionError

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "config/delta.identity.json"


class IdentityError(ValueError):
    pass


@dataclass(frozen=True)
class IdentityContext:
    owner_id: str  # supplied by the caller; the config defines no ID
    owner_name: str
    assistant_name: str
    organization: str
    purpose: str
    languages: tuple
    personality: tuple
    consciousness_claim: bool

    def to_dict(self) -> dict:
        data = asdict(self)
        data["languages"] = list(self.languages)
        data["personality"] = list(self.personality)
        return data


def load_identity(owner_id: str, path=DEFAULT_CONFIG) -> IdentityContext:
    """Only stable fields are read; build/model status is ignored."""
    if not isinstance(owner_id, str) or not owner_id.strip():
        raise IdentityError("owner_id must be a non-empty string.")
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        project, identity = data["project"], data["identity"]
        context = IdentityContext(
            owner_id=owner_id,
            owner_name=project["owner"],
            assistant_name=project["name"],
            organization=project["organization"],
            purpose=identity["purpose"],
            languages=tuple(identity["primary_languages"]),
            personality=tuple(identity["personality"]),
            consciousness_claim=identity["consciousness_claim"],
        )
    except (OSError, ValueError, KeyError, TypeError):
        raise IdentityError("Identity configuration cannot be loaded.") from None
    texts = (context.owner_name, context.assistant_name,
             context.organization, context.purpose,
             *context.languages, *context.personality)
    if not all(isinstance(t, str) and t.strip() for t in texts):
        raise IdentityError("Identity fields must be non-empty strings.")
    if type(context.consciousness_claim) is not bool:
        raise IdentityError("consciousness_claim must be a boolean.")
    return context


def identity_for(context: IdentityContext, access: MemoryAccess) -> dict:
    access.assert_authenticated()
    if access.owner_id != context.owner_id or not (
        access.is_owner or access.can_read_identity
    ):
        raise MemoryPermissionError("Not permitted to read identity.")
    return context.to_dict()
