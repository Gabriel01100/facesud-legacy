import subprocess

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.media.account_cleanup import purge_account_media
from app.media.storage import LocalMediaStorage, MediaStorageError, get_media_storage
from app.media.voice import MAX_VOICE_BYTES
from app.models.account_management import AccountMediaDeletion
from tests import test_message_requests_api
from tests.test_account_blocks_api import ORIGIN, create_block, make_post
from tests.test_message_requests_api import REQUESTS

community = test_message_requests_api.community
voice_accounts = test_message_requests_api.dated_community


@pytest.fixture(scope="module")
def recording():
    sample = subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
        "-t", "1", "-c:a", "libopus", "-f", "webm", "pipe:1",
    ], check=True, capture_output=True, timeout=15).stdout
    return {"audio": ("recording.webm", sample, "audio/webm")}


def test_voice_notes_reuse_consent_private_ranges_receipts_and_revocation(voice_accounts, recording, tmp_path):
    (sender, recipient, other), (send_headers, receive_headers, other_headers), _, _ = voice_accounts
    storage = LocalMediaStorage(str(tmp_path))
    app.dependency_overrides[get_media_storage] = lambda: storage
    post_id = make_post(recipient, receive_headers, "Conversación")
    assert sender.post(REQUESTS, json={"kind": "post", "content_id": post_id}, headers=send_headers).status_code == 204
    request, = recipient.get(REQUESTS).json()["items"]
    chat = f"{REQUESTS}/{request['id']}"
    upload = f"{chat}/messages/audio"

    assert sender.post(upload, files=recording, headers=send_headers).status_code == 404
    assert recipient.put(f"{chat}/accept", headers=receive_headers).status_code == 204
    assert sender.post(upload, files=recording, headers=ORIGIN).status_code == 403
    assert other.post(upload, files=recording, headers=other_headers).status_code == 404
    assert sender.post(upload, files={"audio": ("fake.webm", b"plain text", "audio/webm")},
                       headers=send_headers).status_code == 422
    assert sender.post(upload, files={"audio": ("oversize.webm", bytes(MAX_VOICE_BYTES + 1), "audio/webm")},
                       headers=send_headers).status_code == 413
    assert not list(tmp_path.iterdir())

    sent = sender.post(upload, files=recording, headers=send_headers)
    assert sent.status_code == 201, sent.text
    note = sent.json()
    assert note["body"] == "" and note["is_mine"] and not note["is_read"]
    assert 950 <= note["audio"]["duration_ms"] <= 1100
    audio_url = note["audio"]["url"]
    assert recipient.get(f"{chat}/messages", params={"forward": "true"}).json()["items"] == [
        {**note, "is_mine": False},
    ]
    assert other.get(audio_url, headers={"Range": "bytes=0-10"}).status_code == 404
    full = recipient.get(audio_url)
    assert full.status_code == 200 and full.headers["content-type"] == "audio/mp4"
    assert "no-store" in full.headers["cache-control"]
    part = recipient.get(audio_url, headers={"Range": "bytes=2-10"})
    assert part.status_code == 206 and part.content == full.content[2:11]
    assert sender.head(audio_url).headers["content-length"] == str(len(full.content))

    assert recipient.put(f"{chat}/messages/read", json={"message_ids": [note["id"]]},
                         headers=receive_headers).status_code == 204
    assert sender.get(f"{chat}/messages").json()["seen_message_id"] == note["id"]
    assert create_block(sender, send_headers, post_id).status_code == 204
    assert recipient.get(audio_url).status_code == 404
    assert sender.post(upload, files=recording, headers=send_headers).status_code == 404
    assert recipient.delete(chat, headers=receive_headers).status_code == 204
    assert not list(tmp_path.iterdir())


def test_account_erasure_queues_both_directions_for_storage_retry(voice_accounts, recording, tmp_path, monkeypatch):
    (sender, recipient, _), (send_headers, receive_headers, _), engine, _ = voice_accounts
    storage = LocalMediaStorage(str(tmp_path))
    app.dependency_overrides[get_media_storage] = lambda: storage
    post_id = make_post(recipient, receive_headers, "Conversación")
    assert sender.post(REQUESTS, json={"kind": "post", "content_id": post_id}, headers=send_headers).status_code == 204
    request, = recipient.get(REQUESTS).json()["items"]
    chat = f"{REQUESTS}/{request['id']}"
    assert recipient.put(f"{chat}/accept", headers=receive_headers).status_code == 204
    for client, auth in [(sender, send_headers), (recipient, receive_headers)]:
        assert client.post(f"{chat}/messages/audio", files=recording, headers=auth).status_code == 201
    assert len(list(tmp_path.glob("*.m4a"))) == 2

    def unavailable(key):
        raise MediaStorageError("Unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(storage, "delete", unavailable)
        deleted = sender.request("DELETE", "/api/v1/auth/me", headers=send_headers,
                                 json={"current_password": "a-long-test-password"})
        assert deleted.status_code == 204, deleted.text
        assert recipient.get(f"{chat}/messages").status_code == 404
        with Session(engine) as db:
            assert len(list(db.scalars(select(AccountMediaDeletion.storage_key)))) == 2

    with Session(engine) as db:
        assert purge_account_media(db, storage) == 2
        db.commit()
    assert not list(tmp_path.iterdir())
