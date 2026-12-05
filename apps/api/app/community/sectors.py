from uuid import UUID

from sqlalchemy import select

from app.models.community import CommunitySector


def sector_in_unit(sector_id: UUID, unit_id: UUID):
    return select(CommunitySector).where(CommunitySector.id == sector_id, CommunitySector.unit_id == unit_id)
