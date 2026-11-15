import httpx
import pytest

from backend.github_updates import fetch_update


def test_github_release_download_and_redirect_scope(tmp_path):
    content = b"example signed update payload"
    token = "test-token-never-sent-to-cdn"
    requests = []

    def response(request):
        requests.append(request)
        if request.url.path.endswith("/latest"):
            return httpx.Response(200, json={"tag_name": "v0.1.3", "assets": [
                {"name": "ORVYN Studio Offline Update 0.1.3.zip", "id": 42, "size": len(content)}
            ]})
        if request.url.host == "api.github.com":
            return httpx.Response(302, headers={"location": "https://release-assets.githubusercontent.com/signed"})
        return httpx.Response(200, content=content)

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        result = fetch_update(client, "studio/releases", "0.1.2", token, tmp_path)
    assert result == {"version": "0.1.3", "path": str(tmp_path / "latest.zip")}
    assert (tmp_path / "latest.zip").read_bytes() == content
    assert requests[0].headers["authorization"] == f"Bearer {token}"
    assert requests[1].headers["accept"] == "application/octet-stream"
    assert "authorization" not in requests[2].headers


def test_github_same_release_needs_no_download(tmp_path):
    with httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={"tag_name": "v0.1.2"})
    )) as client:
        assert fetch_update(client, "studio/releases", "0.1.2", None, tmp_path) == {
            "version": "0.1.2", "path": None,
        }


@pytest.mark.parametrize("redirect", ["https://unrelated.example/download", None])
def test_github_invalid_download_is_not_published(tmp_path, redirect):
    def response(request):
        if request.url.path.endswith("/latest"):
            return httpx.Response(200, json={"tag_name": "v0.1.3", "assets": [
                {"name": "ORVYN Studio Offline Update 0.1.3.zip", "id": 42, "size": 12}
            ]})
        if redirect is not None:
            return httpx.Response(302, headers={"location": redirect})
        return httpx.Response(200, content=b"truncated")

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        with pytest.raises(ValueError, match="download location" if redirect else "incomplete"):
            fetch_update(client, "studio/releases", "0.1.2", None, tmp_path)
    assert not list(tmp_path.iterdir())
