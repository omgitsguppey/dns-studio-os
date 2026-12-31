"""Recover pinned x86-64 tools in an isolated prefix. No root privileges needed."""

import argparse, hashlib, json, subprocess
from pathlib import Path
from shlex import quote

manifest = json.loads(Path(__file__).with_name("native-lock.json").read_text())
core = ("blender", "ffmpeg", "mediainfo", "libmediainfo", "libzen")


def get(key, cache):
    spec = manifest[key]
    p = cache / spec["url"].split("/")[-1]
    bundled = Path("/input/native-cache") / p.name
    if bundled.is_file() and cache == Path("/tmp/dns-cache"):
        p = bundled
    if not p.exists():
        tmp = p.with_suffix(p.suffix + ".part")
        subprocess.run(
            [
                "curl",
                "-fLsS",
                "--proto",
                "=https",
                "--proto-redir",
                "=https",
                "--retry",
                "2",
                "--max-time",
                "480",
                "-o",
                str(tmp),
                spec["url"],
            ],
            check=True,
        )
        source = tmp
    else:
        source = p
    with source.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != spec["sha256"]:
            raise ValueError("Unexpected digest for " + key)
    if source != p:
        source.replace(p)
    return p


def install(prefix, cache, full=False):
    cache.mkdir(parents=True, exist_ok=True)
    bin = prefix / "bin"
    bin.mkdir(parents=True, exist_ok=True)

    def wrapper(name, cmd):
        p = bin / name
        if p.is_symlink():
            raise ValueError("Use a separate prefix")
        p.write_text("#!/bin/bash\n" + cmd + ' "$@"\n')
        p.chmod(0o755)

    for key in manifest if full else core:
        stamp = prefix / ("." + key + "-" + manifest[key]["sha256"])
        needs_player = full and key == "ffmpeg" and not (bin / "ffplay").is_file()
        if stamp.exists() and not needs_player:
            continue
        p = get(key, cache)
        print("Installing", key, flush=True)
        if key in ("blender", "ffmpeg", "node"):
            target = prefix / key
            target.mkdir(exist_ok=True)
            args = ["tar", "-xf", str(p), "-C", str(target), "--strip-components=1"]
            if key == "ffmpeg" and not full:
                args += ["--exclude=*/bin/ffplay"]
            subprocess.run(args, check=True)
            for name in dict(
                blender=["blender"],
                ffmpeg=["ffmpeg", "ffprobe"] + (["ffplay"] if full else []),
                node=["node", "npm", "npx"],
            )[key]:
                exe = target / ("" if key == "blender" else "bin") / name
                link = bin / name
                if link.is_symlink():
                    link.unlink()
                link.symlink_to(exe)
        elif key in ("mediainfo", "libmediainfo", "libzen"):
            target = prefix / "media"
            subprocess.run(["dpkg-deb", "--extract", p, target], check=True)
            wrapper(
                "mediainfo",
                "LD_LIBRARY_PATH="
                + quote(str(target / "usr/lib/x86_64-linux-gnu"))
                + " exec "
                + quote(str(target / "usr/bin/mediainfo")),
            )
        elif key == "godot":
            subprocess.run(["unzip", "-o", p, "-d", prefix], check=True)
            wrapper(key, "exec " + quote(str(prefix / p.stem)))
        else:
            target = prefix / key
            target.mkdir(exist_ok=True)
            p.chmod(0o700)
            subprocess.run(
                [p, "--appimage-extract"],
                cwd=target,
                stdout=subprocess.DEVNULL,
                check=True,
            )
            app = target / "squashfs-root"
            cmd = "exec " + quote(str(app / "AppRun"))
            wrapper(key, cmd)
            if key == "gimp":
                console = app / "ConsoleRun"
                console.write_text(
                    (app / "AppRun")
                    .read_text()
                    .replace(
                        "/usr/bin/org.gimp.GIMP.Stable", "/usr/bin/gimp-console-3.2"
                    )
                )
                console.chmod(0o755)
                wrapper("gimp-console", "exec " + quote(str(console)))
            if key == "freecad":
                wrapper("freecadcmd", cmd + " freecadcmd")
            if key == "kdenlive":
                wrapper(
                    "melt",
                    "this_dir="
                    + quote(str(app))
                    + '\nsource "$this_dir"/apprun-hooks/craft-runenv-hook.sh\nexport LD_LIBRARY_PATH="$this_dir/usr/lib:$this_dir/usr/lib/x86_64-linux-gnu"\nexec "$this_dir/usr/bin/melt"',
                )
        stamp.touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--prefix", type=Path, default=Path.home() / ".local/opt/dns-runtime-0.2"
    )
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/dns-tools")
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    install(args.prefix.resolve(), args.cache.resolve(), args.full)
