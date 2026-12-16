"""Expose editable project state to the browser workspace."""

from core.application.workspace.artifact_editor import ArtifactEditorService
from core.application.workspace.compare_service import ArtifactCompareService
from core.application.workspace.final_script_editor import (
    FinalScriptEditorService,
)
from core.application.workspace.outline_editor import OutlineEditorService
from core.application.workspace.scene_editor import SceneEditorService
from core.application.workspace.scene_identity import SceneIdentityService
from core.application.workspace.scene_script_editor import (
    SceneScriptEditorService,
)
from core.application.workspace.topic_workspace_service import (
    TopicWorkspaceService,
)

__all__ = [
    "ArtifactCompareService",
    "ArtifactEditorService",
    "FinalScriptEditorService",
    "OutlineEditorService",
    "SceneEditorService",
    "SceneIdentityService",
    "SceneScriptEditorService",
    "TopicWorkspaceService",
]
