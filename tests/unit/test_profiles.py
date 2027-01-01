"""What differs between models is data, and a model without any still works."""

import json

import pytest
from fastapi.testclient import TestClient

from engine.models.adapter import Message, ModelRequest
from engine.models.openrouter import request_body
from engine.models.profiles import PROFILES, Profile, find_profile, judge_for

from ..conftest import ScriptedClient, new_story, play

UNKNOWN = "some-maker/model-9"


def body(profile: Profile, job: str = "narrator") -> dict[str, object]:
    return request_body(ModelRequest(job, profile, (Message("user", "hi"),), json=job == "check"))


def test_a_model_without_a_file_is_asked_for_nothing_special() -> None:
    profile = find_profile(UNKNOWN)
    assert profile is not None
    for job in ("narrator", "check"):
        sent = body(profile, job)
        assert sent["model"] == UNKNOWN
        assert not {"reasoning", "temperature", "response_format"} & set(sent)
        routing = sent["provider"]
        assert isinstance(routing, dict)
        assert "order" not in routing and routing["zdr"] is True and routing["max_price"]
    assert judge_for(profile).judges


def test_a_model_without_a_file_plays_with_the_check_on(
    client: TestClient, paid: ScriptedClient
) -> None:
    story = new_story(client)
    url = f"/api/stories/{story['id']}"
    assert client.patch(url, json={"model": UNKNOWN}).json()["model"] == UNKNOWN
    assert play(client, story["id"], "Go.")["type"] == "saved"
    assert paid.requests[-1].profile.id == UNKNOWN
    assert [request.job for request in paid.behind] == ["check"]
    assert client.patch("/api/settings", json={"default_model": UNKNOWN}).status_code == 200


@pytest.mark.parametrize("wrong", ["none", "a/b/c", "a b/c", "", "../x y"])
def test_a_name_that_cant_be_a_model_is_refused(client: TestClient, wrong: str) -> None:
    assert client.patch("/api/settings", json={"default_model": wrong}).status_code == 422


def test_sampling_comes_from_the_file_and_fits_the_job() -> None:
    for profile in PROFILES.values():
        if profile.client == "practice":
            continue
        assert body(profile).get("temperature") == profile.sampling.get("temperature")
        assert body(profile, "check")["temperature"] == 0
        assert "plan" not in profile.steps
        assert profile.host not in json.dumps(body(PROFILES["practice"]))


def test_extra_wording_reaches_only_its_own_model(
    client: TestClient, paid: ScriptedClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    one, other = [key for key in PROFILES if key != "practice"][:2]
    with_words = PROFILES[one].model_copy(update={"wording": "ZQ mind the gap."})
    monkeypatch.setitem(PROFILES, one, with_words)
    story = new_story(client)["id"]
    for model, there in ((one, True), (other, False)):
        client.patch(f"/api/stories/{story}", json={"model": model})
        play(client, story, "Go.")
        assert ("ZQ mind the gap." in paid.requests[-1].messages[-1].content) is there
