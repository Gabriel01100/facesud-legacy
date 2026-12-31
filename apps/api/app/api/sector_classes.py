from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.community import require_reviewer
from app.api.dependencies.identity import get_current_session, require_csrf
from app.api.study import StudyRoute
from app.community.access import has_unit_access
from app.community.sectors import sector_in_unit
from app.core.database import db_session
from app.models.community import CommunitySector, SectorClassMember, SectorClassTopic
from app.models.identity import Account, AccountStatus, UserSession
from app.models.profile import UserProfile
from app.safety.policy import accounts_can_interact
from app.profiles.presentation import identity_label

router = APIRouter(prefix="/api/v1/community/units/{unit_id}/sectors/{sector_id}/classes",
                   tags=["sector classes"], route_class=StudyRoute)


class TopicDraft(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00]+$")]
    class_date: date
    body: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000, pattern=r"^[^\x00]*$")] = ""


class MemberDraft(BaseModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=25)]


def accessible_sector(db: Session, session: UserSession, unit_id: UUID, sector_id: UUID, *, lock=False):
    stmt = sector_in_unit(sector_id, unit_id).where(has_unit_access(session.account_id, unit_id))
    if db.scalar(stmt.with_for_update(of=CommunitySector) if lock else stmt) is None:
        raise HTTPException(404, "Sector no disponible.")


def require_membership(db: Session, account_id: UUID, sector_id: UUID, *, lock=False):
    if db.get(SectorClassMember, (sector_id, account_id), with_for_update=lock) is None:
        raise HTTPException(403, "Necesitás acceso del sector para ver y compartir temas.")


def topic_view(topic, name, username, viewer_id):
    return {"id": topic.id, "title": topic.title, "class_date": topic.class_date, "body": topic.body,
            "author": identity_label(name, username) or "Integrante del sector",
            "is_mine": topic.author_id == viewer_id}


@router.get("")
def list_topics(unit_id: UUID, sector_id: UUID, offset: int = Query(0, ge=0, le=2_147_483_500),
                session: UserSession = Depends(get_current_session), db: Session = db_session):
    accessible_sector(db, session, unit_id, sector_id)
    require_membership(db, session.account_id, sector_id)
    rows = db.execute(select(SectorClassTopic, UserProfile.visible_name, UserProfile.visible_username)
                      .join(Account, Account.id == SectorClassTopic.author_id)
                      .outerjoin(UserProfile, UserProfile.account_id == Account.id)
                      .where(SectorClassTopic.sector_id == sector_id, Account.status == AccountStatus.ACTIVE,
                             accounts_can_interact(session.account_id, Account.id))
                      .order_by(SectorClassTopic.class_date.desc(), SectorClassTopic.id.desc()).offset(offset).limit(26))
    return [topic_view(*row, session.account_id) for row in rows]


@router.post("", status_code=201)
def publish_topic(unit_id: UUID, sector_id: UUID, data: TopicDraft,
                  session: UserSession = Depends(require_csrf), db: Session = db_session):
    accessible_sector(db, session, unit_id, sector_id)
    account = db.scalar(select(Account).where(Account.id == session.account_id).with_for_update().execution_options(
        populate_existing=True,
    ))
    if account is None or account.status != AccountStatus.ACTIVE or account.posting_restricted:
        raise HTTPException(403, "Tu cuenta tiene restringida la publicación de contenido.")
    require_membership(db, session.account_id, sector_id, lock=True)
    topic = SectorClassTopic(sector_id=sector_id, author_id=session.account_id, **data.model_dump())
    name, username = db.execute(select(UserProfile.visible_name, UserProfile.visible_username).where(
        UserProfile.account_id == session.account_id,
    )).one_or_none() or (None, None)
    db.add(topic)
    db.flush()
    return topic_view(topic, name, username, session.account_id)


@router.delete("/{topic_id:uuid}", status_code=204)
def delete_topic(unit_id: UUID, sector_id: UUID, topic_id: UUID,
                 session: UserSession = Depends(require_csrf), db: Session = db_session):
    accessible_sector(db, session, unit_id, sector_id)
    require_membership(db, session.account_id, sector_id, lock=True)
    topic = db.scalar(select(SectorClassTopic).where(
        SectorClassTopic.id == topic_id, SectorClassTopic.sector_id == sector_id,
        SectorClassTopic.author_id == session.account_id,
    ).with_for_update())
    if topic is None:
        raise HTTPException(404, "Tema no disponible.")
    db.delete(topic)


@router.get("/members")
def list_members(unit_id: UUID, sector_id: UUID, session: UserSession = Depends(get_current_session),
                 db: Session = db_session):
    require_reviewer(session, db)
    accessible_sector(db, session, unit_id, sector_id)
    return [dict(row) for row in db.execute(
        select(
            SectorClassMember.account_id.label("id"),
            UserProfile.visible_username.label("username"),
            UserProfile.visible_name.label("display_name"),
        )
        .outerjoin(UserProfile, UserProfile.account_id == SectorClassMember.account_id)
        .where(SectorClassMember.sector_id == sector_id)
        .order_by(UserProfile.username, SectorClassMember.account_id),
    ).mappings()]


@router.post("/members", status_code=204)
def add_member(unit_id: UUID, sector_id: UUID, data: MemberDraft, session: UserSession = Depends(require_csrf),
               db: Session = db_session):
    require_reviewer(session, db)
    accessible_sector(db, session, unit_id, sector_id, lock=True)
    account_id = db.scalar(select(UserProfile.account_id).join(Account, Account.id == UserProfile.account_id).where(
        UserProfile.username == data.username.removeprefix("@").lower(), Account.status == AccountStatus.ACTIVE,
        has_unit_access(Account.id, unit_id),
    ))
    if account_id is None:
        raise HTTPException(404, "Ese usuario no tiene acceso a la comunidad.")
    if db.get(SectorClassMember, (sector_id, account_id)) is None:
        db.add(SectorClassMember(sector_id=sector_id, account_id=account_id))


@router.delete("/members/{account_id}", status_code=204)
def remove_member(unit_id: UUID, sector_id: UUID, account_id: UUID,
                  session: UserSession = Depends(require_csrf), db: Session = db_session):
    require_reviewer(session, db)
    accessible_sector(db, session, unit_id, sector_id, lock=True)
    member = db.get(SectorClassMember, (sector_id, account_id), with_for_update=True)
    if member is not None:
        db.delete(member)
