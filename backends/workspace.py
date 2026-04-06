from __future__ import annotations

import asyncio
import fnmatch
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from deepagents.backends import CompositeBackend, FilesystemBackend, StateBackend

from ..config import AgentConfig
from ..memory.bootstrap import resolve_auto_memory_dir
from ..skills import resolve_skill_sources
from ..utils.paths import normalize_virtual_root

try:
    from deepagents.backends import StoreBackend
except ImportError:
    try:
        from deepagents.backends.store import StoreBackend  # type: ignore[no-redef]
    except ImportError:
        StoreBackend = None  # type: ignore[assignment,misc]

try:
    from deepagents.backends import LocalShellBackend
except ImportError:
    LocalShellBackend = None  # type: ignore[assignment,misc]

try:
    from deepagents.backends.protocol import FileDownloadResponse, FileUploadResponse
except ImportError:
    FileDownloadResponse = None  # type: ignore[assignment,misc]
    FileUploadResponse = None  # type: ignore[assignment,misc]


@dataclass(slots=True)
class WorkspacePathMapper:
    repo_root: Path
    virtual_root: str = '/workspace/'

    def __post_init__(self) -> None:
        self.repo_root = self.repo_root.resolve()
        self.virtual_root = normalize_virtual_root(self.virtual_root)

    def resolve_virtual_path(self, virtual_path: str) -> Path:
        normalized = virtual_path if virtual_path.startswith('/') else f'/{virtual_path}'
        if not normalized.startswith(self.virtual_root):
            raise ValueError(
                f'virtual path must start with {self.virtual_root}: {virtual_path}'
            )
        relative_path = normalized[len(self.virtual_root) :].lstrip('/')
        resolved = (self.repo_root / relative_path).resolve()
        try:
            resolved.relative_to(self.repo_root)
        except ValueError as exc:
            raise ValueError(
                f'virtual path escapes repository root: {virtual_path}'
            ) from exc
        return resolved

    def to_virtual_path(self, real_path: str | Path) -> str:
        resolved = Path(real_path).resolve()
        relative_path = resolved.relative_to(self.repo_root)
        suffix = str(relative_path).replace('\\', '/')
        if suffix == '.':
            return self.virtual_root
        return f'{self.virtual_root}{suffix}'

    def read_text(self, virtual_path: str, encoding: str = 'utf-8') -> str:
        return self.resolve_virtual_path(virtual_path).read_text(encoding=encoding)

    def write_text(
        self,
        virtual_path: str,
        content: str,
        encoding: str = 'utf-8',
    ) -> Path:
        destination = self.resolve_virtual_path(virtual_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding=encoding)
        return destination


class MemoryBackend:
    # TODO: MemoryBackend accesses StoreBackend._get_store() and _get_namespace()
    # which are private APIs. Consider requesting deepagents expose these as public,
    # or refactor to hold direct store/namespace references.

    def __init__(self, runtime: Any, config: AgentConfig, store_backend_cls: type[Any]) -> None:
        self.project_backend = store_backend_cls(
            runtime,
            namespace=lambda _ctx: (config.assistant_id, 'project'),
        )
        self.user_backend = store_backend_cls(
            runtime,
            namespace=lambda _ctx: (config.assistant_id, 'user', config.user_id),
        )
        self.file_backends = {
            '/project.md': self.project_backend,
            '/user.md': self.user_backend,
        }

    def _backend_for_path(self, path: str) -> Any:
        if path in self.file_backends:
            return self.file_backends[path]
        raise ValueError(f'Unsupported memory path: {path}')

    def _file_info(self, path: str) -> dict[str, Any]:
        backend = self._backend_for_path(path)
        store = backend._get_store()
        namespace = backend._get_namespace()
        item = store.get(namespace, path)
        content = item.value.get('content', []) if item is not None else []
        modified_at = item.value.get('modified_at', '') if item is not None else ''
        return {
            'path': path,
            'is_dir': False,
            'size': sum(len(line) for line in content),
            'modified_at': modified_at,
        }

    def ls_info(self, path: str) -> list[dict[str, Any]]:
        if path in {'', '/'}:
            return [self._file_info('/project.md'), self._file_info('/user.md')]
        return [self._file_info(path)]

    async def als_info(self, path: str) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self.ls_info, path)

    def read(self, file_path: str, offset: int = 0, limit: int = 2000) -> str:
        return self._backend_for_path(file_path).read(file_path, offset=offset, limit=limit)

    async def aread(self, file_path: str, offset: int = 0, limit: int = 2000) -> str:
        return await asyncio.to_thread(self.read, file_path, offset, limit)

    def grep_raw(
        self,
        pattern: str,
        path: str | None = None,
        glob: str | None = None,
    ) -> list[dict[str, Any]]:
        candidate_paths = ['/project.md', '/user.md']
        if path and path not in {'', '/'}:
            candidate_paths = [path]
        matches: list[dict[str, Any]] = []
        for candidate_path in candidate_paths:
            if glob and not fnmatch.fnmatch(candidate_path.lstrip('/'), glob):
                continue
            backend = self._backend_for_path(candidate_path)
            store = backend._get_store()
            namespace = backend._get_namespace()
            item = store.get(namespace, candidate_path)
            if item is None:
                continue
            for line_number, line in enumerate(item.value.get('content', []), start=1):
                if pattern in line:
                    matches.append(
                        {
                            'path': candidate_path,
                            'line': line_number,
                            'text': line,
                        }
                    )
        return matches

    async def agrep_raw(
        self,
        pattern: str,
        path: str | None = None,
        glob: str | None = None,
    ) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self.grep_raw, pattern, path, glob)

    def glob_info(self, pattern: str, path: str = '/') -> list[dict[str, Any]]:
        infos = self.ls_info(path)
        return [
            info
            for info in infos
            if fnmatch.fnmatch(info['path'].lstrip('/'), pattern)
        ]

    async def aglob_info(self, pattern: str, path: str = '/') -> list[dict[str, Any]]:
        return await asyncio.to_thread(self.glob_info, pattern, path)

    def write(self, file_path: str, content: str) -> Any:
        return self._backend_for_path(file_path).write(file_path, content)

    async def awrite(self, file_path: str, content: str) -> Any:
        return await asyncio.to_thread(self.write, file_path, content)

    def edit(
        self,
        file_path: str,
        old_string: str,
        new_string: str,
        replace_all: bool = False,
    ) -> Any:
        return self._backend_for_path(file_path).edit(
            file_path,
            old_string,
            new_string,
            replace_all=replace_all,
        )

    async def aedit(
        self,
        file_path: str,
        old_string: str,
        new_string: str,
        replace_all: bool = False,
    ) -> Any:
        return await asyncio.to_thread(
            self.edit,
            file_path,
            old_string,
            new_string,
            replace_all,
        )

    def download_files(self, paths: list[str]) -> list[Any]:
        responses: list[Any] = []
        for path in paths:
            try:
                backend = self._backend_for_path(path)
            except ValueError:
                responses.append(
                    FileDownloadResponse(path=path, content=None, error='invalid_path')
                )
                continue
            store = backend._get_store()
            namespace = backend._get_namespace()
            item = store.get(namespace, path)

            if item is None:
                responses.append(
                    FileDownloadResponse(path=path, content=None, error='file_not_found')
                )
                continue
            content_lines = item.value.get('content', [])
            content = '\n'.join(content_lines).encode('utf-8')
            responses.append(
                FileDownloadResponse(path=path, content=content, error=None)
            )
        return responses

    async def adownload_files(self, paths: list[str]) -> list[Any]:
        return await asyncio.to_thread(self.download_files, paths)

    def upload_files(self, files: list[tuple[str, bytes]]) -> list[Any]:
        responses: list[Any] = []
        for path, content in files:
            try:
                text = content.decode('utf-8')
                self.write(path, text)
            except (ValueError, UnicodeDecodeError):
                responses.append(FileUploadResponse(path=path, error='invalid_path'))
                continue
            responses.append(FileUploadResponse(path=path, error=None))
        return responses

    async def aupload_files(self, files: list[tuple[str, bytes]]) -> list[Any]:
        return await asyncio.to_thread(self.upload_files, files)


def build_execute_backend(config: AgentConfig) -> Any:
    if LocalShellBackend is None:
        raise RuntimeError('deepagents LocalShellBackend is not installed')
    return LocalShellBackend(
        root_dir=str(config.repo_root),
        virtual_mode=True,
        inherit_env=True,
    )


def build_workspace_backend(config: AgentConfig, runtime: Any) -> Any:
    routes: dict[str, Any] = {
        config.workspace_mount: FilesystemBackend(
            root_dir=str(config.repo_root),
            virtual_mode=True,
        )
    }
    if StoreBackend is not None:
        routes[config.memories_mount] = MemoryBackend(runtime, config, StoreBackend)
    if config.auto_memory_enabled:
        routes[config.auto_memory_mount] = FilesystemBackend(
            root_dir=str(resolve_auto_memory_dir(config)),
            virtual_mode=True,
        )
    for mount, root in resolve_skill_sources(config):
        routes[mount] = FilesystemBackend(
            root_dir=str(root),
            virtual_mode=True,
        )
    return CompositeBackend(
        default=StateBackend(runtime),
        routes=routes,
    )
