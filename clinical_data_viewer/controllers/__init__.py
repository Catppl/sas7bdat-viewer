"""Controllers coordinating UI workflows and their domain engines.

The public names remain compatible, but imports are lazy so importing the
workspace controller does not eagerly import the optional analysis graph.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .analysis_controller import AnalysisController
    from .workspace_controller import WorkspaceController

__all__ = ["AnalysisController", "WorkspaceController"]


def __getattr__(name: str):
    if name == "AnalysisController":
        from .analysis_controller import AnalysisController

        return AnalysisController
    if name == "WorkspaceController":
        from .workspace_controller import WorkspaceController

        return WorkspaceController
    raise AttributeError(name)
