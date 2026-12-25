"""Build reproducible v2 archives and sign the release index in CI."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def build(root, out):
    out.mkdir(exist_ok=True)
    entries = {}
    for manifest in sorted(root.glob("*/*/plugin.json")):
        folder = manifest.parent
        meta = json.loads(manifest.read_text())
        ident = meta["plugin_id"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", ident) or ident in entries:
            raise ValueError(f"Invalid or duplicate plugin ID {ident}")
        if meta["protocol"] != 2 or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", meta["version"]):
            raise ValueError(f"Invalid protocol or version for {ident}")
        package = out / f"{ident}.pinpilot.zip"
        with ZipFile(package, "w") as archive:
            for file in sorted(folder.rglob("*")):
                path = file.relative_to(folder)
                if not file.is_file() or any(p.startswith(".") or p == "__pycache__" for p in path.parts):
                    continue
                if file.is_symlink() or file.suffix in {".key", ".pyc"}:
                    raise ValueError(f"Unexpected package file {file}")
                archive.writestr(ZipInfo(path.as_posix()), file.read_bytes(), compress_type=ZIP_DEFLATED)
        device = meta["devices"][0]
        locales = {f.stem: json.loads(f.read_text()) for f in (folder / "locales").glob("*.json")}
        entries[ident] = {
            "plugin_id": ident, "version": meta["version"], "protocol": 2, "sdk": 1,
            "category": device["category"],
            "name": {lang: texts[device["name"]] for lang, texts in locales.items()},
            "description": {lang: texts[device["description"]] for lang, texts in locales.items()},
            "sha256": hashlib.sha256(package.read_bytes()).hexdigest(),
        }
    if not entries:
        raise ValueError("No packages found")
    return list(entries.values())


if __name__ == "__main__":
    out = Path("dist")
    entries = build(Path("plugins"), out)
    if tag := os.getenv("RELEASE_TAG"):
        key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(os.environ["CATALOG_SIGNING_KEY"], validate=True))
        payload = json.dumps({"schema": 1, "tag": tag, "plugins": entries}, sort_keys=True)
        (out / "catalog.json").write_text(json.dumps({"payload": payload, "signature": key.sign(payload.encode()).hex()}))
