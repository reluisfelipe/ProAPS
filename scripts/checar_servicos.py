"""Checagem opcional de provedores usando somente uma frase fictícia."""

import json
import os
from pathlib import Path

import httpx


ELEVEN = "https://api.elevenlabs.io/v1"
AMD = "https://api.tokenlab.amd.com/v1"
JITSI = "https://meet.jit.si/external_api.js"


def configuration():
    values = {}
    env_file = Path(__file__).resolve().parents[1] / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                key, separator, value = line.partition("=")
                if separator:
                    values[key.strip()] = value.strip()
    return values | dict(os.environ)


def check(eleven_or_jitsi_name, operation):
    try:
        operation()
    except httpx.HTTPStatusError as error:
        print(f"{eleven_or_jitsi_name} — resposta HTTP {error.response.status_code}")
        return False
    except (httpx.RequestError, KeyError, ValueError, TypeError):
        print(f"{eleven_or_jitsi_name} — falha de rede ou resultado inesperado")
        return False
    print(f"{eleven_or_jitsi_name} — OK")
    return True


def require(condition):
    if not condition:
        raise ValueError("Resposta inválida.")


def main():
    settings = configuration()
    eleven_key = settings.get("ELEVENLABS_API_KEY")
    agent_id = settings.get("ELEVENLABS_AGENT_ID")
    voice_id = settings.get("ELEVENLABS_VOICE_ID")
    amd_key = settings.get("AMD_API_KEY")
    amd_model = settings.get("AMD_MODEL")
    amd_base = settings.get("AMD_BASE_URL", AMD).rstrip("/")
    checks = []

    with httpx.Client(timeout=18, follow_redirects=False) as client:
        checks.append(check("Jitsi, acesso ao script", lambda: client.get(JITSI).raise_for_status()))

        if eleven_key and agent_id:
            def token():
                response = client.get(
                    f"{ELEVEN}/convai/conversation/token",
                    params={"agent_id": agent_id},
                    headers={"xi-api-key": eleven_key},
                ).raise_for_status()
                require(response.json()["token"])
            checks.append(check("ElevenLabs, token WebRTC", token))
        else:
            print("ElevenLabs WebRTC — faltam ELEVENLABS_API_KEY e/ou ELEVENLABS_AGENT_ID")

        if eleven_key and voice_id:
            def tts_and_scribe():
                audio = client.post(
                    f"{ELEVEN}/text-to-speech/{voice_id}",
                    headers={"xi-api-key": eleven_key},
                    json={"text": "Este é um teste sintético do ProAPS.", "model_id": "eleven_flash_v2_5"},
                ).raise_for_status()
                require(bool(audio.content))
                transcript = client.post(
                    f"{ELEVEN}/speech-to-text",
                    headers={"xi-api-key": eleven_key},
                    files={"file": ("teste.mp3", audio.content, "audio/mpeg")},
                    data={"model_id": settings.get("ELEVENLABS_SCRIBE_MODEL", "scribe_v1"), "language_code": "por"},
                ).raise_for_status()
                require(bool(transcript.json()["text"].strip()))
            checks.append(check("ElevenLabs, voz e transcrição", tts_and_scribe))
        else:
            print("ElevenLabs voz e transcrição — faltam ELEVENLABS_API_KEY e/ou ELEVENLABS_VOICE_ID")

        if amd_key and amd_model and amd_base == AMD:
            def completion():
                response = client.post(
                    f"{AMD}/chat/completions",
                    headers={"Authorization": f"Bearer {amd_key}"},
                    json={"model": amd_model, "messages": [
                        {"role": "user", "content": 'Retorne somente este objeto JSON: {"status":"ok"}'}
                    ]},
                ).raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
                require(json.loads(content) == {"status": "ok"})
            checks.append(check("AMD Token Lab, saída JSON", completion))
        else:
            print("AMD Token Lab — preencha AMD_API_KEY e AMD_MODEL com o base URL oficial")
    return 0 if len(checks) == 4 and all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
