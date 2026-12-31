"""Check the current Windows CI shard file assignments from the repository root.

Requires Python with PyYAML. Does not run the workflow or import Dagsmith.
"""
from pathlib import Path

import yaml


def main():
    path = Path(".github/workflows/ci.yml")
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    parts = workflow["jobs"]["backend"]["strategy"]["matrix"]["include"]
    files = {p.as_posix().removeprefix("backend/") for p in Path("backend/tests").glob("test_*.py")}
    shards = {}
    for part in parts:
        args = part["files"].split()
        shards[part["part"]] = (
            files - {arg.removeprefix("--ignore=") for arg in args}
            if all(arg.startswith("--ignore=") for arg in args)
            else set(args)
        )
    missing = files - set.union(*shards.values())
    extra = set.union(*shards.values()) - files
    overlap = {file for file in files if sum(file in shard for shard in shards.values()) > 1}
    print("YAML parsed:", path)
    print("Test files:", len(files))
    for name, shard in shards.items():
        print(name, len(shard))
    print("Missing:", sorted(missing))
    print("Extra:", sorted(extra))
    print("Overlap:", sorted(overlap))
    if missing or extra or overlap:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
