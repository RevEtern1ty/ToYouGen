import shutil
from core.infrastructure.storage.paths import OUTPUT_DIR, DATA_DIR
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.topic_registry import remove_topic


def delete_topic(topic: str) -> None:
    output_path = OUTPUT_DIR / topic
    data_path = DATA_DIR / topic

    # 1. Delete output
    if output_path.exists():
        shutil.rmtree(output_path)
        log(f"🗑 Deleted output: {output_path}")
    else:
        log(f"⚠ No output found for topic: {topic}")

    # 2. Delete data
    if data_path.exists():
        shutil.rmtree(data_path)
        log(f"🗑 Deleted data: {data_path}")
    else:
        log(f"⚠ No data found for topic: {topic}")

    # 3. Remove from registry
    removed = remove_topic(topic)

    if removed:
        log(f"🗂 Removed from registry: {topic}")
    else:
        log(f"⚠ Topic not found in registry: {topic}")

    log(f"🔥 FULL DELETE complete: {topic}")