from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.account_block import AccountBlock
from app.models.community import MembershipStatus, OrganizationUnit, UnitMembership, UnitStatus, UnitType
from app.models.friendship import Friendship
from app.models.identity import Account, AccountStatus
from app.models.profile import UserProfile
from tests.test_social_feed_api import build_clients, cleanup, login, seed_account

SUGGESTIONS = "/api/v1/profile/people/suggestions"


def test_person_suggestions_rank_visible_paths_and_exclude_existing_connections():
    clients, engine = build_clients()
    viewer, anonymous, _ = clients
    try:
        email = "suggestion-viewer@example.org"
        viewer_id = seed_account(engine, email)
        with Session(engine, expire_on_commit=False) as db:
            usernames = (
                "friend_one", "friend_two", "blocked_intermediary", "two_mutuals", "one_mutual_related",
                "one_mutual", "same_stake", "pending_membership", "inactive_unit", "pending_friend",
                "blocked_me", "i_blocked", "hidden_path", "suspended_candidate", "pending_mutual",
                "unrelated", "inbound_request",
            )
            accounts = {
                name: Account(email_normalized=f"{name}@example.org", status=AccountStatus.ACTIVE)
                for name in usernames
            }
            accounts["suspended_candidate"].status = AccountStatus.SUSPENDED
            db.add_all(accounts.values())
            db.flush()
            profiles = {
                name: UserProfile(account_id=account.id, username=name, display_name=name, bio="Private bio")
                for name, account in accounts.items()
            }
            profiles["one_mutual_related"].identity_display = "username"
            db.add_all(profiles.values())

            def connect(left, right, accepted=True):
                low, high = sorted((left, right))
                db.add(Friendship(account_low=low, account_high=high, requester_id=left,
                                  accepted_at=datetime.now(UTC) if accepted else None))

            ids = {name: account.id for name, account in accounts.items()}
            for name in ("friend_one", "friend_two", "blocked_intermediary"):
                connect(viewer_id, ids[name])
            for name in ("two_mutuals", "one_mutual_related", "one_mutual", "blocked_me",
                         "i_blocked", "suspended_candidate", "pending_friend", "inbound_request"):
                connect(ids["friend_one"], ids[name])
            connect(ids["friend_two"], ids["two_mutuals"])
            connect(ids["friend_two"], ids["one_mutual_related"])
            connect(ids["blocked_intermediary"], ids["hidden_path"])
            connect(ids["friend_one"], ids["pending_mutual"], accepted=False)
            connect(viewer_id, ids["pending_friend"], accepted=False)
            connect(ids["inbound_request"], viewer_id, accepted=False)
            db.add_all([
                AccountBlock(owner_id=ids["blocked_me"], blocked_id=viewer_id),
                AccountBlock(owner_id=viewer_id, blocked_id=ids["i_blocked"]),
                AccountBlock(owner_id=viewer_id, blocked_id=ids["blocked_intermediary"]),
                AccountBlock(owner_id=ids["one_mutual_related"], blocked_id=ids["friend_two"]),
            ])

            stake = OrganizationUnit(unit_type=UnitType.STAKE, name="Estaca", country_code="AR")
            db.add(stake)
            db.flush()
            ward = OrganizationUnit(unit_type=UnitType.WARD, name="Barrio", country_code="AR", parent_id=stake.id)
            inactive = OrganizationUnit(
                unit_type=UnitType.WARD, name="Barrio inactivo", country_code="AR",
                parent_id=stake.id, status=UnitStatus.INACTIVE,
            )
            db.add_all([ward, inactive])
            db.flush()
            branch = OrganizationUnit(unit_type=UnitType.BRANCH, name="Rama", country_code="AR", parent_id=ward.id)
            db.add(branch)
            db.flush()
            memberships = [
                (viewer_id, branch.id, MembershipStatus.APPROVED),
                (ids["one_mutual_related"], branch.id, MembershipStatus.APPROVED),
                (ids["one_mutual_related"], stake.id, MembershipStatus.APPROVED),
                (ids["same_stake"], stake.id, MembershipStatus.APPROVED),
                (ids["pending_membership"], ward.id, MembershipStatus.PENDING),
                (ids["inactive_unit"], inactive.id, MembershipStatus.APPROVED),
            ]
            db.add_all(UnitMembership(account_id=account, unit_id=unit, status=status)
                       for account, unit, status in memberships)
            db.commit()
            target = str(profiles["two_mutuals"].id)

        assert anonymous.get(SUGGESTIONS).status_code == 401
        token = login(viewer, email)
        response = viewer.get(SUGGESTIONS)
        assert response.status_code == 200, response.text
        assert "no-store" in response.headers["cache-control"]
        items = response.json()
        assert [(person["username"], person["mutual_friends"], person["related_community"]) for person in items] == [
            ("two_mutuals", True, False),
            ("one_mutual_related", True, True),
            ("one_mutual", True, False),
            ("same_stake", False, True),
        ]
        assert items[1]["display_name"] is None
        assert set(items[0]) == {"id", "display_name", "username", "avatar_url", "mutual_friends", "related_community"}
        assert viewer.get(SUGGESTIONS, params={"limit": 1}).json() == items[:1]
        assert viewer.get(f"/api/v1/profile/from-directory/{target}").status_code == 200

        sent = viewer.post("/api/v1/profile/contact", headers={"Origin": "http://localhost:5173", "X-CSRF-Token": token},
                           json={"kind": "person", "source_id": target, "action": "friendship"})
        assert sent.status_code == 200, sent.text
        assert sent.json()["friendship"] == "outgoing"
        assert viewer.get(SUGGESTIONS).json() == items[1:]
    finally:
        cleanup(clients, engine)
