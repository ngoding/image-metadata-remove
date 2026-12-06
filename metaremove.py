#!/usr/bin/env python3
"""
metaremove - Hapus metadata (EXIF, GPS, XMP, IPTC, komentar, dll.) dari foto.

Cara kerja: hanya data piksel yang disalin ke gambar baru, sehingga semua
metadata tertinggal. Orientasi EXIF diterapkan dulu ke piksel agar foto
tidak terbalik/miring setelah tag orientasinya dihapus.

Contoh:
    python metaremove.py foto.jpg                  # -> foto_clean.jpg
    python metaremove.py foto.jpg -o bersih.jpg
    python metaremove.py folder/ -r                # semua foto di folder (rekursif)
    python metaremove.py folder/ -d hasil/         # simpan ke folder lain
    python metaremove.py foto.jpg --inplace        # timpa file asli
    python metaremove.py foto.jpg --show           # lihat metadata saja
"""

import argparse
import sys
from pathlib import Path

try:
    from PIL import Image, ImageOps, ExifTags
except ImportError:
    sys.exit("Pillow belum terinstall. Jalankan: pip install Pillow")

SUPPORTED = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".gif"}


def show_metadata(path: Path) -> None:
    with Image.open(path) as img:
        print(f"== {path} ({img.format}, {img.size[0]}x{img.size[1]}, {img.mode})")
        exif = img.getexif()
        if exif:
            for tag_id, value in exif.items():
                print(f"  {ExifTags.TAGS.get(tag_id, tag_id)}: {_short(value)}")
            gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
            for tag_id, value in gps.items():
                print(f"  GPS {ExifTags.GPSTAGS.get(tag_id, tag_id)}: {_short(value)}")
        extra = {k: v for k, v in img.info.items() if k != "exif"}
        for key, value in extra.items():
            print(f"  [info] {key}: {_short(value)}")
        if not exif and not extra:
            print("  (tidak ada metadata)")


def _short(value, limit=80) -> str:
    text = repr(value) if isinstance(value, bytes) else str(value)
    return text if len(text) <= limit else text[:limit] + "..."


def strip_metadata(src: Path, dst: Path) -> None:
    with Image.open(src) as img:
        fmt = img.format
        if fmt == "MPO":
            # JPEG multi-gambar (depth map/gain map HDR dari HP): ambil gambar
            # utama saja, gambar tambahan ikut dibuang beserta metadatanya.
            fmt = "JPEG"
            img.seek(0)
        elif getattr(img, "n_frames", 1) > 1:
            raise ValueError("gambar animasi/multi-frame belum didukung")

        img = ImageOps.exif_transpose(img)  # terapkan orientasi sebelum dibuang

        clean = Image.frombytes(img.mode, img.size, img.tobytes())
        if img.mode == "P" and img.getpalette():
            clean.putpalette(img.getpalette())
            if "transparency" in img.info:
                clean.info["transparency"] = img.info["transparency"]

    save_kwargs = {}
    if fmt == "JPEG":
        save_kwargs = {"quality": 95, "subsampling": 0,"optimize": True}
    elif fmt == "WEBP":
        save_kwargs = {"quality": 95}
    if "transparency" in clean.info:
        save_kwargs["transparency"] = clean.info["transparency"]

    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    clean.save(tmp, format=fmt, **save_kwargs)
    tmp.replace(dst)


def collect(paths, recursive: bool):
    for p in paths:
        p = Path(p)
        if p.is_dir():
            pattern = "**/*" if recursive else "*"
            for f in sorted(p.glob(pattern)):
                if f.is_file() and f.suffix.lower() in SUPPORTED:
                    yield f, p
        elif p.is_file():
            yield p, None
        else:
            print(f"[lewati] tidak ditemukan: {p}", file=sys.stderr)


def output_path(src: Path, base: Path | None, args) -> Path:
    if args.inplace:
        return src
    if args.output:
        return Path(args.output)
    if args.outdir:
        rel = src.relative_to(base) if base else Path(src.name)
        return Path(args.outdir) / rel
    return src.with_name(f"{src.stem}{args.suffix}{src.suffix}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Hapus metadata/EXIF dari foto.")
    ap.add_argument("paths", nargs="+", help="file foto atau folder")
    ap.add_argument("-o", "--output", help="file output (hanya untuk 1 file input)")
    ap.add_argument("-d", "--outdir", help="folder output")
    ap.add_argument("-r", "--recursive", action="store_true", help="proses subfolder")
    ap.add_argument("--inplace", action="store_true", help="timpa file asli")
    ap.add_argument("--suffix", default="_clean", help="akhiran nama file (default: _clean)")
    ap.add_argument("--show", action="store_true", help="tampilkan metadata saja, tanpa menghapus")
    args = ap.parse_args()

    files = list(collect(args.paths, args.recursive))
    if not files:
        print("Tidak ada foto yang ditemukan.", file=sys.stderr)
        return 1
    if args.output and len(files) > 1:
        ap.error("--output hanya bisa dipakai untuk satu file; gunakan --outdir")

    if args.show:
        for src, _ in files:
            show_metadata(src)
        return 0

    ok = fail = 0
    for src, base in files:
        dst = output_path(src, base, args)
        try:
            strip_metadata(src, dst)
            print(f"[ok]    {src} -> {dst}")
            ok += 1
        except Exception as e:
            print(f"[gagal] {src}: {e}", file=sys.stderr)
            fail += 1

    print(f"\nSelesai: {ok} berhasil, {fail} gagal.")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
