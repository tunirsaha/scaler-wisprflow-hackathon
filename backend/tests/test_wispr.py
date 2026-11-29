"""Wispr Flow adapter: request shape and error handling against a fake HTTP layer (no network, no key)."""
import base64
import shutil

import pytest

from app.stt import wispr


class Resp:
    def __init__(self, code, data=None, text=""):
        self.status_code, self._d, self.text = code, data or {}, text

    def json(self):
        return self._d


@pytest.fixture
def fake(monkeypatch):
    calls = []
    queue = []

    def post(url, headers=None, json=None, timeout=None):
        calls.append({"url": url, "headers": headers, "json": json})
        return queue.pop(0)

    monkeypatch.setattr(wispr.httpx, "post", post)
    monkeypatch.setattr(wispr, "_to_wav16k", lambda a: b"RIFF" + b"\0" * 40 + b"\1\2" * 100)
    monkeypatch.setenv("WISPR_API_KEY", "test-key")
    monkeypatch.delenv("WISPR_LANGUAGES", raising=False)
    return calls, queue


def test_request_shape_and_result(fake):
    calls, queue = fake
    queue.append(Resp(200, {"text": "10 bags of cement received", "detected_language": "en"}))
    r = wispr.transcribe(b"x", "a.webm")
    assert (r.text, r.language, r.provider) == ("10 bags of cement received", "en", "wispr")
    c = calls[0]
    assert c["url"] == wispr.URL and c["headers"] == {"Authorization": "Bearer test-key"}
    assert base64.b64decode(c["json"]["audio"]).startswith(b"RIFF")
    assert c["json"]["language"][:2] == ["en", "hi"] and "properties" not in c["json"]


def test_retries_with_properties_when_the_api_demands_it(fake):
    calls, queue = fake
    queue += [Resp(422, {"detail": "field required: properties"}), Resp(200, {"text": "ok", "detected_language": "hi"})]
    assert wispr.transcribe(b"x", "a").text == "ok"
    assert "properties" in calls[1]["json"] and len(calls) == 2


def test_retries_without_language_list_when_codes_are_rejected(fake):
    calls, queue = fake
    queue += [Resp(400, {"detail": "unsupported language code"}), Resp(200, {"text": "ok"})]
    assert wispr.transcribe(b"x", "a").text == "ok"
    assert "language" not in calls[1]["json"]


def test_error_message_carries_status_and_detail(fake):
    _, queue = fake
    queue.append(Resp(401, {"detail": "Invalid API key"}))
    with pytest.raises(RuntimeError, match=r"HTTP 401: Invalid API key"):
        wispr.transcribe(b"x", "a")


def test_language_env_override_and_autodetect(fake, monkeypatch):
    calls, queue = fake
    monkeypatch.setenv("WISPR_LANGUAGES", "hi")
    queue.append(Resp(200, {"text": "a"}))
    wispr.transcribe(b"x", "a")
    assert calls[0]["json"]["language"] == ["hi"]
    monkeypatch.setenv("WISPR_LANGUAGES", "")
    queue.append(Resp(200, {"text": "a"}))
    wispr.transcribe(b"x", "a")
    assert "language" not in calls[1]["json"]


def test_audio_over_six_minutes_is_refused(fake, monkeypatch):
    monkeypatch.setattr(wispr, "_to_wav16k", lambda a: b"\0" * (44 + 32000 * 361))
    with pytest.raises(ValueError, match="6 minutes"):
        wispr.transcribe(b"x", "a")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg only exists in the Docker image")
def test_reencode_makes_16k_mono_pcm(tmp_path):
    import subprocess
    import wave

    src = tmp_path / "in.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-ar", "44100", "-ac", "2", str(src)], check=True)
    out = tmp_path / "out.wav"
    out.write_bytes(wispr._to_wav16k(src.read_bytes()))
    with wave.open(str(out)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
