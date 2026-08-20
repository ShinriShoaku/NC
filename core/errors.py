"""core/errors.py — shared error hierarchy for all NC domains."""


class NCError(Exception):
    """Base class for all NC-specific errors."""


class ClassificationError(NCError):
    pass


class CharacterNotFoundError(NCError):
    pass


class ToolExecutionError(NCError):
    pass


class MemoryContractError(NCError):
    pass


class RoutingError(NCError):
    pass
