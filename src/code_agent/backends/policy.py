from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from deepagents.backends.protocol import SandboxBackendProtocol

from ..config import AgentConfig
from ..memory.bootstrap import resolve_auto_memory_dir
from ..skills import resolve_skill_sources
from ..utils.paths import normalize_virtual_root
from .workspace import (
    WorkspacePathMapper,
    build_execute_backend,
    build_workspace_backend,
)


def _normalize_relative_path(path: Path, repo_root: Path) -> str:
    relative = path.relative_to(repo_root)
    return str(relative).replace("\\", "/")


CONVERSATION_HISTORY_MOUNT = normalize_virtual_root('/conversation_history/')


@dataclass(slots=True)
class PolicyRules:
    workspace_mapper: WorkspacePathMapper
    auto_memory_mapper: WorkspacePathMapper
    memories_mount: str
    skill_mappers: tuple[WorkspacePathMapper, ...]
    internal_state_mounts: tuple[str, ...]
    blocked_command_patterns: tuple[re.Pattern[str], ...]

    def _normalize_virtual_path(self, file_path: str) -> str:
        return file_path if file_path.startswith("/") else f"/{file_path}"

    def classify_path(self, file_path: str) -> str:
        normalized = self._normalize_virtual_path(file_path)
        if normalized.startswith(self.memories_mount):
            return "memory"
        if any(
            normalized == mount.rstrip("/") or normalized.startswith(mount)
            for mount in self.internal_state_mounts
        ):
            return "state"
        if normalized.startswith(self.auto_memory_mapper.virtual_root):
            # Resolve to validate the path doesn't escape the mount root
            self.auto_memory_mapper.resolve_virtual_path(normalized)
            return "auto_memory"
        for mapper in self.skill_mappers:
            if normalized.startswith(mapper.virtual_root):
                mapper.resolve_virtual_path(normalized)
                return "skill"
        if normalized.startswith(self.workspace_mapper.virtual_root):
            # Resolve to validate the path doesn't escape the mount root
            self.workspace_mapper.resolve_virtual_path(normalized)
            return "workspace"
        raise PermissionError(f"path is outside allowed mounts: {file_path}")

    def requires_approval(self, file_path: str) -> bool:
        """Check if a path write requires explicit human approval."""
        normalized = self._normalize_virtual_path(file_path)
        if normalized == self.memories_mount + "project.md":
            return True
        return False

    def assert_read_allowed(self, file_path: str) -> None:
        self.classify_path(file_path)

    def assert_write_allowed(self, file_path: str) -> None:
        path_type = self.classify_path(file_path)
        if path_type == "skill":
            raise PermissionError("skill mounts are read-only")
        if path_type != "workspace":
            return

        resolved = self.workspace_mapper.resolve_virtual_path(file_path)
        relative = _normalize_relative_path(resolved, self.workspace_mapper.repo_root)
        basename = resolved.name

        if relative == "AGENTS.md":
            raise PermissionError("AGENTS.md is read-only")
        if relative == ".git" or relative.startswith(".git/"):
            raise PermissionError("writes to .git are blocked")
        if basename.startswith(".env"):
            raise PermissionError("writes to .env* files are blocked")
        if basename.endswith((".pem", ".key")):
            raise PermissionError("writes to likely secret key files are blocked")

    def assert_execute_allowed(self, command: str) -> None:
        for pattern in self.blocked_command_patterns:
            if pattern.search(command):
                raise PermissionError(f"blocked shell command: {command}")


class PolicyBackend(SandboxBackendProtocol):
    def __init__(
        self,
        inner: Any,
        rules: PolicyRules,
        execute_backend: Any,
    ) -> None:
        self.inner = inner
        self.rules = rules
        self.execute_backend = execute_backend

    def read(self, file_path: str, *args: Any, **kwargs: Any) -> Any:
        self.rules.assert_read_allowed(file_path)
        return self.inner.read(file_path, *args, **kwargs)

    async def aread(self, file_path: str, *args: Any, **kwargs: Any) -> Any:
        self.rules.assert_read_allowed(file_path)
        return await self.inner.aread(file_path, *args, **kwargs)

    def write(self, file_path: str, *args: Any, **kwargs: Any) -> Any:
        self.rules.assert_write_allowed(file_path)
        return self.inner.write(file_path, *args, **kwargs)

    async def awrite(self, file_path: str, *args: Any, **kwargs: Any) -> Any:
        self.rules.assert_write_allowed(file_path)
        return await self.inner.awrite(file_path, *args, **kwargs)

    def edit(self, file_path: str, *args: Any, **kwargs: Any) -> Any:
        self.rules.assert_write_allowed(file_path)
        return self.inner.edit(file_path, *args, **kwargs)

    async def aedit(self, file_path: str, *args: Any, **kwargs: Any) -> Any:
        self.rules.assert_write_allowed(file_path)
        return await self.inner.aedit(file_path, *args, **kwargs)

    def ls_info(self, path: str) -> Any:
        self.rules.assert_read_allowed(
            path if path != "/" else self.rules.workspace_mapper.virtual_root
        )
        return self.inner.ls_info(path)

    async def als_info(self, path: str) -> Any:
        self.rules.assert_read_allowed(
            path if path != "/" else self.rules.workspace_mapper.virtual_root
        )
        return await self.inner.als_info(path)

    def grep_raw(
        self, pattern: str, path: str | None = None, glob: str | None = None
    ) -> Any:
        if path is not None:
            self.rules.assert_read_allowed(
                path if path != "/" else self.rules.workspace_mapper.virtual_root
            )
        return self.inner.grep_raw(pattern, path, glob)

    async def agrep_raw(
        self,
        pattern: str,
        path: str | None = None,
        glob: str | None = None,
    ) -> Any:
        if path is not None:
            self.rules.assert_read_allowed(
                path if path != "/" else self.rules.workspace_mapper.virtual_root
            )
        return await self.inner.agrep_raw(pattern, path, glob)

    def glob_info(self, pattern: str, path: str = "/") -> Any:
        self.rules.assert_read_allowed(
            path if path != "/" else self.rules.workspace_mapper.virtual_root
        )
        return self.inner.glob_info(pattern, path)

    async def aglob_info(self, pattern: str, path: str = "/") -> Any:
        self.rules.assert_read_allowed(
            path if path != "/" else self.rules.workspace_mapper.virtual_root
        )
        return await self.inner.aglob_info(pattern, path)

    def upload_files(self, files: list[tuple[str, bytes]]) -> Any:
        for path, _content in files:
            self.rules.assert_write_allowed(path)
        return self.inner.upload_files(files)

    async def aupload_files(self, files: list[tuple[str, bytes]]) -> Any:
        for path, _content in files:
            self.rules.assert_write_allowed(path)
        return await self.inner.aupload_files(files)

    def download_files(self, paths: list[str]) -> Any:
        for path in paths:
            self.rules.assert_read_allowed(path)
        return self.inner.download_files(paths)

    async def adownload_files(self, paths: list[str]) -> Any:
        for path in paths:
            self.rules.assert_read_allowed(path)
        return await self.inner.adownload_files(paths)

    @property
    def id(self) -> str:
        return self.execute_backend.id

    def execute(self, command: str, *, timeout: int | None = None) -> Any:
        self.rules.assert_execute_allowed(command)
        return self.execute_backend.execute(command, timeout=timeout)

    async def aexecute(self, command: str, *, timeout: int | None = None) -> Any:
        self.rules.assert_execute_allowed(command)
        return await self.execute_backend.aexecute(command, timeout=timeout)

    _KNOWN_SAFE_ATTRS = frozenset({
        'status', 'info', 'health', 'close', 'aclose',
        'supports', 'capabilities',
    })

    def __getattr__(self, name: str) -> Any:
        if name not in self._KNOWN_SAFE_ATTRS:
            import warnings
            warnings.warn(
                f'PolicyBackend: proxying unchecked attribute {name!r} to inner backend. '
                'If this is a file operation, add a policy check.',
                stacklevel=2,
            )
        return getattr(self.inner, name)


def _compile_blocked_command_patterns() -> tuple[re.Pattern[str], ...]:
    raw_patterns = (
        r"(^|\s)sudo(\s|$)",
        r"rm\s+-rf\s+/",
        r"chmod\s+-R\s+777(\s|$)",
        r"curl\b[^|]*\|\s*(sh|bash)\b",
        r"(^|\s)git\s+hash-object(\s|$)",
        r"(^|\s)git\s+update-ref(\s|$)",
    )
    return tuple(re.compile(pattern) for pattern in raw_patterns)


def build_policy_rules(config: AgentConfig) -> PolicyRules:
    return PolicyRules(
        workspace_mapper=WorkspacePathMapper(
            repo_root=config.repo_root,
            virtual_root=config.workspace_mount,
        ),
        auto_memory_mapper=WorkspacePathMapper(
            repo_root=resolve_auto_memory_dir(config),
            virtual_root=config.auto_memory_mount,
        ),
        memories_mount=config.memories_mount,
        skill_mappers=tuple(
            WorkspacePathMapper(repo_root=root, virtual_root=mount)
            for mount, root in resolve_skill_sources(config)
        ),
        internal_state_mounts=(CONVERSATION_HISTORY_MOUNT,),
        blocked_command_patterns=_compile_blocked_command_patterns(),
    )


def build_policy_backend(config: AgentConfig) -> Callable[[Any], Any]:
    rules = build_policy_rules(config)

    def backend_factory(runtime: Any) -> Any:
        backend = build_workspace_backend(config, runtime)
        execute_backend = build_execute_backend(config)
        return PolicyBackend(
            inner=backend,
            rules=rules,
            execute_backend=execute_backend,
        )

    return backend_factory
