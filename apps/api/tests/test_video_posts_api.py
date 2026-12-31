import subprocess
from io import BytesIO

import pytest

from app.main import app
from app.media.storage import S3MediaStorage, get_media_storage
from app.media.videos import MAX_VIDEO_BYTES
from tests import test_moderation_api
from tests.test_moderation_api import MODERATION, report, resolve
from tests.test_photo_posts_api import MemoryStorage, photo
from tests.test_spiritual_api import accounts, headers

video_accounts = accounts
video_moderation = test_moderation_api.scenario
SOCIAL = "/api/v1/social"


class VideoStorage(MemoryStorage):
    def open_range(self, key, start, end):
        return BytesIO(self.objects[key][start:end + 1])


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    path = tmp_path_factory.mktemp("nexud-video") / "test.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=teal:s=32x24:r=10:d=1",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-metadata", "title=private test metadata", str(path),
    ], check=True, timeout=15)
    return ("test.mp4", path.read_bytes(), "video/mp4")


def test_video_only_post_streams_private_ranges_and_can_be_edited(video_accounts, clip):
    (owner, friend, outsider), emails, _, _ = video_accounts
    auth = headers(owner, emails[0])
    headers(friend, emails[1])
    headers(outsider, emails[2])
    storage = VideoStorage()
    app.dependency_overrides[get_media_storage] = lambda: storage
    path = f"{SOCIAL}/posts/with-media"

    assert owner.post(path, data={"audience": "friends"}, files={"video": clip}).status_code == 403
    created = owner.post(path, data={"audience": "friends"}, files={"video": clip}, headers=auth)
    assert created.status_code == 201, created.text
    post = created.json()
    video = post["video"]
    assert post["body"] == "" and post["images"] == []
    assert video["content_type"] == "video/mp4"
    assert (video["width"], video["height"]) == (32, 24)
    assert friend.get(f"{SOCIAL}/feed?friends_only=true").json()["items"][0]["video"] == video

    url = video["url"]
    forbidden = outsider.get(url, headers={"Range": "bytes=0-15"})
    assert forbidden.status_code == 404 and "content-range" not in forbidden.headers
    whole = friend.get(url)
    assert whole.status_code == 200
    assert whole.headers["accept-ranges"] == "bytes" and "no-store" in whole.headers["cache-control"]
    assert b"private test metadata" not in whole.content
    assert len(whole.content) == video["byte_size"]
    assert friend.head(url).headers["content-length"] == str(len(whole.content))
    for requested, start, stop in [
        ("bytes=0-15", 0, 16), ("bytes=100-", 100, len(whole.content)),
        ("bytes=-25", len(whole.content) - 25, len(whole.content)),
    ]:
        partial = friend.get(url, headers={"Range": requested})
        assert partial.status_code == 206
        assert partial.headers["content-range"] == f"bytes {start}-{stop - 1}/{len(whole.content)}"
        assert partial.content == whole.content[start:stop]

    invalid_range = friend.get(url, headers={"Range": f"bytes={len(whole.content)}-"})
    assert invalid_range.status_code == 416
    assert invalid_range.headers["content-range"] == f"bytes */{len(whole.content)}"

    edit = f"{SOCIAL}/posts/{post['id']}"
    # Existing clients preserve the video when updating only the text.
    changed = owner.patch(edit, data={"version": post["updated_at"], "body": "Una descripción"}, headers=auth)
    assert changed.status_code == 200, changed.text
    assert changed.json()["video"] == video
    replaced = owner.patch(edit, data={"version": changed.json()["updated_at"]},
                           files={"video": clip, "images": photo()}, headers=auth)
    assert replaced.status_code == 200, replaced.text
    assert len(replaced.json()["images"]) == 1
    assert replaced.json()["video"]["id"] != video["id"]
    assert friend.get(url).status_code == 404
    assert len(storage.objects) == 2

    invalid = owner.patch(edit, data={"version": replaced.json()["updated_at"], "keep_video": "false"},
                          headers=auth)
    assert invalid.status_code == 422
    removed = owner.patch(edit, data={"version": replaced.json()["updated_at"], "keep_video": "false", "body": "Texto"},
                          headers=auth)
    assert removed.status_code == 200
    assert removed.json()["video"] is None and not storage.objects


def test_bad_video_and_failed_storage_do_not_publish_partial_posts(video_accounts, clip):
    (owner, _, _), emails, _, _ = video_accounts
    auth = headers(owner, emails[0])
    storage = VideoStorage()
    app.dependency_overrides[get_media_storage] = lambda: storage
    path = f"{SOCIAL}/posts/with-media"
    scope = {"audience": "members"}

    bad = owner.post(path, data=scope, files={"video": ("spoof.mp4", b"text", "video/mp4")}, headers=auth)
    assert bad.status_code == 422
    large = owner.post(path, data=scope,
                       files={"video": ("large.mp4", bytes(MAX_VIDEO_BYTES + 1), "video/mp4")}, headers=auth)
    assert large.status_code == 413
    storage.fail_after = 1
    failed = owner.post(path, data=scope, files={"video": clip, "images": photo()}, headers=auth)
    assert failed.status_code == 503
    assert not storage.objects
    assert owner.get(f"{SOCIAL}/home-feed").json()["items"] == []



def test_community_moderators_can_review_video_until_resolved(video_moderation, clip):
    (author, reviewer, outsider), (author_headers, reviewer_headers, _), _, _, _, _ = video_moderation
    storage = VideoStorage()
    app.dependency_overrides[get_media_storage] = lambda: storage
    created = author.post(f"{SOCIAL}/posts/with-media", files={"video": clip}, headers=author_headers)
    assert created.status_code == 201, created.text
    post = created.json()
    assert report(author, author_headers, post["id"]).status_code == 204

    item, = reviewer.get(f"{MODERATION}/queue").json()
    assert item["image_urls"] == [] and item["video_url"]
    view_url = item["video_url"]
    assert author.get(view_url).status_code == 403
    assert outsider.get(view_url).status_code == 404
    assert reviewer.get(view_url, headers={"Range": "bytes=10-19"}).status_code == 206
    assert resolve(reviewer, reviewer_headers, item["id"], "hide").status_code == 204
    assert reviewer.get(view_url).status_code == 404
    assert author.get(post["video"]["url"]).status_code == 404



def test_s3_video_read_passes_the_requested_range(monkeypatch):
    class S3Client:
        def get_object(self, *, Bucket, Key, Range):
            assert Bucket == "private-media"
            assert Key == f"{'1' * 32}.mp4"
            assert Range == "bytes=7-12"
            return {"Body": BytesIO(b"sample")}

    monkeypatch.setattr("app.media.storage.boto3.client", lambda *args, **kwargs: S3Client())
    monkeypatch.setattr("app.media.storage.settings.media_s3_bucket", "private-media")
    monkeypatch.setattr("app.media.storage.settings.media_s3_access_key_id", "test-key")
    monkeypatch.setattr("app.media.storage.settings.media_s3_secret_access_key", "test-secret")
    with S3MediaStorage().open_range(f"{'1' * 32}.mp4", 7, 12) as body:
        assert body.read() == b"sample"
