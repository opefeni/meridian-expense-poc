from sqlalchemy import text
from sqlalchemy.orm import Session

from app.repositories.reference_data import ReferenceDataRepository


class SystemService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def database_ready(self) -> bool:
        self.db.execute(text("SELECT 1"))
        return True

    def reference_counts(self) -> dict[str, int]:
        return ReferenceDataRepository(self.db).counts()
