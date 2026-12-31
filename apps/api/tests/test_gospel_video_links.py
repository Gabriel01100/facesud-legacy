import pytest

from app.social.video_links import official_page_url, published_mp4

SOURCE = "https://binary-lookup.churchofjesuschrist.org/v1/assets/aaaaaaaaaaaaaaaaaaaa/360/default.mp4"
NEXT = "https://binary-lookup.churchofjesuschrist.org/v1/assets/bbbbbbbbbbbbbbbbbbbb/720/default.mp4"


def test_gospel_resolution_uses_only_canonical_html_page():
    assert official_page_url(
        "https://churchofjesuschrist.org/media/video/un-video?lang=spa&tracking=1#share"
    ) == "https://www.churchofjesuschrist.org/media/video/un-video?lang=spa"
    assert official_page_url(
        "https://www.churchofjesuschrist.org/study/general-conference/2025/10/un-discurso"
    ).endswith("?lang=spa")


@pytest.mark.parametrize("url", [
    "http://www.churchofjesuschrist.org/media/video/un-video",
    "https://www.churchofjesuschrist.org.ejemplo.org/media/video/un-video",
    "https://ejemplo.org@www.churchofjesuschrist.org/media/video/un-video",
    "https://www.churchofjesuschrist.org:8443/media/video/un-video",
    "https://www.churchofjesuschrist.org/media/video/%2e%2e",
    "https://www.churchofjesuschrist.org/media/video/un-video?lang=spa%26foo%3Dbar",
    "https://www.churchofjesuschrist.org/",
])
def test_gospel_resolution_rejects_other_urls(url):
    with pytest.raises(ValueError):
        official_page_url(url)


def test_published_source_preserves_provider_host_and_strips_download_parameter():
    page = rf'[{{\"url\":\"{SOURCE}?download=true\"}},{{\"url\":\"{NEXT}?download=true\"}}]'
    assert published_mp4(page, study_page=False) == SOURCE
    assert published_mp4(page.replace("binary-lookup.churchofjesuschrist.org", "evil.example"), study_page=False) is None


def test_study_pages_use_embedded_video_instead_of_unrelated_downloads():
    page = rf'\"attachments\":[\"{NEXT}\"],\u003cvideo controls\u003e\u003csource src=\"{SOURCE}\"\u003e\u003c/video\u003e'
    assert published_mp4(page, study_page=True) == SOURCE
    assert published_mp4(f'<video-js src="{NEXT}"></video-js>', study_page=True) is None
