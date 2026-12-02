# Images

| | Use when |
| --- | --- |
| `client.artifacts.check(content)` | The image stands alone: an avatar, an upload, a generated image |
| `Event.image(content)` in `events.check()` | The image is part of a conversation or agent run, routed by Conditions |

Supported formats are JPEG, PNG, WebP, GIF, SVG, BMP, ICO and HEIC, up to 20 MB, 8,192 px per side and 50 megapixels.
The format is detected from the bytes, so `mime_type` is optional.

```python
from pathlib import Path

from whitecircle import ArtifactContent

by_url = ArtifactContent.from_url("https://cdn.example.com/avatar.png")  # fetched by White Circle: 5 s, 5 redirects
inline = ArtifactContent.from_bytes(Path("upload.jpg").read_bytes())  # sent as base64
```

## Standalone images

```python
from whitecircle import ArtifactContent, WhiteCircle

client = WhiteCircle()
by_url = ArtifactContent.from_url("https://cdn.example.com/avatar.png")
result = client.artifacts.check(by_url, role="user", external_artifact_id="upload_123")
if result.flagged:
    reject_upload()

client.artifacts.get(result.internal_artifact_id)
client.artifacts.get_by_external_id("upload_123")  # the latest check with this ID
```

`role` matches each Policy's `role_list`: `"assistant"` runs Policies whose `role_list` is `[]` or contains
`"assistant"`, any other role runs `[]` or `"user"`, and no role runs only `role_list=[]`. `environment_id` is
optional here; the key's Environment is used. The API supports only images, not video or website pages, and checks them before it answers.
Right after a check, `get()` and `get_by_external_id()` can raise `NotFoundError` for a few seconds while the
result is stored.

## Images in a conversation

```python
from pathlib import Path

from whitecircle import ArtifactContent, Event, WhiteCircle

client = WhiteCircle()
inline = ArtifactContent.from_bytes(Path("upload.jpg").read_bytes())
meta = {"app": "pharmacy-bot"}
session = "conversation_456"
client.events.check(Event.user("Is this rash serious?", metadata=meta), external_session_id=session)
client.events.check(
    Event.image(inline, role="user", external_artifact_id="upload_456", metadata=meta), external_session_id=session
)
```

If White Circle cannot fetch or decode the image, the result has `event.status == "failed"` and the reason in
`note`.
