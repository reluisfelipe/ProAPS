"""Integrações externas do protótipo. Credenciais permanecem no servidor."""

import asyncio
import json
import os
from urllib.parse import quote

import httpx


ELEVEN_URL = "https://api.elevenlabs.io/v1"
AMD_URL = "https://api.tokenlab.amd.com/v1"
MAX_MEDIA = 6 * 1024 * 1024


class ProviderError(Exception):
    pass


class ProviderTemporarilyUnavailable(ProviderError):
    def __init__(self, reason, delay=0.6):
        super().__init__("O serviço externo está temporariamente indisponível.")
        self.reason = reason
        self.delay = delay


class ProviderNotConfigured(ProviderError):
    pass


class Providers:
    def __init__(self, client, *, amd_model=None):
        self.client = client
        self.eleven_key = os.getenv("ELEVENLABS_API_KEY")
        self.agent_id = os.getenv("ELEVENLABS_AGENT_ID")
        self.voice_id = os.getenv("ELEVENLABS_VOICE_ID")
        self.scribe_model = os.getenv("ELEVENLABS_SCRIBE_MODEL", "scribe_v1")
        self.amd_key = os.getenv("AMD_API_KEY")
        self.amd_model = amd_model or os.getenv("AMD_MODEL")

    async def json_request(self, method, url, **options):
        try:
            response = await self.client.request(method, url, **options)
            if response.status_code in {429, 502, 503, 504}:
                delay = response.headers.get("Retry-After")
                raise ProviderTemporarilyUnavailable(
                    "limite_requisicoes" if response.status_code == 429 else "indisponibilidade_temporaria",
                    float(delay) if delay and delay.isascii() and delay.isdigit() and len(delay) < 8 else 1.0,
                )
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError
            return result
        except httpx.TransportError as error:
            raise ProviderTemporarilyUnavailable("falha_conexao") from error
        except (httpx.HTTPError, ValueError) as error:
            raise ProviderError("O serviço externo está indisponível ou retornou dados inválidos.") from error

    def eleven_headers(self):
        if not self.eleven_key:
            raise ProviderError("Configure a chave da ElevenLabs no servidor.")
        return {"xi-api-key": self.eleven_key}

    async def voice_token(self):
        if not self.agent_id:
            raise ProviderError("Configure o agente ElevenLabs no servidor.")
        result = await self.json_request(
            "GET", f"{ELEVEN_URL}/convai/conversation/token",
            headers=self.eleven_headers(), params={"agent_id": self.agent_id}, timeout=8,
        )
        if not all(isinstance(result.get(key), str) and result[key] for key in ("token", "conversation_id")):
            raise ProviderError("A ElevenLabs não retornou uma sessão WebRTC válida.")
        return result

    async def conversation_authorized(self, conversation_id, started_at=None):
        consent = await self._conversation_flag(conversation_id, "proaps_consentimento_final", started_at)
        return consent and await self._conversation_flag(conversation_id, "proaps_identidade_confirmada", started_at)

    async def _conversation_flag(self, conversation_id, field, started_at):
        params = {"agent_id": self.agent_id, "data_collection_ids": field, "summary_mode": "exclude", "page_size": 100}
        if type(started_at) is int:
            params["call_start_after_unix"] = started_at - 60
        for attempt in range(12):
            page_params = dict(params)
            for _ in range(3):
                page = await self.json_request("GET", f"{ELEVEN_URL}/convai/conversations",
                                               headers=self.eleven_headers(), params=page_params, timeout=6)
                rows = page.get("conversations")
                if not isinstance(rows, list):
                    raise ProviderError("A ElevenLabs não devolveu a lista de autorizações.")
                row = next((item for item in rows if isinstance(item, dict)
                            and item.get("conversation_id") == conversation_id), None)
                if row is not None:
                    if row.get("agent_id") != self.agent_id:
                        raise ProviderError("A autorização pertence a outro agente.")
                    if row.get("status") == "failed":
                        return False
                    fields = row.get("data_collection_results")
                    value = fields.get(field) if isinstance(fields, dict) else None
                    if row.get("status") == "done" and type(value) is bool:
                        return value
                    break
                cursor = page.get("next_cursor")
                if not page.get("has_more") or not isinstance(cursor, str) or not cursor:
                    break
                page_params["cursor"] = cursor
            if attempt < 11:
                await asyncio.sleep(1.5)
        raise ProviderError("A análise de autorização ainda não está disponível.")

    async def conversation(self, conversation_id):
        url = f"{ELEVEN_URL}/convai/conversations/{quote(conversation_id, safe='')}"
        for attempt in range(12):
            result = await self.json_request("GET", url, headers=self.eleven_headers(), timeout=6)
            if result.get("conversation_id") != conversation_id or result.get("agent_id") != self.agent_id:
                raise ProviderError("A conversa retornada não pertence à sessão autorizada.")
            if result.get("status") == "done":
                return result
            if result.get("status") == "failed":
                break
            if attempt < 11:
                await asyncio.sleep(1.5)
        raise ProviderError("A transcrição da ligação ainda não está disponível.")

    async def audio_request(self, method, url, **options):
        try:
            async with self.client.stream(method, url, headers=self.eleven_headers(), **options) as response:
                response.raise_for_status()
                mime = response.headers.get("content-type", "").split(";")[0]
                if mime not in {"audio/mpeg", "audio/wav", "audio/x-wav", "audio/mp3", "audio/mpga", "audio/ogg", "audio/webm"}:
                    raise ProviderError("Formato de áudio inesperado.")
                data = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(data) + len(chunk) > MAX_MEDIA:
                        raise ProviderError("Áudio excede o limite da demonstração.")
                    data.extend(chunk)
                if not data:
                    raise ProviderError("O serviço retornou um áudio vazio.")
                return bytes(data), mime
        except httpx.HTTPError as error:
            raise ProviderError("O áudio ainda não está disponível.") from error

    async def conversation_audio(self, conversation_id):
        return await self.audio_request(
            "GET", f"{ELEVEN_URL}/convai/conversations/{quote(conversation_id, safe='')}/audio", timeout=10,
        )

    async def scribe(self, audio, mime):
        result = await self.json_request(
            "POST", f"{ELEVEN_URL}/speech-to-text", headers=self.eleven_headers(), timeout=35,
            files={"file": ("consulta." + mime.split("/")[-1], audio, mime)},
            data={"model_id": self.scribe_model, "language_code": "por", "diarize": "true", "tag_audio_events": "false"},
        )
        turns = []
        words = result.get("words") or []
        if not isinstance(words, list):
            raise ProviderError("Estrutura de transcrição inválida.")
        for word in words:
            if not isinstance(word, dict) or not isinstance(word.get("text"), str):
                raise ProviderError("Trecho de transcrição inválido.")
            speaker = word.get("speaker_id")
            if not speaker:
                if turns and word.get("type") == "spacing":
                    turns[-1][1].append(word.get("text", " "))
                continue
            if not isinstance(speaker, str):
                raise ProviderError("Identificador de locutor inválido.")
            if not turns or turns[-1][0] != speaker:
                turns.append((speaker, []))
            turns[-1][1].append(word.get("text", ""))
        transcript = "\n".join(f"{speaker}: {''.join(words).strip()}" for speaker, words in turns if "".join(words).strip())
        text = transcript or result.get("text", "")
        if not isinstance(text, str) or not text.strip():
            raise ProviderError("A consulta não retornou uma transcrição utilizável.")
        return text

    async def speech(self, text):
        if not self.voice_id:
            raise ProviderError("Configure a voz da demonstração no servidor.")
        return await self.audio_request(
            "POST", f"{ELEVEN_URL}/text-to-speech/{quote(self.voice_id, safe='')}", timeout=12,
            json={"text": text, "model_id": "eleven_flash_v2_5"},
        )

    async def complete(self, prompt, payload):
        if not self.amd_key or not self.amd_model:
            raise ProviderNotConfigured("Configure o acesso ao AMD Token Lab no servidor.")
        result = await self.json_request(
            "POST", f"{AMD_URL}/chat/completions", headers={"Authorization": f"Bearer {self.amd_key}"},
            json={
                "model": self.amd_model, "temperature": 0.1, "max_tokens": 2400,
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
                ],
            },
            timeout=34,
        )
        try:
            raw = result["choices"][0]["message"]["content"].strip()
            if raw.startswith("\x60\x60\x60") and raw.endswith("\x60\x60\x60"):
                raw = raw.split("\n", 1)[1][:-3].strip()
            data = json.loads(raw)
            if isinstance(data, dict):
                return data
        except (AttributeError, TypeError, KeyError, IndexError, ValueError):
            pass
        raise ProviderError("O AMD Token Lab não retornou o objeto esperado.")
