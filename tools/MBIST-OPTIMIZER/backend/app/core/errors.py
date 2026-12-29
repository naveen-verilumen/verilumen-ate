class DatasetLoadError(Exception):
    """A required CSV is missing or cannot be parsed."""


class OptimizationRefused(Exception):
    """An optimization was requested without the evidence it requires."""


class ConstraintConfigError(Exception):
    """The scheduling constraint file is missing, malformed, or contains an invalid value."""


class SchedulingError(Exception):
    """A schedule request cannot be completed. The CSVs and constraint file are left unchanged."""
