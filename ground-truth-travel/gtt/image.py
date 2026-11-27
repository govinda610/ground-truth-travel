"""Evidence about an image: camera metadata (EXIF), AI/provenance labels (IPTC, C2PA), and what that does and doesn't prove.

A camera date + GPS on the right spot is strong evidence of a real visitor photo. An AI label is strong evidence of
AI. Missing metadata proves nothing (most sites strip it). This never replaces looking at the image yourself and a
reverse-image search (Google Lens / TinEye).
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from .util import CACHE_DIR, GttError, http, run

AI_MARKERS = {b"trainedAlgorithmicMedia": "IPTC DigitalSourceType says AI-generated",
              b"compositeWithTrainedAlgorithmicMedia": "IPTC DigitalSourceType says composite with AI",
              b"algorithmicMedia": "IPTC DigitalSourceType says algorithmic media",
              b"Midjourney": "Midjourney string in metadata", b"DALL-E": "DALL-E string in metadata",
              b"DALL\xc2\xb7E": "DALL-E string in metadata", b"Adobe Firefly": "Adobe Firefly string in metadata",
              b"Stable Diffusion": "Stable Diffusion string in metadata", b"Imagen": "Imagen string in metadata",
              b"SynthID": "SynthID mention in metadata"}
EDIT_MARKERS = {b"Photoshop": "edited in Photoshop", b"Lightroom": "processed in Lightroom", b"Snapseed": "edited in Snapseed",
                b"Canva": "made or edited in Canva", b"PicsArt": "edited in PicsArt"}


def _load(src: str) -> Path:
    if src.startswith(("http://", "https://")):
        status, raw, _ = http(src, headers={"User-Agent": "Mozilla/5.0"}, max_bytes=25_000_000)
        if status >= 400:
            raise GttError(f"HTTP {status} downloading image", code=f"http_{status}")
        d = CACHE_DIR / "images" / hashlib.sha256(src.encode()).hexdigest()[:16]
        d.mkdir(parents=True, exist_ok=True)
        p = d / "image.bin"
        p.write_bytes(raw)
        return p
    p = Path(src).expanduser()
    if not p.exists():
        raise GttError(f"no such file {src}", code="bad_input")
    return p


def _exif_pillow(p: Path) -> dict | None:
    try:
        from PIL import ExifTags, Image
    except ImportError:
        return None
    with Image.open(p) as im:
        info = {"format": im.format, "width": im.width, "height": im.height}
        exif = im.getexif()
        tags = {ExifTags.TAGS.get(k, str(k)): v for k, v in exif.items()}
        sub = exif.get_ifd(0x8769) if exif else {}
        tags.update({ExifTags.TAGS.get(k, str(k)): v for k, v in sub.items()})
        gps = exif.get_ifd(0x8825) if exif else {}
    for k in ("Make", "Model", "Software", "DateTimeOriginal", "DateTime", "LensModel"):
        if tags.get(k):
            info[k] = str(tags[k]).strip("\x00 ")
    if gps:
        info["gps"] = _gps(gps)
    return info


def _gps(g: dict):
    try:
        def deg(v, ref):
            d = float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
            return round(-d if ref in ("S", "W") else d, 5)
        return {"lat": deg(g[2], g[1]), "lon": deg(g[4], g[3])}
    except (KeyError, IndexError, TypeError, ZeroDivisionError):
        return "present (unparsed)"


def check(src: str) -> dict:
    p = _load(src)
    raw = p.read_bytes()
    evidence, notes = [], []
    meta = None
    if shutil.which("exiftool"):
        r = run(["exiftool", "-j", "-n", "-Make", "-Model", "-Software", "-DateTimeOriginal", "-GPSLatitude", "-GPSLongitude",
                 "-ImageWidth", "-ImageHeight", "-DigitalSourceType", "-Credit", str(p)], timeout=30)
        try:
            meta = json.loads(r.stdout)[0]
            meta.pop("SourceFile", None)
        except (ValueError, IndexError):
            meta = None
    if meta is None:
        meta = _exif_pillow(p)
        if meta is None:
            notes.append("no EXIF reader (install exiftool, or run through bin/gtt which adds Pillow)")
    ai = sorted({v for k, v in AI_MARKERS.items() if k in raw})
    edits = sorted({v for k, v in EDIT_MARKERS.items() if k in raw})
    has_c2pa = b"c2pa" in raw or b"jumb" in raw
    c2pa = None
    if has_c2pa and shutil.which("c2patool"):
        r = run(["c2patool", str(p)], timeout=60)
        c2pa = r.stdout[:1500] if r.returncode == 0 else f"c2patool: {r.stderr[-200:]}"
    taken = meta and (meta.get("DateTimeOriginal") or meta.get("DateTime"))
    camera = bool(meta and (meta.get("Make") or meta.get("Model")) and taken)
    gps = bool(meta and (meta.get("gps") or meta.get("GPSLatitude")))
    if ai:
        evidence.append("AI label present: treat as AI-generated or AI-composited")
    if camera:
        evidence.append(f"camera original metadata: {meta.get('Make', '')} {meta.get('Model', '')} at {taken}"
                        + (" with GPS (check it matches the place)" if gps else ""))
    if edits:
        evidence.append("editing software recorded: " + ", ".join(edits) + " (colours/sky may differ from what eyes see)")
    if has_c2pa:
        evidence.append("Content Credentials (C2PA) present" + ("" if c2pa else "; install c2patool to read them"))
    if not (ai or camera or edits or has_c2pa):
        evidence.append("no metadata: normal for web/social images; proves nothing either way")
    return {"ok": True, "file": str(p), "bytes": len(raw), "metadata": meta, "ai_labels": ai, "c2pa": c2pa,
            "evidence": evidence, "notes": notes,
            "still_required": ["look at the image yourself: moon+stars together, moon in the wrong place for the date "
                               "(gtt sky), repeated objects, wrong terrain, impossible light",
                               "reverse-image search (Google Lens / TinEye) to find the original and its date"]}


def register(sub) -> None:
    p = sub.add_parser("image", help="EXIF/AI-label/C2PA evidence for an image file or URL")
    p.add_argument("src")
    p.set_defaults(fn=lambda a: check(a.src))
