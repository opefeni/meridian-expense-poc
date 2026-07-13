import logging

from sqlalchemy.orm import Session

from app.repositories.reference_data import ReferenceDataRepository

logger = logging.getLogger(__name__)


def seed_reference_data(db: Session) -> None:
    ReferenceDataRepository(db).ensure_seed_data()
    logger.info("Reference data verified")
