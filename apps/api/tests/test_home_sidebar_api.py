from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.friends import presence
from app.main import app
from app.models.account_block import AccountBlock
from app.models.community import CommunitySector, MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus, UnitType
from app.models.community_event import CommunityEvent
from app.models.friendship import Friendship
from app.models.identity import Account, AccountStatus, UserSession
from tests import test_account_blocks_api
from tests.test_account_blocks_api import ORIGIN, create_block, make_post
from tests.test_friends_community_feeds import FRIENDS, make_hierarchy
from tests.test_home_feed_api import become_friends
from tests.test_social_feed_api import login

community = test_account_blocks_api.community
ONLINE = f"{FRIENDS}/online"
HEARTBEAT = f"{FRIENDS}/presence"
UPCOMING = "/api/v1/community/events/upcoming"
SUGGESTED = "/api/v1/community/units/suggested"


class MemoryPresence:
    def __init__(self):
        self.active = set()

    def set(self, key, value, *, ex):
        assert value == "1" and ex == 90
        self.active.add(key)

    def mget(self, keys):
        return [b"1" if key in self.active else None for key in keys]


def test_presence_requires_friendship_and_active_session_without_extending_idle_time(community, monkeypatch):
    (reader, author, neighbor), (reader_headers, author_headers, neighbor_headers), engine, ids = community
    presence_cache = MemoryPresence()
    monkeypatch.setattr(presence, "redis_client", presence_cache)
    source = make_post(author, author_headers, "Para amistad")
    become_friends(reader, reader_headers, author, author_headers, source)
    source = make_post(reader, reader_headers, "Para solicitud pendiente")
    assert neighbor.post(FRIENDS, json={"kind": "post", "content_id": source}, headers=neighbor_headers).status_code == 204
    assert neighbor.put(HEARTBEAT, headers=ORIGIN).status_code == 204
    with TestClient(app) as anonymous:
        assert anonymous.get(ONLINE).status_code == 401
        assert anonymous.put(HEARTBEAT, headers=ORIGIN).status_code == 401
    assert author.put(HEARTBEAT).status_code == 403
    assert author.put(HEARTBEAT, headers={"Origin": "https://example.net"}).status_code == 403
    assert reader.get(ONLINE).json() == []

    with Session(engine) as db:
        session = db.scalar(select(UserSession).where(UserSession.account_id == ids[1]))
        session.last_seen_at = datetime.now(UTC) - timedelta(minutes=5)
        db.commit()
        author_seen = session.last_seen_at
        author_session_id = session.id
        reader_seen = db.scalar(select(UserSession.last_seen_at).where(UserSession.account_id == ids[0]))
    assert author.put(HEARTBEAT, headers=ORIGIN).status_code == 204
    expected = reader.get(ONLINE)
    assert expected.headers["cache-control"] == "no-store"
    friend, = expected.json()
    assert set(friend) == {"id", "display_name", "username"}
    assert friend["display_name"] == "Autora"
    assert neighbor.get(ONLINE).json() == []
    with Session(engine) as db:
        assert db.get(UserSession, author_session_id).last_seen_at == author_seen
        assert db.scalar(select(UserSession.last_seen_at).where(UserSession.account_id == ids[0])) == reader_seen

    with TestClient(app) as second:
        second_headers = {**ORIGIN, "X-CSRF-Token": login(second, "author@example.com")}
        assert second.put(HEARTBEAT, headers=ORIGIN).status_code == 204
        assert reader.get(ONLINE).json() == [friend]
        assert author.post("/api/v1/auth/logout", headers=author_headers).status_code == 204
        assert reader.get(ONLINE).json() == [friend]
        assert second.post("/api/v1/auth/logout", headers=second_headers).status_code == 204
        assert reader.get(ONLINE).json() == []

    author_headers = {**ORIGIN, "X-CSRF-Token": login(author, "author@example.com")}
    assert author.put(HEARTBEAT, headers=ORIGIN).status_code == 204
    presence_cache.active.clear()
    assert reader.get(ONLINE).json() == []
    assert author.put(HEARTBEAT, headers=ORIGIN).status_code == 204
    author_post = make_post(author, author_headers, "Para bloquear")
    assert create_block(reader, reader_headers, author_post).status_code == 204
    assert reader.get(ONLINE).json() == []


def test_upcoming_events_are_sorted_across_accessible_units_without_duplicates(community):
    (reader, _, _), _, engine, ids = community
    north, stake, south = map(UUID, make_hierarchy(engine, ids))
    now = datetime.now(UTC)
    with Session(engine) as db:
        sector = CommunitySector(unit_id=north, name="JAS", name_key="jas", description="")
        db.add(sector)
        db.flush()
        for title, unit, delta, sector_id in [
            ("En el sector", north, 1, sector.id),
            ("En la estaca", stake, 2, None),
            ("En la rama", north, 3, None),
            ("Pasado", north, -1, None),
            ("Otra rama", south, 1, None),
        ]:
            db.add(CommunityEvent(unit_id=unit, title=title, starts_at=now + timedelta(days=delta),
                                  event_type="Reunión", presiding_authority="Responsable", sector_id=sector_id))
        db.commit()

    with TestClient(app) as anonymous:
        assert anonymous.get(UPCOMING).status_code == 401
    response = reader.get(UPCOMING)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert [event["title"] for event in response.json()] == ["En el sector", "En la estaca", "En la rama"]
    assert [event["title"] for event in reader.get(UPCOMING, params={"limit": 1}).json()] == ["En el sector"]


def test_suggestions_rank_distinct_active_friends_then_available_units(community):
    (reader, _, _), _, engine, (reader_id, author_id, neighbor_id) = community
    with Session(engine) as db:
        now = datetime.now(UTC)
        pending_friend = Account(email_normalized="pending-friend@example.com", status=AccountStatus.ACTIVE)
        db.add(pending_friend)
        db.flush()
        for user, accepted in [(author_id, now), (neighbor_id, now), (pending_friend.id, None)]:
            low, high = sorted((reader_id, user))
            db.add(Friendship(account_low=low, account_high=high, requester_id=reader_id, accepted_at=accepted))

        stake = OrganizationUnit(name="C Estaca", unit_type=UnitType.STAKE, country_code="AR")
        general = OrganizationUnit(name="A General", unit_type=UnitType.BRANCH, country_code="AR")
        pending = OrganizationUnit(name="B Amistad pendiente", unit_type=UnitType.BRANCH, country_code="AR")
        two_friends = OrganizationUnit(name="Z Dos amistades", unit_type=UnitType.BRANCH, country_code="AR")
        own_pending = OrganizationUnit(name="Mi solicitud pendiente", unit_type=UnitType.BRANCH, country_code="AR")
        inactive = OrganizationUnit(name="Inactiva", unit_type=UnitType.BRANCH, country_code="AR", status=UnitStatus.INACTIVE)
        last = OrganizationUnit(name="ZZ Otra unidad", unit_type=UnitType.BRANCH, country_code="AR")
        db.add_all([stake, general, pending, two_friends, own_pending, inactive, last])
        db.flush()
        stake_id = stake.id
        branch = OrganizationUnit(name="D Rama", parent_id=stake_id, unit_type=UnitType.BRANCH, country_code="AR")
        db.add(branch)
        db.flush()
        for user, unit in [
            (author_id, stake), (author_id, branch), (author_id, two_friends),
            (neighbor_id, two_friends), (pending_friend.id, pending), (author_id, inactive),
        ]:
            db.add(UnitMembership(account_id=user, unit_id=unit.id, status=MembershipStatus.APPROVED))
        db.add(UnitMembership(account_id=reader_id, unit_id=own_pending.id, status=MembershipStatus.PENDING))
        db.commit()

    with TestClient(app) as anonymous:
        assert anonymous.get(SUGGESTED).status_code == 401
    response = reader.get(SUGGESTED)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert [unit["name"] for unit in response.json()] == [
        "Z Dos amistades", "C Estaca", "D Rama", "A General", "B Amistad pendiente",
    ]
    assert set(response.json()[0]) == {
        "id", "parent_id", "unit_type", "name", "country_code", "administrative_area", "locality",
    }

    with Session(engine) as db:
        db.execute(delete(UnitMembership).where(UnitMembership.account_id == author_id, UnitMembership.unit_id == stake_id))
        db.commit()
    assert reader.get(SUGGESTED).json() == response.json()

    with Session(engine) as db:
        db.add(AccountBlock(owner_id=author_id, blocked_id=reader_id))
        db.commit()
    assert [unit["name"] for unit in reader.get(SUGGESTED).json()] == [
        "Z Dos amistades", "A General", "B Amistad pendiente", "C Estaca", "D Rama",
    ]

    with Session(engine) as db:
        db.get(Account, neighbor_id).status = AccountStatus.SUSPENDED
        db.commit()
    assert [unit["name"] for unit in reader.get(SUGGESTED).json()] == [
        "A General", "B Amistad pendiente", "C Estaca", "D Rama", "Z Dos amistades",
    ]
