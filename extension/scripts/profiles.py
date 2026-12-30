"""Route a feature to its document reader. The slicing engine is shared."""

from pathlib import Path

if __package__:
    from . import tlc
else:
    import tlc

ROOTS = {Path("specs"): None, tlc.ROOT: tlc}


def reader(path):
    return next((reader for root, reader in ROOTS.items() if root in path.parents), None)


def sources():
    for root in (*ROOTS, Path(".specify/memory")):
        yield from sorted(root.rglob("*.md"))
    for profile in ROOTS.values():
        if profile and profile.STATE.is_file():
            yield profile.STATE


def includes(folder, path):
    profile = reader(folder) if folder else None
    if profile:
        return folder in path.parents or path == profile.STATE
    return folder in path.parents or path.parts[0] == ".specify"


def choose(name):
    if name:
        if not isinstance(name, str):
            raise ValueError("Invalid feature")
        path = Path(name)
        if path.parent in ROOTS and path.name not in (".", ".."):
            options = [path]
        elif path.name == name and name not in (".", ".."):
            options = [root / name for root in ROOTS]
        else:
            raise ValueError("Invalid feature")
    else:
        options = [p for root in ROOTS for p in root.glob("*")]
    folders = [p for p in options if p.is_dir() and p.resolve() == Path.cwd() / p]
    if len(folders) > 1:
        raise ValueError("Choose --feature specs/NAME or --feature .specs/features/NAME")
    if name and not folders:
        raise ValueError("Unknown or unsafe feature")
    return folders[0] if folders else None
