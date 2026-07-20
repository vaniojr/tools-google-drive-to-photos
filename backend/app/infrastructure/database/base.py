from datetime import datetime

from sqlalchemy.orm import DeclarativeBase

from app.infrastructure.database.types import UTCDateTime


class Base(DeclarativeBase):
    """Shared declarative base for every ORM model.

    Every `Mapped[datetime]` column automatically uses UTCDateTime so no
    model has to remember to opt in (see types.py for why this matters on
    SQLite).
    """

    type_annotation_map = {datetime: UTCDateTime}
