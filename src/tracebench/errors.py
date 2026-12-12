class TraceBenchError(Exception):
    """Base class for expected input and evaluation errors."""


class InputError(TraceBenchError):
    """An input file is malformed or violates the supported schema."""
