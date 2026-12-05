from io import BytesIO

from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.main import app
from app.media.storage import MediaStorageError, get_media_storage
from app.models.community import CommunitySector, MembershipStatus, OrganizationUnit, UnitMembership, UnitType
from app.models.media import MediaAsset
from app.models.post import Post
from tests.test_spiritual_api import accounts, headers

photo_accounts = accounts
SOCIAL = "/api/v1/social"


class MemoryStorage:
    def __init__(self):
        self.objects = {}
        self.fail_after = None

    def put(self, key, content, content_type):
        if self.fail_after is not None and len(self.objects) >= self.fail_after:
            raise MediaStorageError("Storage unavailable")
        self.objects[key] = content

    def get(self, key):
        return self.objects[key]

    def delete(self, key):
        self.objects.pop(key, None)


def photo():
    output = BytesIO()
    Image.new("RGB", (12, 8), "teal").save(output, format="PNG")
    return ("photo.png", output.getvalue(), "image/png")


def test_photo_only_posts_reuse_feed_visibility_and_upload_rules(photo_accounts):
    (owner, friend, outsider), emails, _, _ = photo_accounts
    auth = headers(owner, emails[0])
    headers(friend, emails[1])
    headers(outsider, emails[2])
    storage = MemoryStorage()
    app.dependency_overrides[get_media_storage] = lambda: storage
    path = f"{SOCIAL}/posts/with-images"
    assert owner.post(path, data={"audience": "friends"}, files={"images": photo()}).status_code == 403
    assert owner.post(f"{SOCIAL}/posts", json={"audience": "friends", "body": "  "}, headers=auth).status_code == 422
    assert owner.post(path, data={"audience": "friends"}, headers=auth).status_code == 422
    assert owner.post(path, data={"audience": "friends"}, files=[("images", photo())] * 5, headers=auth).status_code == 422

    created = owner.post(path, data={"body": "  ", "audience": "friends"}, files={"images": photo()}, headers=auth)
    assert created.status_code == 201, created.text
    data = created.json()
    assert data["body"] == "" and len(data["images"]) == 1
    asset = data["images"][0]
    assert (asset["width"], asset["height"], asset["content_type"]) == (12, 8, "image/webp")
    assert [item["id"] for item in friend.get(f"{SOCIAL}/feed?friends_only=true").json()["items"]] == [data["id"]]
    assert friend.get(asset["url"]).headers["content-type"] == "image/webp"
    assert outsider.get(asset["url"]).status_code == 404


def test_photo_post_rolls_back_attachments_and_post_on_storage_failure(photo_accounts):
    (owner, friend, _), emails, _, engine = photo_accounts
    auth = headers(owner, emails[0])
    headers(friend, emails[1])
    storage = MemoryStorage()
    app.dependency_overrides[get_media_storage] = lambda: storage
    path = f"{SOCIAL}/posts/with-images"
    invalid = ("invalid.png", b"not an image", "image/png")
    assert owner.post(path, data={"audience": "friends"},
                      files=[("images", photo()), ("images", invalid)], headers=auth).status_code == 422
    assert storage.objects == {}

    storage.fail_after = 1
    failed = owner.post(path, data={"audience": "friends", "body": "Acompaña las fotos"},
                        files=[("images", photo()), ("images", photo())], headers=auth)
    assert failed.status_code == 503
    assert storage.objects == {}
    assert friend.get(f"{SOCIAL}/feed?friends_only=true").json()["items"] == []
    with Session(engine) as db:
        assert db.scalar(select(func.count(Post.id))) == 0
        assert db.scalar(select(func.count(MediaAsset.id))) == 0


def test_photo_only_can_be_published_in_a_community_sector(photo_accounts):
    (owner, _, _), emails, ids, engine = photo_accounts
    auth = headers(owner, emails[0])
    storage = MemoryStorage()
    app.dependency_overrides[get_media_storage] = lambda: storage
    with Session(engine) as db:
        unit = OrganizationUnit(name="Centro", unit_type=UnitType.BRANCH, country_code="AR")
        db.add(unit)
        db.flush()
        sector = CommunitySector(unit_id=unit.id, name="JAS", name_key="jas", description="")
        db.add_all([sector, UnitMembership(account_id=ids[0], unit_id=unit.id, status=MembershipStatus.APPROVED)])
        db.flush()
        unit_id, sector_id = str(unit.id), str(sector.id)
        db.commit()
    created = owner.post(f"{SOCIAL}/posts/with-images", data={"unit_id": unit_id, "sector_id": sector_id},
                         files={"images": photo()}, headers=auth)
    assert created.status_code == 201, created.text
    assert created.json()["sector_id"] == sector_id
    assert owner.get(f"{SOCIAL}/feed?unit_id={unit_id}").json()["items"] == []
    assert len(owner.get(f"{SOCIAL}/feed?unit_id={unit_id}&sector_id={sector_id}").json()["items"]) == 1
