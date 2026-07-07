from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]
KNOWLEDGE_PATH = ROOT_DIR / "raw_data" / "fortune_info.md"


@dataclass(frozen=True)
class KnowledgeSource:
    path: Path
    content_hash: str
    version_label: str


def load_knowledge() -> KnowledgeSource:
    content = KNOWLEDGE_PATH.read_text(encoding="utf-8")
    return KnowledgeSource(
        path=KNOWLEDGE_PATH,
        content_hash=sha256(content.encode("utf-8")).hexdigest(),
        version_label="fortune_info.md",
    )
