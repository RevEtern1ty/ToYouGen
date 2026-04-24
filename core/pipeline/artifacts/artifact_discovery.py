from pathlib import Path


def discover_artifacts(topic_dir: Path) -> dict[str, str]:
    """
    Rebuild known pipeline artifacts from existing files on disk.
    This allows step auto-skip across separate pipeline runs.
    """

    artifacts: dict[str, str] = {}

    facts_path = topic_dir / "facts.yaml"
    if facts_path.exists():
        artifacts["facts_path"] = str(facts_path)

    script_path = topic_dir / "script.txt"
    if script_path.exists():
        artifacts["script_path"] = str(script_path)

    markdown_path = topic_dir / "script.md"
    if markdown_path.exists():
        artifacts["markdown_path"] = str(markdown_path)

    pdf_path = topic_dir / "script.pdf"
    if pdf_path.exists():
        artifacts["pdf_path"] = str(pdf_path)

    audio_path = topic_dir / "audio.mp3"
    if audio_path.exists():
        artifacts["audio_path"] = str(audio_path)

    audio_meta_path = topic_dir / "audio.json"
    if audio_meta_path.exists():
        artifacts["audio_meta_path"] = str(audio_meta_path)

    images_dir = topic_dir / "images"
    if images_dir.exists() and images_dir.is_dir():
        artifacts["images_dir"] = str(images_dir)

    video_path = topic_dir / "video.mp4"
    if video_path.exists():
        artifacts["video_path"] = str(video_path)

    shorts_dir = topic_dir / "shorts"
    if shorts_dir.exists() and shorts_dir.is_dir():
        artifacts["shorts_dir"] = str(shorts_dir)

    metadata_path = topic_dir / "metadata.json"
    if metadata_path.exists():
        artifacts["metadata_path"] = str(metadata_path)

    return artifacts