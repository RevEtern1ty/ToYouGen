"""Define versioned content, drafts, approval records and dependency state."""

from core.domain.artifacts.approval import (
    ApprovalPointer,
    ApprovalSource,
    ApprovalTargetKind,
)
from core.domain.artifacts.draft import ArtifactDraft, DraftValidationState
from core.domain.artifacts.errors import (
    ArtifactConflictError,
    ArtifactError,
    ArtifactIntegrityError,
    UnsupportedArtifactSchemaError,
)
from core.domain.artifacts.revision import (
    ArtifactContentReference,
    ArtifactKind,
    ArtifactRef,
    ArtifactRevision,
    ArtifactSource,
    ArtifactStatus,
    RevisionMetadata,
    RevisionSource,
    calculate_content_sha256,
)
from core.domain.artifacts.stale import (
    StaleReason,
    StaleState,
    stale_reason_from_metadata,
)

__all__ = [
    "ApprovalPointer",
    "ApprovalSource",
    "ApprovalTargetKind",
    "ArtifactConflictError",
    "ArtifactContentReference",
    "ArtifactDraft",
    "ArtifactError",
    "ArtifactIntegrityError",
    "ArtifactKind",
    "ArtifactRef",
    "ArtifactRevision",
    "ArtifactSource",
    "ArtifactStatus",
    "DraftValidationState",
    "RevisionMetadata",
    "RevisionSource",
    "StaleReason",
    "StaleState",
    "UnsupportedArtifactSchemaError",
    "calculate_content_sha256",
    "stale_reason_from_metadata",
]
