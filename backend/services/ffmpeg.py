import asyncio
import logging
from pathlib import Path

import ffmpeg

from config import settings

logger = logging.getLogger(__name__)


def _ffmpeg_bin() -> str:
    return settings.FFMPEG_BINARY


async def extract_audio(video_path: str) -> str:
    """Extract 16 kHz mono WAV from video. Returns the WAV file path."""
    out_path = str(Path(video_path).with_suffix(".wav"))

    def _run() -> None:
        try:
            (
                ffmpeg
                .input(video_path)
                .output(out_path, ar=16000, ac=1, acodec="pcm_s16le")
                .overwrite_output()
                .run(cmd=_ffmpeg_bin(), quiet=True)
            )
        except ffmpeg.Error as exc:
            stderr = exc.stderr.decode() if isinstance(exc.stderr, bytes) else str(exc.stderr)
            raise RuntimeError(f"FFmpeg audio extraction failed: {stderr}") from exc

    logger.info("Extracting audio: %s", video_path)
    await asyncio.to_thread(_run)
    logger.info("Audio ready: %s", out_path)
    return out_path


async def extract_frames(video_path: str, fps: float = 2.0) -> list[str]:
    """Extract JPEG frames at fps. Returns sorted list of frame file paths."""
    frames_dir = Path(video_path).parent / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    pattern = str(frames_dir / "frame_%04d.jpg")

    def _run() -> list[str]:
        try:
            (
                ffmpeg
                .input(video_path)
                .output(pattern, vf=f"fps={fps}", **{"qscale:v": 2})
                .overwrite_output()
                .run(cmd=_ffmpeg_bin(), quiet=True)
            )
        except ffmpeg.Error as exc:
            stderr = exc.stderr.decode() if isinstance(exc.stderr, bytes) else str(exc.stderr)
            raise RuntimeError(f"FFmpeg frame extraction failed: {stderr}") from exc

        return sorted(str(p) for p in frames_dir.glob("frame_*.jpg"))

    logger.info("Extracting frames at %.1f fps: %s", fps, video_path)
    frame_paths = await asyncio.to_thread(_run)
    logger.info("Extracted %d frames → %s", len(frame_paths), frames_dir)
    return frame_paths
