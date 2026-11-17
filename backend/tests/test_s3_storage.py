"""STORAGE_BACKEND=s3: images go to the bucket under the prefix, and come back through /media."""
import io

import pytest
from PIL import Image

from app.errors import ApiError
from app.services.images import store_image
from app.services.storage import S3Storage, get_storage, set_storage


class _ClientError(Exception):
    def __init__(self, code):
        self.response = {"Error": {"Code": code}}


class FakeS3:
    """Just the four calls S3Storage makes, kept in a dict."""

    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[(Bucket, Key)] = (Body, ContentType)

    def get_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise _ClientError("NoSuchKey")
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)][0])}

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise _ClientError("404")

    def delete_object(self, Bucket, Key):
        self.objects.pop((Bucket, Key), None)


@pytest.fixture
def s3():
    before, fake = get_storage(), FakeS3()
    set_storage(S3Storage("ads-bucket", "adforge", client=fake))
    yield fake
    set_storage(before)


def _png():
    out = io.BytesIO()
    Image.new("RGB", (64, 64), (200, 40, 40)).save(out, "PNG")
    return out.getvalue()


def test_images_are_stored_in_the_bucket_and_served(client, s3):
    stored = store_image(_png(), "creatives")
    assert ("ads-bucket", f"adforge/{stored.storage_key}") in s3.objects
    assert s3.objects[("ads-bucket", f"adforge/{stored.storage_key}")][1] == "image/png"
    assert ("ads-bucket", f"adforge/{stored.thumbnail_key}") in s3.objects
    r = client.get(f"/media/{stored.storage_key}")
    assert r.status_code == 200 and r.content == _png()


def test_missing_and_bad_keys_are_not_found(client, s3):
    assert client.get("/media/creatives/" + "0" * 64 + ".png").status_code == 404
    assert client.get("/media/creatives/..%2F..%2Fsecret.png").status_code == 404
    with pytest.raises(ApiError):
        get_storage().read("../etc/passwd")


def test_other_s3_errors_are_not_hidden(s3):
    def denied(**_):
        raise _ClientError("AccessDenied")
    s3.head_object = denied
    with pytest.raises(_ClientError):
        get_storage().exists("creatives/" + "0" * 64 + ".png")
