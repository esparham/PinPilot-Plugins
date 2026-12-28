"""Build reproducible v2 archives and sign the release index in CI."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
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
        bundled_update = meta.get("bundled_update", False)
        requires_pinpilot = meta.get("requires_pinpilot")
        if not isinstance(bundled_update, bool) or (bundled_update and not requires_pinpilot):
            raise ValueError(f"{ident}: bundled updates require a PinPilot version requirement")
        web = folder / "web"
        if any(web.rglob("*.panel.ts")):
            host = Path(os.getenv("PINPILOT_HOST", "../PinPilot")).resolve()
            subprocess.run(["node", str(host / "frontend/app/plugin-ui/panels.mjs"), str(folder.resolve())],
                           check=True, env={k: v for k, v in os.environ.items() if k != "CATALOG_SIGNING_KEY"})
        package = out / f"{ident}.pinpilot.zip"
        with ZipFile(package, "w") as archive:
            for file in sorted(folder.rglob("*")):
                path = file.relative_to(folder)
                if not file.is_file() or any(p.startswith(".") or p in {"__pycache__", "tests", "node_modules", "requirements-test.txt"}
                                             for p in path.parts):
                    continue
                if file.suffix in {".vue", ".ts"}:
                    continue
                if file.is_symlink() or file.suffix in {".key", ".pyc"}:
                    raise ValueError(f"Unexpected package file {file}")
                contents = file.read_bytes()
                if bundled_update and path.parts[0] == "web" and path.suffix == ".html":
                    prefix = f"/plugin-ui/v1/panels/{ident}/"
                    contents = contents.replace(prefix.encode(), f"/api/plugin-assets/{ident}/".encode())
                archive.writestr(ZipInfo(path.as_posix()), contents, compress_type=ZIP_DEFLATED)
        device = meta["devices"][0]
        locales = {f.stem: json.loads(f.read_text()) for f in (folder / "locales").glob("*.json")}

        def localized(field):
            value = device[field]
            if isinstance(value, dict):
                return value
            return {lang: texts.get(value, value) for lang, texts in locales.items()}

        entries[ident] = {
            "plugin_id": ident, "version": meta["version"], "protocol": 2, "sdk": 1,
            "category": folder.parent.name,
            "name": localized("name"),
            "description": localized("description"),
            "sha256": hashlib.sha256(package.read_bytes()).hexdigest(),
        }
        if requires_pinpilot is not None:
            entries[ident]["requires_pinpilot"] = requires_pinpilot
        if bundled_update:
            entries[ident]["bundled_update"] = True
    if not entries:
        raise ValueError("No packages found")
    return list(entries.values())


if __name__ == "__main__":
    out = Path("dist")
    entries = build(Path("plugins"), out)
    current = {entry["plugin_id"] + ".pinpilot.zip" for entry in entries}
    for stale in out.glob("*.pinpilot.zip"):
        if stale.name not in current:
            stale.unlink()
    (out / "catalog.json").unlink(missing_ok=True)
    if tag := os.getenv("RELEASE_TAG"):
        key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(os.environ["CATALOG_SIGNING_KEY"], validate=True))
        payload = json.dumps({"schema": 1, "tag": tag, "plugins": entries}, sort_keys=True)
        (out / "catalog.json").write_text(json.dumps({"payload": payload, "signature": key.sign(payload.encode()).hex()}))
