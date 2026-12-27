"""Bundle the reviewed exercise subset from a local TalktoFit checkout.

Run manually when updating the mapping. Render only needs the committed output.
See README.md for the pinned revision and dependencies.
"""
import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
OUTPUT = APP / "static" / "exercises-3d"


def build(source: Path):
    data = source / "data"
    web = source / "web"
    models = json.loads((APP / "exercise_3d.json").read_text())
    catalog = {entry["id"]: entry for entry in json.loads((data / "catalog.json").read_text())}
    selected = {}
    assets = set()
    for slug in models.values():
        item = catalog[slug]
        selected[slug] = {key: item[key] for key in ("muscles", "mistakes")}
        for body in ("male", "female"):
            clip = f"clips/{slug}-{body}.bin"
            assets.update((clip, f"skins/{body}.jpg"))
            raw = (data / clip).read_bytes()
            if raw[:4] != b"TTF1":
                raise ValueError(f"Unexpected clip format in {clip}")
            header = json.loads(raw[8:struct.unpack_from("<I", raw, 4)[0]])
            gear = [header.get("prop"), header.get("stationary"), *header.get("rigid", [])]
            gear.extend(piece[0] for piece in header.get("pieces", []))
            parts = ["rigs/" + header["rig"]] + ["equipment/" + name for name in gear if name]
            for part in parts:
                if not re.fullmatch(r"(rigs|equipment)/[a-zA-Z0-9_-]+", part):
                    raise ValueError(f"Unexpected asset name in {clip}")
                assets.update((part + ".bin", part + ".json"))

    OUTPUT.mkdir(parents=True, exist_ok=True)
    # Embed the small amount of metadata in the lazy module, away from the planner payload.
    entry = "export { ExercisePlayer } from './src/player/index.ts';\n"
    entry += "export const catalog = " + json.dumps(selected) + ";\n"
    subprocess.run([
        web / "node_modules/.bin/esbuild", "--bundle", "--format=esm", "--target=es2020",
        "--minify", "--legal-comments=inline", f"--outfile={OUTPUT / 'player.js'}",
    ], cwd=web, input=entry, text=True, check=True)

    for name in sorted(assets):
        target = OUTPUT / name
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(data / name, target)
    licenses = [
        ("Exercise player, motions and models", source / "LICENSE"),
        ("gym3d equipment", data / "equipment/gym3d-LICENSE.txt"),
        ("Three.js", web / "node_modules/three/LICENSE"),
    ]
    (OUTPUT / "LICENSES.txt").write_text("\n\n".join(
        title + "\n\n" + path.read_text().strip() for title, path in licenses) + "\n")
    print(f"Bundled {len(selected)} exercises and {len(assets)} data files.")


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve())
