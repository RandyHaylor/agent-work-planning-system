"""evidence_capture: the local client captures commits, files at a commit, command runs and an agent's own words, and
stores each as a reference copy with the quote key (roadmap step 11, build log #150). `fakes` stays a separate
test-support submodule."""
from .command_executor import SubprocessCommandExecutor
from .evidence_capture import EvidenceCapture
from .git_repository import SubprocessGit
from .interface import EvidenceCaptureInterface
from .production_ports import ApiCapturingAgent, ApiEvidenceServer, RegistryAgentSessions
from .types import AgentSession, CapturedEvidence

__all__ = ["AgentSession", "ApiCapturingAgent", "ApiEvidenceServer", "CapturedEvidence", "EvidenceCapture",
           "EvidenceCaptureInterface", "RegistryAgentSessions", "SubprocessCommandExecutor", "SubprocessGit"]
