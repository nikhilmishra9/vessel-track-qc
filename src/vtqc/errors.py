"""Custom exception definitions for vtqc."""


class VTQCError(Exception):
    """Base exception for all vtqc errors."""


class IngestError(VTQCError):
    """Raised when reading or parsing input files fails."""


class MissingColumnsError(IngestError):
    """Raised when required canonical columns cannot be resolved."""


class ConfigError(VTQCError):
    """Raised when configuration validation fails."""


class LLMError(VTQCError):
    """Raised when LLM invocation or parsing fails."""


class VerificationError(VTQCError):
    """Raised when an anomaly verdict fails verification checks."""
