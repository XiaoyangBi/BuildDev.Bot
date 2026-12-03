"""BuildDev.Bot 端侧语音转写服务。

[INPUT]: 依赖 faster_whisper、av、numpy（缺失时降级报错）；依赖标准库 os、io、typing
[OUTPUT]: 导出 DictationService、DictationUnavailable
[POS]: 端侧转写层。它懒加载 faster-whisper 模型，把音频字节解码为 16kHz 单声道数组后转写为文本。server.py 的 /dictation/transcribe 端点调用它。它不录音、不持久化音频。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""

from __future__ import annotations

import io
import asyncio
import base64
import binascii
import os
from typing import Any

import numpy as np


class DictationUnavailable(RuntimeError):
    """端侧转写引擎未安装或加载失败。"""


class DictationService:
    """懒加载 faster-whisper 模型，提供音频字节到文本的端侧转写。"""

    def __init__(self, model_size: str | None = None) -> None:
        self._model_size = model_size or os.getenv("KORENEXT_DICTATION_MODEL", "small")
        self._model: Any | None = None
        self._lock = asyncio.Lock()

    async def from_rpc(self, params: dict) -> dict:
        encoded, language = params.get("audio"), params.get("language")
        if not isinstance(encoded, str) or not 0 < len(encoded) <= 4 * 1024 * 1024 or language not in ("en", "zh"):
            raise ValueError("Invalid dictation language or recording size (maximum 3 MiB)")
        try:
            audio = base64.b64decode(encoded, validate=True)
        except binascii.Error as exc:
            raise ValueError("Invalid recording encoding") from exc
        return await self.transcribe(audio, language)

    def _load(self) -> Any:
        if self._model is not None:
            return self._model
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except ImportError as exc:
            raise DictationUnavailable(
                "未安装 faster-whisper。请在后端 venv 执行：pip install faster-whisper"
            ) from exc
        # int8 在 CPU 上速度与精度平衡最佳；device="auto" 自动选 CPU/GPU
        self._model = WhisperModel(self._model_size, device="auto", compute_type="int8")
        return self._model

    def _decode_audio(self, audio_bytes: bytes) -> np.ndarray:
        """把任意格式音频字节解码为 16kHz 单声道 float32 numpy 数组。

        自行用 av 解码，绕过 faster-whisper 内部 av.open(metadata_errors=...)
        在新版 PyAV 上不兼容的问题。
        """
        try:
            import av  # type: ignore
        except ImportError as exc:
            raise DictationUnavailable("未安装 av（PyAV），无法解码音频。") from exc

        container = av.open(io.BytesIO(audio_bytes))
        stream = container.streams.audio[0]
        # 重采样为 16kHz 单声道 s16
        resampler = av.audio.resampler.AudioResampler(
            format="s16", layout="mono", rate=16000
        )
        chunks: list[np.ndarray] = []
        for frame in container.decode(stream):
            for resampled in resampler.resample(frame):
                arr = resampled.to_ndarray()
                # to_ndarray 返回 shape (channels, samples)；单声道即 (1, N)
                if arr.ndim == 2:
                    arr = arr[0]
                chunks.append(arr.astype(np.float32) / 32768.0)
        container.close()
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(chunks)

    async def transcribe(self, audio_bytes: bytes, language: str | None = None) -> dict[str, Any]:
        """把音频字节转写为文本。返回 {text, language, engine}。"""
        async with self._lock:
            return await asyncio.to_thread(self._transcribe, audio_bytes, language)

    def _transcribe(self, audio_bytes: bytes, language: str | None) -> dict[str, Any]:
        model = self._load()
        audio = self._decode_audio(audio_bytes)
        if audio.size == 0:
            return {"text": "", "language": language, "engine": f"faster-whisper/{self._model_size}"}
        try:
            segments, info = model.transcribe(
                audio,
                language=language,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500),
            )
            text = "".join(seg.text for seg in segments).strip()
            return {
                "text": text,
                "language": getattr(info, "language", language),
                "engine": f"faster-whisper/{self._model_size}",
            }
        except Exception as exc:
            raise DictationUnavailable(f"转写失败：{exc}") from exc
