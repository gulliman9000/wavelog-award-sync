
import os
from pathlib import Path


def load_env_file(path: str | Path) -> None:
    """Load environment variables from a simple KEY=VALUE file.

    Existing operating-system environment variables take precedence.
    """

    env_path = Path(path)

    if not env_path.is_file():
        return

    for line_number, line in enumerate(
        env_path.read_text(encoding="utf-8").splitlines(),
        start=1,
    ):
        line = line.strip()

        # Ignore blank lines and comments.
        if not line or line.startswith("#"):
            continue

        # Allow optional 'export KEY=value' syntax.
        if line.startswith("export "):
            line = line[7:].strip()

        if "=" not in line:
            raise ValueError(
                f"Invalid configuration line {line_number} "
                f"in {env_path.name}."
            )

        key, value = line.split("=", 1)

        key = key.strip()
        value = value.strip()

        if not key:
            raise ValueError(
                f"Missing variable name on line {line_number} "
                f"in {env_path.name}."
            )

        # Remove matching surrounding quotes.
        if (
            len(value) >= 2
            and value[0] == value[-1]
            and value[0] in ("'", '"')
        ):
            value = value[1:-1]

        # Never overwrite variables already supplied by the OS.
        os.environ.setdefault(key, value)
