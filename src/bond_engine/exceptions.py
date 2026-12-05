"""Structured domain exceptions for the bond pricing engine."""

from __future__ import annotations


class BondEngineError(Exception):
    """Base exception for all bond engine errors."""

    def __init__(self, message: str, code: str = "BOND_ENGINE_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class ValidationError(BondEngineError):
    """Raised when instrument, term-sheet, or input validation fails."""

    def __init__(self, message: str, code: str = "VALIDATION_ERROR") -> None:
        super().__init__(message, code=code)


class InvalidISINError(ValidationError):
    """Raised when an ISIN fails structural or checksum validation."""

    def __init__(self, isin: str, reason: str = "Invalid ISIN format") -> None:
        super().__init__(f"Invalid ISIN '{isin}': {reason}", code="INVALID_ISIN")


class MissingMarketDataError(BondEngineError):
    """Raised when required market data or yield curve is unavailable."""

    def __init__(self, message: str, code: str = "MISSING_MARKET_DATA") -> None:
        super().__init__(message, code=code)


class CurveNotFoundError(MissingMarketDataError):
    """Raised when a yield curve for a requested valuation date is unavailable."""

    def __init__(self, valuation_date: str) -> None:
        super().__init__(
            f"No yield curve available for valuation date {valuation_date}. "
            "Silent date substitution is prohibited.",
            code="CURVE_NOT_FOUND",
        )


class NumericalConvergenceError(BondEngineError):
    """Raised when a numerical solver (e.g., YTM root-finder) fails to converge."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="NUMERICAL_CONVERGENCE_ERROR")


class ConventionError(ValidationError):
    """Raised when an unsupported or invalid financial convention is specified."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="INVALID_CONVENTION")


class IngestionError(BondEngineError):
    """Raised when market data file ingestion or parsing fails."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="INGESTION_ERROR")
