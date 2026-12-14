"""
@file backend/app/api/tool_shapes.py
@description The bodies of the /api/tools and /api/skills routes (Z3,
ADR-050): the tools by skill, their boundaries, the MCP servers, the trash
of deleted files and the imported SKILL.md skills, as STRUMENTI and SKILL
read them.
"""

from __future__ import annotations

from typing import Dict, List, Literal, Optional

from app.api.shapes import Shape
from app.core.runtime_config import Source

Risk = Literal["low", "medium", "high"]


class ToolInfo(Shape):
    name: str
    description: str
    risk: Risk
    requires_approval: bool
    network: bool
    filesystem: bool
    modifies_files: bool
    # The output is third-party content (web, files, MCP, imported skills).
    untrusted_output: bool
    enabled: bool


class SkillGroup(Shape):
    name: str
    description: str
    version: str
    source: Literal["builtin", "imported", "mcp"]
    tools: List[ToolInfo]


class ToolSelection(Shape):
    """Only the tools closest to the request reach the model (AEHUB_TOOL_SELECTION)."""

    enabled: bool
    top_k: int
    tools: int
    active: bool


class Directory(Shape):
    path: str
    exists: bool
    # "working": AEHUB_ALLOWED_DIRS, set at start; "agent": a folder the owner chose (F11).
    kind: Literal["working", "agent"]


class Boundaries(Shape):
    directories: List[Directory]
    api_hosts: List[str]
    mcp_servers: List[str]


class McpServerStatus(Shape):
    """What the last connection to an allowed MCP server found."""

    url: str
    name: str
    # login: the server wants an OAuth sign-in (ADR-086).
    state: Literal["waiting", "connected", "login", "error"]
    tools: List[str]
    error: Optional[str]
    checked_at: Optional[str]
    # A token for its host is in the keyring (AEHUB_MCP_TOKENS).
    token: bool
    # Signed in with OAuth: its tokens are kept (ADR-086).
    signed_in: bool
    # The MCP version agreed with the server: "2026-07-28" (stateless,
    # discovered) or an older one after the initialize handshake (ADR-097).
    protocol: Optional[str] = None


class McpView(Shape):
    servers: List[McpServerStatus]
    # The risks the owner lowered (AEHUB_MCP_TOOL_RISK); any other MCP tool is high.
    risk: Dict[str, Risk]


class McpRefreshed(Shape):
    servers: List[McpServerStatus]


class PythonWithoutDocker(Shape):
    # ADR-095: Python in WebAssembly when Docker cannot run it (the desktop app).
    available: bool
    # The runtime is downloaded on the first call; False until then.
    downloaded: bool
    python: str
    memory_mb: int


class SandboxStatus(Shape):
    docker: bool
    # ADR-094: service (the Compose sandbox service), ready, not_running
    # (Docker installed, its engine stopped), not_installed (tools not offered).
    state: Literal["service", "ready", "not_running", "not_installed"]
    image: str
    memory_limit: str
    network: bool
    python_without_docker: PythonWithoutDocker


class ToolsView(Shape):
    skills: List[SkillGroup]
    # Every name in AEHUB_DISABLED_TOOLS, also of tools no longer registered.
    disabled: List[str]
    selection: ToolSelection
    boundaries: Boundaries
    mcp: McpView
    sandbox: SandboxStatus
    sources: Dict[str, Source]


class TrashItem(Shape):
    id: str
    original: str
    deleted_at: str
    kind: Literal["file", "folder"]
    size: int


class Trash(Shape):
    # How long a deleted file is kept before it goes for good.
    days: int
    items: List[TrashItem]


class Restored(Shape):
    restored: str


class TrashRemoved(Shape):
    removed: str


class TrashEmptied(Shape):
    # How many items went.
    removed: int


SkillWarning = Literal[
    "download_and_run",
    "encoded_payload",
    "instruction_override",
    "secrets",
    "bundled_files",
    "external_links",
]


class ImportedSkill(Shape):
    """An imported SKILL.md skill, without its text."""

    id: str
    name: str
    description: str
    # The https link it came from, or "file:<name>".
    source: str
    sha256: str
    warnings: List[SkillWarning]
    enabled: bool
    chars: int
    created_at: Optional[str]
    updated_at: Optional[str]


class ImportedSkillDetail(ImportedSkill):
    content: str


class SkillImported(ImportedSkillDetail):
    # A skill with the same name was replaced.
    replaced: bool
    # False when the very same text was imported again.
    changed: bool


class ImportedSkills(Shape):
    skills: List[ImportedSkill]
    max_chars: int


class SkillRemoved(Shape):
    deleted: str


class InstalledAppView(Shape):
    # As the system's menu shows it, and the shortcut or .desktop file that opens it.
    name: str
    target: str


class InstalledApps(Shape):
    # False where ÆHub cannot open the computer's apps (in a container).
    available: bool
    apps: List[InstalledAppView]

