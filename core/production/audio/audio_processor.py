"""Process narration files and collect the media properties used by rendering."""

from __future__ import annotations

import io
import json
import math
import shutil
import subprocess
import tempfile
import wave
from array import array
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

from core.domain.audio import VoiceProfile
from exceptions.validation import ValidationError


AUDIO_VALIDATOR_VERSION = "audio-validator/1"
_Runner = Callable[..., subprocess.CompletedProcess]


@dataclass(frozen=True)
class AudioProbe:
    audio_format: str
    codec: str
    duration_sec: float
    sample_rate_hz: int
    channels: int
    sample_width_bytes: int | None
    peak_dbfs: float | None
    integrated_loudness_lufs: float | None
    loudness_method: str | None
    max_silence_sec: float | None
    decodable: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ProcessedAudio:
    audio_bytes: bytes
    probe: AudioProbe
    processing: dict[str, Any]


class AudioProcessor:
    def __init__(
        self,
        *,
        ffmpeg_path: str = "ffmpeg",
        runner: _Runner | None = None,
    ) -> None:
        self.ffmpeg_path = ffmpeg_path
        self._runner = runner or subprocess.run

    def probe_bytes(
        self,
        audio_bytes: bytes,
        audio_format: str,
        *,
        sample_rate_hz: int | None = None,
        channels: int | None = None,
    ) -> AudioProbe:
        _validate_signature(audio_bytes, audio_format)
        if audio_format.casefold() == "wav":
            return _probe_wav(audio_bytes)
        if audio_format.casefold() == "pcm":
            if sample_rate_hz is None or channels is None:
                raise ValidationError(
                    "raw PCM probing requires sample rate and channel count"
                )
            wrapped = _write_wav(
                audio_bytes,
                sample_rate=sample_rate_hz,
                channels=channels,
                sample_width=2,
            )
            probe = _probe_wav(wrapped)
            return AudioProbe(
                **{
                    **probe.to_dict(),
                    "audio_format": "pcm",
                    "codec": "pcm_s16le",
                }
            )
        return self._probe_compressed(audio_bytes, audio_format)

    def normalize(
        self,
        audio_bytes: bytes,
        audio_format: str,
        profile: VoiceProfile,
        *,
        source_sample_rate_hz: int | None = None,
        source_channels: int | None = None,
    ) -> ProcessedAudio:
        source_probe = self.probe_bytes(
            audio_bytes,
            audio_format,
            sample_rate_hz=source_sample_rate_hz,
            channels=source_channels,
        )
        if audio_format.casefold() in {"wav", "pcm"}:
            source = audio_bytes
            if audio_format.casefold() == "pcm":
                source = _write_wav(
                    audio_bytes,
                    sample_rate=source_probe.sample_rate_hz,
                    channels=source_probe.channels,
                    sample_width=2,
                )
            normalized, details = _normalize_wav(source, profile)
        else:
            normalized, details = self._normalize_with_ffmpeg(
                audio_bytes,
                audio_format,
                profile,
            )
        normalized_probe = self.probe_bytes(normalized, "wav")
        return ProcessedAudio(
            audio_bytes=normalized,
            probe=normalized_probe,
            processing={
                "source_probe": source_probe.to_dict(),
                "normalized_probe": normalized_probe.to_dict(),
                **details,
            },
        )

    def concatenate_wav(self, parts: Sequence[bytes]) -> ProcessedAudio:
        if not parts:
            raise ValidationError("audio concatenation requires at least one part")
        decoded = [_read_wav(part) for part in parts]
        sample_rate = decoded[0][0]
        channels = decoded[0][1]
        sample_width = decoded[0][2]
        if any(
            (rate, count, width) != (sample_rate, channels, sample_width)
            for rate, count, width, _ in decoded
        ):
            raise ValidationError(
                "audio concatenation requires matching WAV parameters"
            )
        frames = b"".join(item[3] for item in decoded)
        payload = _write_wav(
            frames,
            sample_rate=sample_rate,
            channels=channels,
            sample_width=sample_width,
        )
        return ProcessedAudio(
            audio_bytes=payload,
            probe=_probe_wav(payload),
            processing={
                "method": "pcm_wav_concat",
                "part_count": len(parts),
            },
        )

    def encode_final(
        self,
        wav_bytes: bytes,
        profile: VoiceProfile,
        *,
        final_format: str,
        bitrate_kbps: int,
    ) -> ProcessedAudio:
        if final_format == "wav":
            return ProcessedAudio(
                audio_bytes=wav_bytes,
                probe=_probe_wav(wav_bytes),
                processing={"method": "wav_passthrough"},
            )
        if final_format != "aac":
            raise ValidationError("final audio format must be wav or aac")
        ffmpeg = self._require_tool(self.ffmpeg_path, "FFmpeg")
        with tempfile.TemporaryDirectory(prefix="toyougen_audio_") as temp:
            root = Path(temp)
            source = root / "source.wav"
            target = root / "final.aac"
            source.write_bytes(wav_bytes)
            command = [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(source),
                "-ar",
                str(profile.sample_rate_hz),
                "-ac",
                str(profile.channels),
                "-c:a",
                "aac",
                "-b:a",
                f"{bitrate_kbps}k",
                str(target),
            ]
            self._run_checked(command, "AAC encoding")
            encoded = target.read_bytes()
        return ProcessedAudio(
            audio_bytes=encoded,
            probe=self.probe_bytes(encoded, "aac"),
            processing={
                "method": "ffmpeg_aac",
                "bitrate_kbps": bitrate_kbps,
            },
        )

    def _probe_compressed(
        self,
        audio_bytes: bytes,
        audio_format: str,
    ) -> AudioProbe:
        ffprobe = self._require_ffprobe()
        suffix = "." + audio_format.casefold()
        with tempfile.TemporaryDirectory(prefix="toyougen_probe_") as temp:
            source = Path(temp) / ("source" + suffix)
            source.write_bytes(audio_bytes)
            result = self._run_checked(
                [
                    ffprobe,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration:stream=codec_name,sample_rate,channels",
                    "-of",
                    "json",
                    str(source),
                ],
                "ffprobe",
            )
        try:
            payload = json.loads(result.stdout)
            stream = next(
                item
                for item in payload["streams"]
                if isinstance(item, dict) and item.get("codec_name")
            )
            duration = float(payload["format"]["duration"])
            sample_rate = int(stream["sample_rate"])
            channels = int(stream["channels"])
        except (KeyError, StopIteration, TypeError, ValueError) as exc:
            raise ValidationError("ffprobe returned incomplete audio metadata") from exc
        if duration <= 0 or sample_rate <= 0 or channels not in {1, 2}:
            raise ValidationError("ffprobe returned invalid audio metadata")
        return AudioProbe(
            audio_format=audio_format.casefold(),
            codec=str(stream["codec_name"]),
            duration_sec=round(duration, 4),
            sample_rate_hz=sample_rate,
            channels=channels,
            sample_width_bytes=None,
            peak_dbfs=None,
            integrated_loudness_lufs=None,
            loudness_method=None,
            max_silence_sec=None,
            decodable=True,
        )

    def _normalize_with_ffmpeg(
        self,
        audio_bytes: bytes,
        audio_format: str,
        profile: VoiceProfile,
    ) -> tuple[bytes, dict[str, Any]]:
        ffmpeg = self._require_tool(self.ffmpeg_path, "FFmpeg")
        filters: list[str] = []
        if profile.trim_silence:
            filters.append(
                "silenceremove=start_periods=1:start_duration=0.1:"
                "start_threshold=-50dB:stop_periods=-1:stop_duration=0.5:"
                "stop_threshold=-50dB"
            )
        if profile.normalize_loudness:
            filters.append(
                "loudnorm="
                f"I={profile.loudness_target_lufs}:"
                f"TP={profile.true_peak_dbfs}:LRA=11"
            )
        with tempfile.TemporaryDirectory(prefix="toyougen_normalize_") as temp:
            root = Path(temp)
            source = root / ("source." + audio_format.casefold())
            target = root / "normalized.wav"
            source.write_bytes(audio_bytes)
            command = [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(source),
            ]
            if filters:
                command.extend(["-af", ",".join(filters)])
            command.extend(
                [
                    "-ar",
                    str(profile.sample_rate_hz),
                    "-ac",
                    str(profile.channels),
                    "-c:a",
                    "pcm_s16le",
                    str(target),
                ]
            )
            self._run_checked(command, "audio normalization")
            normalized = target.read_bytes()
        return normalized, {
            "method": "ffmpeg",
            "filters": filters,
        }

    def _require_ffprobe(self) -> str:
        configured = Path(self.ffmpeg_path)
        if configured.parent != Path("."):
            candidate = configured.with_name(
                "ffprobe.exe" if configured.suffix.casefold() == ".exe" else "ffprobe"
            )
            if candidate.is_file():
                return str(candidate)
        located = shutil.which("ffprobe")
        if located:
            return located
        raise ValidationError(
            "ffprobe is required to validate compressed audio"
        )

    @staticmethod
    def _require_tool(value: str, label: str) -> str:
        configured = Path(value)
        if configured.is_file():
            return str(configured)
        located = shutil.which(value)
        if located:
            return located
        raise ValidationError(f"{label} executable was not found: {value}")

    def _run_checked(
        self,
        command: list[str],
        label: str,
    ) -> subprocess.CompletedProcess:
        try:
            result = self._runner(
                command,
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValidationError(f"{label} could not run: {exc}") from exc
        if result.returncode != 0:
            message = str(result.stderr or result.stdout or "").strip()
            raise ValidationError(
                f"{label} failed: {message[:500] or 'unknown error'}"
            )
        return result


def _validate_signature(audio: bytes, audio_format: str) -> None:
    if not isinstance(audio, bytes) or not audio:
        raise ValidationError("audio content must not be empty")
    value = audio_format.casefold()
    valid = {
        "wav": len(audio) >= 12
        and audio[:4] == b"RIFF"
        and audio[8:12] == b"WAVE",
        "mp3": audio.startswith(b"ID3")
        or (
            len(audio) >= 2
            and audio[0] == 0xFF
            and audio[1] & 0xE0 == 0xE0
        ),
        "aac": len(audio) >= 2
        and audio[0] == 0xFF
        and audio[1] & 0xF6 == 0xF0,
        "flac": audio.startswith(b"fLaC"),
        "m4a": len(audio) >= 12 and audio[4:8] == b"ftyp",
        "opus": audio.startswith(b"OggS"),
        "pcm": True,
        "ulaw": True,
        "alaw": True,
    }.get(value)
    if valid is None:
        raise ValidationError(f"unsupported audio format: {audio_format}")
    if not valid:
        raise ValidationError(
            f"{audio_format.upper()} file signature is invalid"
        )


def _probe_wav(audio: bytes) -> AudioProbe:
    sample_rate, channels, sample_width, frames = _read_wav(audio)
    if sample_width != 2:
        raise ValidationError("WAV audio must use 16-bit PCM")
    samples = array("h")
    samples.frombytes(frames)
    peak = max((abs(item) for item in samples), default=0)
    rms = math.sqrt(
        sum(float(item) * float(item) for item in samples)
        / max(1, len(samples))
    )
    peak_dbfs = _dbfs(peak)
    rms_dbfs = _dbfs(rms)
    max_silence = _max_silence_seconds(samples, channels, sample_rate)
    frame_count = len(samples) // channels
    return AudioProbe(
        audio_format="wav",
        codec="pcm_s16le",
        duration_sec=round(frame_count / sample_rate, 4),
        sample_rate_hz=sample_rate,
        channels=channels,
        sample_width_bytes=sample_width,
        peak_dbfs=round(peak_dbfs, 3) if peak_dbfs is not None else None,
        integrated_loudness_lufs=(
            round(rms_dbfs, 3) if rms_dbfs is not None else None
        ),
        loudness_method="pcm_rms_fallback",
        max_silence_sec=round(max_silence, 4),
        decodable=True,
    )


def _normalize_wav(
    audio: bytes,
    profile: VoiceProfile,
) -> tuple[bytes, dict[str, Any]]:
    sample_rate, channels, sample_width, frames = _read_wav(audio)
    if sample_width != 2:
        raise ValidationError("WAV normalization requires 16-bit PCM")
    samples = array("h")
    samples.frombytes(frames)
    samples = _convert_channels(samples, channels, profile.channels)
    channels = profile.channels
    if sample_rate != profile.sample_rate_hz:
        samples = _resample(
            samples,
            channels,
            sample_rate,
            profile.sample_rate_hz,
        )
        sample_rate = profile.sample_rate_hz
    trimmed_frames = 0
    if profile.trim_silence:
        samples, trimmed_frames = _trim_silence(
            samples,
            channels,
            sample_rate,
        )
    gain_db = 0.0
    if profile.normalize_loudness and samples:
        samples, gain_db = _normalize_rms(samples, profile)
    normalized = _write_wav(
        samples.tobytes(),
        sample_rate=sample_rate,
        channels=channels,
        sample_width=2,
    )
    return normalized, {
        "method": "pcm16_fallback",
        "silence_threshold_dbfs": -50.0,
        "trimmed_frames": trimmed_frames,
        "gain_db": round(gain_db, 3),
    }


def _read_wav(audio: bytes) -> tuple[int, int, int, bytes]:
    _validate_signature(audio, "wav")
    try:
        with wave.open(io.BytesIO(audio), "rb") as source:
            if source.getcomptype() != "NONE":
                raise ValidationError("WAV audio must be uncompressed PCM")
            return (
                source.getframerate(),
                source.getnchannels(),
                source.getsampwidth(),
                source.readframes(source.getnframes()),
            )
    except (wave.Error, EOFError) as exc:
        raise ValidationError(f"WAV audio is unreadable: {exc}") from exc


def _write_wav(
    frames: bytes,
    *,
    sample_rate: int,
    channels: int,
    sample_width: int,
) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as target:
        target.setnchannels(channels)
        target.setsampwidth(sample_width)
        target.setframerate(sample_rate)
        target.writeframes(frames)
    return output.getvalue()


def _convert_channels(
    samples: array,
    source_channels: int,
    target_channels: int,
) -> array:
    if source_channels == target_channels:
        return samples
    converted = array("h")
    if source_channels == 2 and target_channels == 1:
        for index in range(0, len(samples), 2):
            converted.append(round((samples[index] + samples[index + 1]) / 2))
        return converted
    if source_channels == 1 and target_channels == 2:
        for sample in samples:
            converted.extend((sample, sample))
        return converted
    raise ValidationError("only mono and stereo channel conversion is supported")


def _resample(
    samples: array,
    channels: int,
    source_rate: int,
    target_rate: int,
) -> array:
    source_frames = len(samples) // channels
    target_frames = max(1, round(source_frames * target_rate / source_rate))
    output = array("h")
    for target_index in range(target_frames):
        position = target_index * source_rate / target_rate
        lower = min(source_frames - 1, int(position))
        upper = min(source_frames - 1, lower + 1)
        fraction = position - lower
        for channel in range(channels):
            first = samples[lower * channels + channel]
            second = samples[upper * channels + channel]
            output.append(round(first + ((second - first) * fraction)))
    return output


def _trim_silence(
    samples: array,
    channels: int,
    sample_rate: int,
) -> tuple[array, int]:
    frame_count = len(samples) // channels
    if frame_count == 0:
        return samples, 0
    threshold = round(32767 * (10 ** (-50 / 20)))
    audible = [
        index
        for index in range(frame_count)
        if max(
            abs(samples[index * channels + channel])
            for channel in range(channels)
        ) > threshold
    ]
    if not audible:
        return samples, 0
    padding = round(sample_rate * 0.1)
    start = max(0, audible[0] - padding)
    end = min(frame_count, audible[-1] + padding + 1)
    trimmed = array("h", samples[start * channels : end * channels])
    return trimmed, frame_count - (end - start)


def _normalize_rms(samples: array, profile: VoiceProfile) -> tuple[array, float]:
    rms = math.sqrt(
        sum(float(item) * float(item) for item in samples)
        / max(1, len(samples))
    )
    if rms <= 0:
        return samples, 0.0
    current_db = 20 * math.log10(rms / 32767)
    desired_gain_db = profile.loudness_target_lufs - current_db
    peak = max(abs(item) for item in samples)
    peak_limit = 32767 * (10 ** (profile.true_peak_dbfs / 20))
    if peak > 0:
        desired_gain_db = min(
            desired_gain_db,
            20 * math.log10(peak_limit / peak),
        )
    gain = 10 ** (desired_gain_db / 20)
    output = array(
        "h",
        (
            max(-32768, min(32767, round(item * gain)))
            for item in samples
        ),
    )
    return output, desired_gain_db


def _max_silence_seconds(
    samples: array,
    channels: int,
    sample_rate: int,
) -> float:
    threshold = round(32767 * (10 ** (-50 / 20)))
    longest = 0
    current = 0
    for index in range(len(samples) // channels):
        audible = any(
            abs(samples[index * channels + channel]) > threshold
            for channel in range(channels)
        )
        if audible:
            longest = max(longest, current)
            current = 0
        else:
            current += 1
    longest = max(longest, current)
    return longest / sample_rate


def _dbfs(value: float) -> float | None:
    if value <= 0:
        return None
    return 20 * math.log10(value / 32767)
