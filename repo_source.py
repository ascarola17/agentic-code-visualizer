"""Load local directories and shallow public GitHub checkouts for static indexing."""
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir

from repo_index import filesystem_path, index

GITHUB = re.compile(r"https://github\.com/[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9_.-]+/?")


def load_repository(value, *, remote=False):
    value = value.strip()
    if not remote:
        if not value or not filesystem_path(value).is_dir():
            raise ValueError("Choose an existing local directory.")
        root = filesystem_path(value).resolve()
        return root.name or str(root), index(root)
    if not GITHUB.fullmatch(value) or value.rstrip("/").split("/")[-1] in {".", ".."}:
        raise ValueError("Enter a public GitHub HTTPS repository URL.")
    value = value.rstrip("/")
    name = value.rsplit("/", 1)[-1].removesuffix(".git")
    temp_parent = Path(gettempdir())
    with TemporaryDirectory(prefix="codelens-repo-", dir=filesystem_path(temp_parent)) as temp:
        root = Path(temp) / "source"
        git_target = temp_parent / Path(temp).name / "source"
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1",
               "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        try:
            subprocess.run(["git", "-c", "credential.helper=", "-c", "core.longpaths=true",
                            "clone", "--quiet", "--depth", "1",
                            "--no-recurse-submodules", "--template=", "--", value, str(git_target)],
                           check=True, timeout=90, capture_output=True, env=env)
        except FileNotFoundError as exc:
            raise ValueError("Install Git to index GitHub repositories.") from exc
        except subprocess.TimeoutExpired as exc:
            raise ValueError("The GitHub checkout exceeded 90 seconds.") from exc
        except subprocess.CalledProcessError as exc:
            raise ValueError("Git could not clone this public repository. Check the URL and connection.") from exc
        return name, index(root)
