"""Build a single-file Python application using the standard library."""

from pathlib import Path
import zipapp

ROOT = Path(__file__).resolve().parent
TARGET = ROOT / "dist" / "MembCheck.pyz"


def include(path: Path) -> bool:
    if path in (Path("LICENSE"), Path("NOTICE"), Path("METHODS.md")):
        return True
    return path.parent == Path("membcheck") and path.suffix in {
        ".py", ".json", ".html", ".js", ".css"
    }


if __name__ == "__main__":
    TARGET.parent.mkdir(exist_ok=True)
    zipapp.create_archive(
        ROOT, TARGET, main="membcheck.__main__:launch", compressed=True, filter=include
    )
    print(f"Built {TARGET} ({TARGET.stat().st_size:,} bytes)")
