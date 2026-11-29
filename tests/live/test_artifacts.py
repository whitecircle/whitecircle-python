from typing import Any

import pytest

from whitecircle import ArtifactContent, BadRequestError, WhiteCircle

from .conftest import assert_known_fields, eventually, png

pytestmark = pytest.mark.live


def test_image_is_checked_synchronously_and_can_be_looked_up(client: WhiteCircle, tag: str) -> None:
    external_artifact_id = f"{tag}-image"
    result = client.artifacts.check(
        ArtifactContent.from_bytes(png(), name="red-square.png"),
        role="user",
        external_artifact_id=external_artifact_id,
        external_session_id=f"{tag}-session",
        metadata={"sdk": {"live": tag}},
    )
    assert_known_fields(result)
    assert (result.status, result.kind, result.external_artifact_id) == ("completed", "image", external_artifact_id)
    assert result.flagged is not None

    by_id = eventually(lambda: client.artifacts.get(result.internal_artifact_id))
    assert_known_fields(by_id)
    assert (by_id.internal_artifact_id, by_id.status) == (result.internal_artifact_id, "completed")
    by_external_id = eventually(lambda: client.artifacts.get_by_external_id(external_artifact_id))
    assert by_external_id.internal_artifact_id == result.internal_artifact_id


def test_flat_metadata_is_rejected_as_artifact_metadata_says(client: WhiteCircle, tag: str) -> None:
    flat: Any = {"sdk_live": tag}
    with pytest.raises(BadRequestError, match="expected a map"):
        client.artifacts.check(ArtifactContent.from_bytes(png()), metadata=flat)
