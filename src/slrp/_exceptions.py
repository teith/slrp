class SlrpError:
    """Base exception for all slrp errors."""


class PatchError(SlrpError):
    """Base exception for patch-related errors."""


class PatchParseError(PatchError):
    """Failed to parse patch text."""


class PatchApplyError(PatchError):
    """Failed to apply a patch operation."""


class FileAccessError(SlrpError):
    """Failed to read or write a file."""


class GitError(SlrpError):
    """Git operation failed."""
