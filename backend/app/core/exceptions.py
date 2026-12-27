"""Errors shared by the data sources, workflows and API."""


class StoreUnavailable(RuntimeError):
    pass


class SnapshotChanged(RuntimeError):
    pass
