from .store import ROOT, need, uid, now, row, space
import os, hashlib, json, csv, io, math, zipfile
from pathlib import Path
from PIL import Image, ImageOps, ImageStat, ImageFilter, ImageDraw

Image.MAX_IMAGE_PIXELS = 24_000_000
TYPES = ("reference", "wardrobe", "pose", "environment")


def path(a):
    return ROOT / "assets" / a["space"] / a["hash"]


def timing(raw):
    text = raw.decode("utf-8-sig")
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        start = float(r["word_start_seconds"])
        end = float(r["word_end_seconds"])
        role = r["voice_design"].strip()
        word = r["word"].strip()
        need(
            0 <= start < end <= 36000 and word and len(word) <= 64 and len(role) <= 64,
            "Invalid word timing",
        )
        out.append(dict(start=start, end=end, role=role, word=word))
        need(len(out) <= 10000, "Too many cues")
    need(out, "Empty timing file")
    return sorted(out, key=lambda x: x["start"])


def register(db, s, name, kind, raw):
    space(db, s)
    need(0 < len(raw) <= 96 * 1024**2, "File is empty or too large")
    h = hashlib.sha256(raw).hexdigest()
    dest = path({"space": s, "hash": h})
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        tmp = dest.with_name(uid())
        tmp.write_bytes(raw)
        os.replace(tmp, dest)
    db.execute(
        "INSERT OR IGNORE INTO assets(id,space,name,hash,kind,bytes,created) VALUES(?,?,?,?,?,?,?)",
        (uid(), s, Path(name).name[:140], h, kind, len(raw), now()),
    )
    return row(
        db, "SELECT * FROM assets WHERE space=? AND hash=? AND kind=?", s, h, kind
    )


def upload(db, s, name, kind, raw):
    w = space(db, s)
    if kind == "timing" and w["studio"] == "cinematic":
        timing(raw)
    elif kind in TYPES and w["studio"] == "influencer":
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as im:
            need(
                im.width * im.height <= 24_000_000
                and not getattr(im, "is_animated", False),
                "Use a still image under 24 MP",
            )
            im.load()
    else:
        raise ValueError("Invalid asset type for workspace")
    return register(db, s, name, kind, raw)


def normalized(a):
    raw = path(a).read_bytes()
    need(hashlib.sha256(raw).hexdigest() == a["hash"], "Input checksum mismatch")
    with Image.open(io.BytesIO(raw)) as im:
        out = ImageOps.exif_transpose(im).convert("RGB")
        out.info.clear()
        return out


def describe(im):
    thumb = im.resize((9, 8)).convert("L")
    dh = sum(
        1 << (y * 8 + x)
        for y in range(8)
        for x in range(8)
        if thumb.getpixel((x, y)) > thumb.getpixel((x + 1, y))
    )
    thumb = im.copy()
    thumb.thumbnail((512, 512))
    gray = thumb.convert("L")
    stat = ImageStat.Stat(gray)
    edges = ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).stddev[0]
    shape = (
        "portrait"
        if im.height > im.width
        else "landscape"
        if im.width > im.height
        else "square"
    )
    tone = (
        "low key"
        if stat.mean[0] < 80
        else "high key"
        if stat.mean[0] > 175
        else "mid tone"
    )
    flags = []
    if min(im.size) < 512:
        flags.append("low resolution")
    if edges < 12:
        flags.append("low edge contrast")
    if stat.stddev[0] < 18:
        flags.append("narrow tonal range")
    return dh, dict(
        width=im.width,
        height=im.height,
        exposure=round(stat.mean[0], 2),
        edge_contrast=round(edges, 2),
        flags=flags,
        caption=f"{shape}, {tone}",
    )


def prepare(job, assets, folder):
    payload = json.loads(job["payload"])
    color = {"studio": "#fafafa", "natural": "#e6dece", "editorial": "#1f1f20"}[
        payload["look"]
    ]
    n = len(assets)
    sheet = Image.new("RGB", (900, math.ceil(n / 3) * 396), color)
    draw = ImageDraw.Draw(sheet)
    manifest, seen, exact = [], [], set()
    for i, a in enumerate(assets):
        im = normalized(a)
        px = hashlib.sha256(str(im.size).encode() + im.tobytes()).hexdigest()
        if px in exact:
            continue
        exact.add(px)
        dh, desc = describe(im)
        name = f"{len(manifest) + 1:03}"
        near = [key for key, d in seen if (d ^ dh).bit_count() <= 4]
        seen.append((name, dh))
        manifest.append(
            dict(
                index=name,
                source_sha256=a["hash"],
                kind=a["kind"],
                similar_review=near,
                **desc,
            )
        )
        im.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
        im.save(folder / (name + ".jpg"), quality=95, subsampling=0)
        (folder / (name + ".txt")).write_text(desc["caption"])
        im.thumbnail((280, 342))
        x, y = (len(manifest) - 1) % 3 * 300, (len(manifest) - 1) // 3 * 396
        sheet.paste(im, (x + (300 - im.width) // 2, y + (352 - im.height) // 2))
        draw.text(
            (x + 14, y + 360),
            name + "  " + a["kind"],
            fill="white" if color == "#1f1f20" else "#111111",
            font_size=16,
        )
        (folder / "checkpoint").write_text(str(i + 1))
    sheet = sheet.crop((0, 0, 900, math.ceil(len(manifest) / 3) * 396))
    sheet.save(folder / "contact.jpg", quality=94)
    if job["workflow"] == "contact":
        return "contact.jpg"
    data = dict(
        workspace=job["space"],
        version=job["id"],
        revision=job["revision"],
        training_authorized=False,
        removed_pixel_duplicates=n - len(manifest),
        images=manifest,
    )
    (folder / "manifest.json").write_text(json.dumps(data, indent=2))
    with zipfile.ZipFile(folder / "dataset.zip", "w") as z:
        for p in sorted(folder.iterdir()):
            if p.suffix in (".jpg", ".txt", ".json"):
                z.write(p, p.name)
    return "dataset.zip"
