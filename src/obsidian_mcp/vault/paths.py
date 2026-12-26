"""Safe path resolution for Obsidian vault operations."""

from pathlib import Path, PureWindowsPath

from obsidian_mcp.errors import VaultPathError


class VaultPathResolver:
    """Resolve user-provided vault-relative paths safely."""

    def __init__(self, vault_path: Path) -> None:
        self.vault_path = vault_path.resolve()

    def resolve_note_path(self, relative_path: str | Path) -> Path:
        """Resolve a vault-relative note path, adding `.md` when missing."""
        path_text = str(relative_path)
        if Path(path_text).suffix:
            return self.resolve_relative_path(path_text)
        return self.resolve_relative_path(f"{path_text}.md")

    def resolve_file_path(self, relative_path: str | Path) -> Path:
        """Resolve a vault-relative file path without appending ``.md``."""
        path_text = str(relative_path).strip()
        resolved = self.resolve_relative_path(path_text)
        if resolved == self.vault_path:
            raise VaultPathError("File path must not refer to the vault root.")
        return resolved

    def resolve_relative_path(self, relative_path: str | Path) -> Path:
        """Resolve a vault-relative path and reject paths outside the vault."""
        path_text = str(relative_path).strip()
        if not path_text:
            raise VaultPathError("Path must not be empty.")
        if "\x00" in path_text:
            raise VaultPathError("Path must not contain NUL bytes.")

        path = Path(path_text)
        win_path = PureWindowsPath(path_text)
        # `Path("C:/x").is_absolute()` is False on Linux/macOS, so also test Windows rules —
        # a vault synced between machines must reject the same paths everywhere.
        # Similarly, check `PureWindowsPath.parts` so `a\..\..\b` is caught on POSIX.
        if path.is_absolute() or win_path.is_absolute() or path_text.startswith("//"):
            raise VaultPathError("Path must be relative to the vault.")
        if any(part == ".." for part in path.parts) or any(part == ".." for part in win_path.parts):
            raise VaultPathError("Path must not contain parent traversal.")

        resolved_path = (self.vault_path / path_text.replace("\\", "/")).resolve()
        if not resolved_path.is_relative_to(self.vault_path):
            raise VaultPathError("Path resolves outside the vault.")
        return resolved_path

    def to_vault_relative(self, path: Path) -> str:
        """Return a normalized POSIX-style vault-relative path."""
        resolved_path = path.resolve()
        if not resolved_path.is_relative_to(self.vault_path):
            raise VaultPathError("Path resolves outside the vault.")
        return resolved_path.relative_to(self.vault_path).as_posix()
