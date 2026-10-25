"""Write the subset of FollowTheMoney schemas OI maps to, flattened with inherited properties.

Usage: python scripts/extract_ftm_schema.py PATH/TO/followthemoney OUTPUT.json
Reads followthemoney/schema/*.yaml from a checkout of https://github.com/opensanctions/followthemoney
(MIT License). Requires PyYAML.
"""
import glob
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import yaml

SCHEMAS = ("Person", "Company", "LegalEntity", "Organization", "Document",
           "Directorship", "Ownership", "UnknownLink")


def main(checkout, output):
    root = Path(checkout)
    data = {}
    for path in sorted(glob.glob(str(root / "followthemoney/schema/*.yaml"))):
        data.update(yaml.safe_load(open(path)))

    def chain(name):
        result = [name]
        for parent in data[name].get("extends") or []:
            result += [p for p in chain(parent) if p not in result]
        return result

    schemas = {}
    for name in SCHEMAS:
        properties = {}
        for ancestor in reversed(chain(name)):
            for prop, spec in (data[ancestor].get("properties") or {}).items():
                properties[prop] = (spec or {}).get("type", "string")
        schemas[name] = {"extends": chain(name)[1:], "abstract": bool(data[name].get("abstract")),
                         "required": data[name].get("required") or [], "edge": data[name].get("edge"),
                         "properties": dict(sorted(properties.items()))}
    commit = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
    version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
    Path(output).write_text(json.dumps({
        "source": "https://github.com/opensanctions/followthemoney", "license": "MIT",
        "version": version, "commit": commit, "schemas": schemas}, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:3])
