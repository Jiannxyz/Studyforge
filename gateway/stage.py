"""Stage the allowlisted Railway build context without uploading the desktop project."""

from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (
    "app_logging.py",
    "data/__init__.py",
    "data/paths.py",
    "services/__init__.py",
    "services/ai_payload.py",
    "services/ai_port.py",
    "services/application_errors.py",
    "services/llm_client.py",
)


def stage(target: Path) -> None:
    """Fail on any extra files instead of uploading local data or development secrets."""
    files = {path: ROOT / "src" / path for path in SOURCE}
    for name in ("Dockerfile", "requirements.txt", "app.py"):
        files[name] = ROOT / "gateway" / name
    for path in target.rglob("*"):
        if path.is_symlink() or (
            not path.is_dir() and path.relative_to(target).as_posix() not in files
        ):
            raise ValueError("Unexpected files in staging folder. Use a clean directory.")
    for name, source in files.items():
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        copyfile(source, destination)


if __name__ == "__main__":
    stage(ROOT / "dist" / "railway")
