"""Resolve CJK label fonts and the ASCII coordinate rulers."""

import os
import sys
from pathlib import Path

from PIL import ImageFont
from gel_io import input_file, sha256


def find_label_font(role):
    """Locate known CJK system fonts without selecting an unrelated fallback."""
    home = Path.home()
    weight = "Regular" if role == "regular" else "Bold"
    if sys.platform == "win32":
        fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        candidates = [fonts / ("msyh.ttc" if role == "regular" else "msyhbd.ttc")]
        installed = os.environ.get("LOCALAPPDATA")
        if installed:
            candidates.append(Path(installed) / "Microsoft/Windows/Fonts" / f"NotoSansCJKsc-{weight}.otf")
    else:
        if sys.platform == "darwin":
            roots = [home / "Library/Fonts", Path("/Library/Fonts"), Path("/System/Library/Fonts"),
                     Path("/System/Library/Fonts/Supplemental")]
        else:
            roots = [Path("/usr/share/fonts/opentype/noto"), Path("/usr/share/fonts/noto-cjk"),
                     Path("/usr/share/fonts/noto"), Path("/usr/share/fonts/google-noto-cjk"),
                     home / ".local/share/fonts", Path("/usr/local/share/fonts")]
        candidates = [folder / name for folder in roots
                      for name in (f"NotoSansCJK-{weight}.ttc", f"NotoSansCJKsc-{weight}.otf")]
        if sys.platform == "darwin":
            candidates += [folder / "Hiragino Sans GB.ttc" for folder in roots]
    return next((path.resolve() for path in candidates if path.is_file()), None)


def default_label_font(role):
    variable = f"GEL_ANNOTATION_FONT_{role.upper()}"
    supplied = os.environ.get(variable)
    if supplied:
        return Path(supplied).expanduser().absolute(), variable
    path = find_label_font(role)
    if path is None:
        raise SystemExit(f"Missing {role} CJK font. Install Noto Sans CJK or set {variable}.")
    return path, "system font"


def resolve_fonts():
    """Check the same fonts for doctor and rendering, recording actual files."""
    fonts = {}
    for role in ("regular", "bold"):
        path, resolution = default_label_font(role)
        path = input_file(path)
        loaded = ImageFont.truetype(str(path), 12)
        fonts[role] = dict(path=path, sha256=sha256(path), name=list(loaded.getname()),
                           layout_engine=loaded.layout_engine.name, face_index=0,
                           resolution=resolution)
    return fonts


def font(size, fonts):
    return ImageFont.truetype(str(fonts["regular"]["path"]), size)


def ruler_font(size):
    dejavu = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if dejavu.is_file():
        return ImageFont.truetype(str(dejavu), size)
    return ImageFont.load_default(size=size)
