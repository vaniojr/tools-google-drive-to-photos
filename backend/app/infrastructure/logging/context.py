import contextvars

correlation_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "correlation_id", default=None
)
migration_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "migration_id", default=None
)


def get_correlation_id() -> str | None:
    return correlation_id_var.get()


def get_migration_id() -> str | None:
    return migration_id_var.get()
