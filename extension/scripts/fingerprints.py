from hashlib import sha256
import subprocess


def _file_hash(path):
    if not path.is_file():
        raise ValueError(f"Expected a regular verification input: {path}")
    with path.open("rb") as stream:
        checksum = sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
        return checksum.hexdigest()


def revision():
    try:
        process = subprocess.run(["git", "rev-parse", "--verify", "HEAD"],
                                 capture_output=True, text=True, timeout=5)
        return process.stdout.strip() if process.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None
