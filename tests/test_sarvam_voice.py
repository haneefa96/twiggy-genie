from types import SimpleNamespace

from backend.services.sarvam_voice_service import SarvamVoiceService


class FakeSpeechToText:
    def transcribe(self, **kwargs):
        assert kwargs["model"] == "saaras:v4"
        assert kwargs["mode"] == "codemix"
        return SimpleNamespace(
            transcript="Mujhe ek Masala Dosa chahiye",
            request_id="test-request",
        )


class FakeTextToSpeech:
    def convert(self, **kwargs):
        assert kwargs["model"] == "bulbul:v4-flash"
        return SimpleNamespace(
            audios=["YmFzZTY0LWF1ZGlv"],
            request_id="test-request",
        )


class FakeSarvamClient:
    speech_to_text = FakeSpeechToText()
    text_to_speech = FakeTextToSpeech()


def test_sarvam_voice_models_and_payload(monkeypatch):
    monkeypatch.setattr(SarvamVoiceService, "_client", staticmethod(lambda: FakeSarvamClient()))
    stt = SarvamVoiceService.transcribe(b"audio", "voice.webm", "audio/webm")
    tts = SarvamVoiceService.synthesize("Masala Dosa chahiye", "hi-IN")
    assert stt["model"] == "saaras:v4"
    assert stt["transcript"] == "Mujhe ek Masala Dosa chahiye"
    assert tts["model"] == "bulbul:v4-flash"
    assert tts["mime_type"] == "audio/wav"
