"""Discover the configured GitHub release and download its signed app package."""

import os
import re
import uuid
from pathlib import Path

import httpx
from fastapi import APIRouter
from pydantic import BaseModel, Field

from .core import DATA, read_json, write_json


router = APIRouter(prefix="/updates/github")
SOURCE = DATA / "github-update-source.json"
TOKEN = DATA / "github-update-token.dpapi"
DEFAULT_REPOSITORY = "shivanshgupta365/ORVYN-Studio"
MAX_ASSET = 96 * 1024**2
REPOSITORY = r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}"
VERSION = r"[0-9]+\.[0-9]+\.[0-9]+"


class Source(BaseModel):
    repository: str = Field(max_length=140)
    token: str | None = Field(default=None, max_length=256)
    clear_token: bool = False


class Check(BaseModel):
    version: str = Field(pattern=f"^{VERSION}$", max_length=32)


@router.get("")
def source():
    repository = read_json(SOURCE)["repository"] if SOURCE.is_file() else DEFAULT_REPOSITORY
    return {"repository": repository, "private_access": TOKEN.is_file()}


@router.put("")
def save_source(body: Source):
    import win32crypt

    repository = body.repository.strip()
    if not re.fullmatch(REPOSITORY, repository) or repository.split("/")[1] in (".", ".."):
        raise ValueError("Enter a GitHub repository as owner/repository.")
    if body.token and (body.clear_token or not re.fullmatch(r"[A-Za-z0-9_]{20,256}", body.token)):
        raise ValueError("Enter a GitHub token with read access to this repository.")
    if body.token:
        temporary = TOKEN.with_name(f"{TOKEN.name}.{uuid.uuid4().hex}.tmp")
        temporary.write_bytes(win32crypt.CryptProtectData(body.token.encode(), "ORVYN GitHub updates", None, None, None, 0))
        os.replace(temporary, TOKEN)
    elif body.clear_token or source()["repository"].lower() != repository.lower():
        TOKEN.unlink(missing_ok=True)
    write_json(SOURCE, {"repository": repository})
    return source()


def check_response(response):
    if response.is_success:
        return
    if response.status_code in (403, 429) and response.headers.get("x-ratelimit-remaining") == "0":
        raise ValueError("GitHub's update limit was reached. Try again later.")
    if response.status_code in (401, 403, 404):
        raise ValueError("GitHub could not open this release. Check the repository, its published release and private access.")
    raise ValueError(f"GitHub updates are unavailable (HTTP {response.status_code}).")


def fetch_update(client: httpx.Client, repository: str, installed: str, token: str | None, folder: Path):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ORVYN-Studio",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    base = f"https://api.github.com/repos/{repository}/releases"
    response = client.get(f"{base}/latest", headers=headers)
    check_response(response)
    release = response.json()
    tag = release.get("tag_name", "").removeprefix("v")
    if not re.fullmatch(VERSION, tag):
        raise ValueError("The latest GitHub release needs a version tag such as v0.1.3.")
    if tuple(map(int, tag.split("."))) <= tuple(map(int, installed.split("."))):
        return {"version": tag, "path": None}
    name = f"ORVYN-Studio-Offline-Update-{tag}.zip"
    accepted = (name, f"ORVYN.Studio.Offline.Update.{tag}.zip", f"ORVYN Studio Offline Update {tag}.zip")
    assets = {item.get("name"): item for item in release.get("assets", [])}
    asset = next((assets[candidate] for candidate in accepted if candidate in assets), None)
    if not asset or not isinstance(asset.get("id"), int):
        raise ValueError(f"The GitHub release is missing {name}.")
    size = asset.get("size")
    if not isinstance(size, int) or not 0 < size <= MAX_ASSET:
        raise ValueError("The GitHub update asset has an invalid size.")

    folder.mkdir(parents=True, exist_ok=True)
    partial = folder / f"{uuid.uuid4().hex}.partial"
    destination = folder / "latest.zip"
    try:
        with client.stream("GET", f"{base}/assets/{asset['id']}",
                           headers={**headers, "Accept": "application/octet-stream"}) as response:
            if response.status_code in (301, 302, 303, 307, 308):
                redirect = httpx.URL(response.headers.get("location", ""))
                if redirect.scheme != "https" or redirect.host not in ("release-assets.githubusercontent.com", "objects.githubusercontent.com"):
                    raise ValueError("GitHub sent an unexpected download location.")
                with client.stream("GET", redirect) as download:
                    save_asset(download, partial, size)
            else:
                save_asset(response, partial, size)
        os.replace(partial, destination)
    finally:
        partial.unlink(missing_ok=True)
    return {"version": tag, "path": str(destination)}


def save_asset(response, path, expected):
    check_response(response)
    written = 0
    with path.open("xb") as output:
        for chunk in response.iter_bytes():
            written += len(chunk)
            if written > expected:
                raise ValueError("The download exceeds the published size.")
            output.write(chunk)
    if written != expected:
        raise ValueError("The update download is incomplete. Try again.")


@router.post("/check")
def check_for_update(body: Check):
    config = source()
    if not config["repository"]:
        raise ValueError("Set a GitHub update repository first.")
    token = None
    if config["private_access"]:
        import win32crypt
        try:
            token = win32crypt.CryptUnprotectData(TOKEN.read_bytes(), None, None, None, 0)[1].decode()
        except Exception as error:
            raise ValueError("The saved GitHub token could not be read. Save it again in Settings.") from error
    try:
        with httpx.Client(timeout=30, follow_redirects=False) as client:
            return fetch_update(client, config["repository"], body.version, token, DATA / "updates")
    except httpx.HTTPError as error:
        raise ValueError("Could not reach GitHub. Check the connection and try again.") from error
