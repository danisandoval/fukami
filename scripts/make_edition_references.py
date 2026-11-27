#!/usr/bin/env python3
"""Write the reference manifests of a new game edition from a generation you just made.

Maintainer tool for adding an edition (config/editions/<id>/). It reads generated/rr5 as produced by
`scripts/fukami_generate.py --edition <id> --bootstrap` (which calls write_references) and writes, into the edition's reference
directory, the same five files config/rr5 holds for the USA release:

  source-manifest.json, gate3-accounted-generation-manifest.json, native-manifest.json,
  vu-manifest.json, vu-programs.json

They contain hashes, sizes and generator identities only, never game code. After that, every
`fukami_generate.py --edition <id>` run must reproduce them byte for byte.

    python3 scripts/make_edition_references.py --edition pal --recompiler-build DIR --run-dir DIR
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "generated/rr5"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def entries(directory: Path) -> list[dict]:
    return [{"path": p.name, "sha256": sha(p), "size": p.stat().st_size}
            for p in sorted(directory.iterdir(), key=lambda p: p.name) if p.is_file()]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def write_references(edition: dict, recompiler_build: Path, run_dir: Path) -> None:
    """Write source-manifest.json and gate3-accounted-generation-manifest.json (reference dir and
    generated/rr5) plus the VU references, from the generation in generated/rr5."""
    ref = ROOT / edition["references"]
    usa = json.loads((ROOT / "config/rr5/source-manifest.json").read_text())
    build = recompiler_build.resolve()
    analyzer = build / "ps2recomp/ps2xAnalyzer/ps2_analyzer"
    recompiler = build / "ps2recomp/ps2xRecomp/ps2_recomp"
    generated = entries(GEN / "output")
    accounted = {
        "schema": "rrv-gate3-accounted-generation-v1",
        "edition": edition["id"],
        "producer_commit": usa["recompiler"]["producer_commit"],
        "recompiler_sha256": sha(recompiler),
        "analyzer_sha256": sha(analyzer),
        "effective_config_sha256": sha(run_dir.resolve() / "rrv.toml"),
        "user_elf_sha256": edition["elf_sha256"],
        "generated": generated,
    }
    accounted_text = json.dumps(accounted, indent=1, sort_keys=True) + "\n"
    accounted_sha = hashlib.sha256(accounted_text.encode()).hexdigest()
    source = {
        "schema_version": 2,
        "kind": "generated-cpp-source",
        "read_only": True,
        "edition": edition["id"],
        "note": f"Reference generation of {edition['title']} ({edition['elf_name']}), made with "
                "scripts/make_edition_references.py. Read-only: never hand-edit.",
        "game_input": {"identifier": f"owner-local-{edition['id']}", "sha256": edition["elf_sha256"]},
        "recompiler": {
            "path": "third_party/ps2recomp",
            "producer_commit": usa["recompiler"]["producer_commit"],
            "producer_tree": usa["recompiler"]["producer_tree"],
            "rrv_commit_at_freeze": git("rev-parse", "HEAD"),
            "recompiler_sha256": accounted["recompiler_sha256"],
            "analyzer_sha256": accounted["analyzer_sha256"],
            "effective_config_sha256": accounted["effective_config_sha256"],
        },
        "accounted_generation_manifest": {"path": "generated/rr5/gate3-accounted-generation-manifest.json",
                                          "sha256": accounted_sha},
        "generated": {"directory": "output", "file_count": len(generated), "files": generated},
        "legacy_stubs": {"directory": "legacy-stubs", "files": entries(GEN / "legacy-stubs")},
    }
    ref.mkdir(parents=True, exist_ok=True)
    (ref / "gate3-accounted-generation-manifest.json").write_text(accounted_text)
    (GEN / "gate3-accounted-generation-manifest.json").write_text(accounted_text)
    text = json.dumps(source, indent=1) + "\n"
    (ref / "source-manifest.json").write_text(text)
    (GEN / "source-manifest.json").write_text(text)
    for name, rel in (("vu-manifest.json", "vu/manifest.json"), ("vu-programs.json", "vu/programs.json")):
        shutil.copy2(GEN / rel, ref / name)
    print(f"wrote {ref.relative_to(ROOT)}: {len(generated)} generated files, accounted {accounted_sha[:16]}...")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--edition", required=True)
    ap.add_argument("--recompiler-build", type=Path, required=True, help="the build fukami_generate.py used")
    ap.add_argument("--run-dir", type=Path, required=True, help="the extract dir fukami_generate.py used")
    args = ap.parse_args()
    edition = json.loads((ROOT / "config/editions" / args.edition / "edition.json").read_text())
    write_references(edition, args.recompiler_build, args.run_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
