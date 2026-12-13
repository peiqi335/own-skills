#!/usr/bin/env python3
"""Inspect one figure file or a documented four-format delivery."""
import argparse
import ast
from dataclasses import dataclass
from datetime import date
from io import BytesIO
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tokenize
from urllib.parse import unquote
from uuid import uuid4
import xml.etree.ElementTree as ET

from PIL import Image, ImageChops, ImageCms, ImageColor, ImageDraw

HEADINGS = ("Figure structure and purpose", "Local data and artwork",
            "Tools and roles", "Rebuild", "Verification")
SUFFIXES = {".svg", ".png", ".pdf", ".tiff"}
LINK = re.compile(r"\[[^\]\n]+\]\((?:<([^>]+)>|([^()\s]+))\)")
NUMBER = r"(\d+(?:\.\d+)?)"
TRIAL = "/tmp/figure-results"


class IsolationUnavailable(RuntimeError):
    pass


def need(ok, message):
    if not ok:
        raise ValueError(message)


def links(text):
    return [unquote(a or b) for a, b in LINK.findall(text)]


def table(section, expected):
    header = "|".join(expected)
    active = False
    found = []
    for line in section.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            active = False
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if "|".join(cells) == header:
            active = True
        elif active and not all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            need(len(cells) == len(expected) and all(cells), f"Incomplete row: {line}")
            found.append(cells)
    need(found, f"Missing populated table: {header}")
    return found


def field(section, name):
    match = re.search(rf"(?m)^(?:- )?{name}:[ \t]*([^\n]*)$", section)
    need(match and match[1].strip().strip("`").strip(), f"Missing {name} record")
    return match[1].strip().strip("`")


@dataclass
class Contract:
    root: Path
    results: Path
    stem: str
    mm: tuple
    pixels: tuple
    dpi: float
    files: set
    cwd: Path
    argv: list
    comparison: str = "visual"
    background: str = "#FFFFFF"
    raster_sources: tuple = ()


def check_local_imports(code, files, root):
    """Find undeclared local Python modules without importing project code."""
    bases = {root, *(path.parent for path in files if path.suffix == ".py")}
    for script in code:
        if script.suffix != ".py":
            continue
        with tokenize.open(script) as stream:
            tree = ast.parse(stream.read(), filename=str(script))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [item.name for item in node.names]
            elif isinstance(node, ast.ImportFrom):
                prefix = node.module or ""
                modules = [prefix, *[f"{prefix}.{i.name}".lstrip(".") for i in node.names]]
            else:
                continue
            for module in modules:
                if not module or "*" in module:
                    continue
                for base in bases:
                    source = base.joinpath(*module.split("."))
                    for candidate in (source.with_suffix(".py"), source / "__init__.py"):
                        if candidate.is_file() and candidate.resolve().is_relative_to(root):
                            need(candidate.resolve() in files,
                                 f"{script.name}:{node.lineno}: undeclared local module {candidate}")


def parse(readme, root, allowed):
    readme = readme.resolve(strict=True)
    root = root.resolve(strict=True)
    need(readme.name == "README.md" and readme.is_relative_to(root),
         "Use the delivery unit's in-project README.md")
    text = readme.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^## ([^\n]+)\s*$", text)
    titles = tuple(sections[1::2])
    need(titles[:5] == HEADINGS and not set(titles[5:]).intersection(HEADINGS),
         "Expected the five standard sections in order, before any appendices")
    top, purpose, sources, tools, rebuild, check = sections[:11:2]
    need(top.startswith("# ") and purpose.strip(), "Missing figure title or purpose")
    result_links = [p for p in links(top) if Path(p).suffix.lower() in SUFFIXES]
    need(len(result_links) == 4, "Expected exactly four artwork links above the first section")
    paths = [Path(p) for p in result_links]
    need({p.suffix for p in paths} == SUFFIXES and len({p.stem for p in paths}) == 1,
         "Deliverable links must share a stem and use .svg, .png, .pdf and .tiff")
    need(len({p.parent for p in paths}) == 1 and paths[0].parent in
         (Path("results"), Path("combined/results")), "Expected results/ or combined/results/")
    results = readme.parent / paths[0].parent
    need(results.resolve().is_relative_to(readme.parent), "Output links leave this delivery unit")
    canvas = re.search(r"Canvas:\s*" + NUMBER + r"\s*[×x]\s*" + NUMBER + r"\s*mm", top)
    raster = re.search(r"Raster:\s*(\d+)\s*[×x]\s*(\d+)\s*px\s+at\s+" + NUMBER + r"\s*dpi", top)
    need(canvas and raster, "Missing Canvas or Raster specification")
    mm = tuple(map(float, canvas.groups()))
    pixels = tuple(map(int, raster.groups()[:2]))
    dpi = float(raster[3])
    need(dpi > 0 and all(x > 0 for x in mm + pixels), "Dimensions must be positive")
    need(all(abs(p - d * dpi / 25.4) <= 1 for p, d in zip(pixels, mm)),
         "Declared pixels, dpi and canvas dimensions disagree")

    files = set()

    def declare(target):
        local = Path(target)
        need(local.is_absolute() or not re.match(r"[a-zA-Z][\w+.-]*:", target),
             f"Nonlocal build input: {target}")
        path = (readme.parent / local).resolve(strict=True)
        need(path.is_file(), f"Expected a file: {path}")
        need(path.is_relative_to(root) or path in allowed, f"Undeclared external location: {path}")
        if not path.is_relative_to(root):
            need(local.is_absolute() and local == path,
                 f"Use the authorized absolute, resolved path for the external input: {path}")
        files.add(path)
        return path

    for _, cell, _ in table(sources, ("Use in figure", "Local file", "Values or processing")):
        targets = links(cell)
        need(len(targets) == 1, f"Expected one local input in {cell}")
        declare(targets[0])
    table(tools, ("Tool", "Version", "Role in this figure"))
    code = set()
    for line in re.findall(r"(?m)^(?:- )?Code:\s*(.+)$", rebuild):
        code.update(declare(p) for p in links(line))
    need(code, "Rebuild must link all project code on Code: lines")
    working = Path(field(rebuild, "Working directory"))
    need(not working.is_absolute(), "Working directory must be project-relative")
    cwd = (root / working).resolve(strict=True)
    need(cwd.is_relative_to(root) and cwd.is_dir(), f"Invalid working directory: {cwd}")
    check_local_imports(code, files, root)
    field(rebuild, "Environment")
    field(rebuild, "Outputs")
    blocks = re.findall(r"(?ms)^```(?:bash|sh)\s*\n(.*?)^```\s*$", rebuild)
    need(len(blocks) == 1, "Supply one copyable build command in a bash block")
    command = blocks[0].strip().replace("\\\n", " ")
    need("\n" not in command, "Use one command, with optional backslash continuation")
    argv = shlex.split(command)
    need(TRIAL in argv and any((cwd / arg).resolve() in code for arg in argv),
         f"Command must invoke linked code and use {TRIAL} as the trial output")
    for label in ("Inputs", "Content", "Exports", "Visual"):
        field(check, label)
    stamp = re.search(r"\b\d{4}-\d{2}-\d{2}\b", check)
    need(stamp, "Verification requires a dated review")
    date.fromisoformat(stamp[0])
    def optional(label, default):
        if re.search(rf"(?m)^(?:- )?{label}:", check):
            return field(check, label)
        return default

    comparison = optional("Raster comparison", "visual")
    need(comparison in ("identical", "visual"), "Raster comparison must be identical or visual")
    background = optional("Display background", "#FFFFFF")
    need(re.fullmatch(r"#[0-9a-fA-F]{6}", background), "Use an opaque hex display background")
    rasters = []
    for record in re.findall(r"(?m)^(?:- )?Source raster:[ \t]*(.*)$", check):
        parts = [part.strip() for part in record.split("|")]
        need(len(parts) == 4 and parts[0], "Source raster: label | W x H px | W x H mm | target ppi")
        crop = re.fullmatch(r"(\d+)\s*[x×]\s*(\d+) px", parts[1])
        placed = re.fullmatch(NUMBER + r"\s*[x×]\s*" + NUMBER + " mm", parts[2])
        target = re.fullmatch(NUMBER + " ppi", parts[3])
        need(crop and placed and target, f"Invalid Source raster record: {record}")
        w, h = map(int, crop.groups())
        mm_w, mm_h = map(float, placed.groups())
        threshold = float(target[1])
        need(min(w, h, mm_w, mm_h, threshold) > 0, f"Invalid Source raster dimensions: {record}")
        rasters.append((parts[0], w * 25.4 / mm_w, h * 25.4 / mm_h, threshold))
    return Contract(root, results, paths[0].stem, mm, pixels, dpi, files, cwd, argv,
                    comparison, background, tuple(rasters))


def length_mm(value):
    match = re.fullmatch(r"([\d.eE+-]+)(mm|cm|in|pt|px)?", value)
    need(match, f"Unsupported SVG page length: {value}")
    factor = {"mm": 1, "cm": 10, "in": 25.4, "pt": 25.4 / 72, "px": 25.4 / 96}
    return float(match[1]) * factor[match[2] or "px"]


def svg_dimensions(path, *, optional=False):
    svg = ET.parse(path).getroot()
    need(svg.tag == "{http://www.w3.org/2000/svg}svg", "Invalid SVG root")
    lengths = tuple(svg.get(attr, "").strip() for attr in ("width", "height"))
    if optional and any(not length or length.endswith("%") for length in lengths):
        return None
    dimensions = tuple(length_mm(length) for length in lengths)
    need(all(math.isfinite(value) and value > 0 for value in dimensions),
         "SVG dimensions must be finite and positive")
    return dimensions


def pdf_dimensions(path):
    try:
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError
    except ImportError as error:
        raise ValueError("PDF inspection needs pypdf from requirements.txt") from error

    def box_dimensions(media, box, unit, rotation):
        width = float(min(media.right, box.right) - max(media.left, box.left))
        height = float(min(media.top, box.top) - max(media.bottom, box.bottom))
        dimensions = width * unit * 25.4 / 72, height * unit * 25.4 / 72
        need(all(math.isfinite(value) and value > 0 for value in dimensions),
             "PDF page box dimensions must be finite and positive")
        return dimensions[::-1] if rotation in (90, 270) else dimensions

    with path.open("rb") as stream:
        try:
            pdf = PdfReader(stream)
            need(not pdf.is_encrypted, "Open a decrypted copy to inspect an encrypted PDF")
            pages = []
            for page in pdf.pages:
                media, crop = page.mediabox, page.cropbox
                unit, rotation = float(page.user_unit), page.rotation % 360
                need(math.isfinite(unit) and unit > 0, "Invalid PDF UserUnit")
                need(rotation in (0, 90, 180, 270), "Invalid PDF page rotation")
                pages.append((box_dimensions(media, media, unit, rotation),
                              box_dimensions(media, crop, unit, rotation)))
            need(pages, "PDF has no pages")
            return pages
        except (PyPdfError, TypeError, KeyError) as error:
            raise ValueError(f"Cannot inspect PDF: {error}") from error


def check_fonts(path, requested):
    """Compare expected fonts with PDF resources or local SVG font selection."""
    if not requested:
        return
    def normalized(name):
        name = re.sub(r"^[A-Z]{6}\+", "", name)
        return re.sub(r"[\s,_-]", "", name).lower()
    if path.suffix.lower() == ".pdf":
        need(shutil.which("pdffonts"), "检查 PDF 字体需要 Poppler 的 pdffonts")
        text = subprocess.check_output(["pdffonts", path], text=True, encoding="utf-8")
        fonts = [row.split()[0] for row in text.splitlines()[2:] if row.strip()]
        print("PDF 字体资源", fonts)
        for family in requested:
            names = {normalized(family) + suffix for suffix in
                     ("", "mt", "regular", "bold", "italic", "bolditalic", "boldmt",
                      "italicmt", "bolditalicmt", "psmt", "psboldmt", "psitalicmt", "psbolditalicmt")}
            need(any(normalized(font) in names for font in fonts),
                 f"PDF 未确认字体 {family}，请检查替换、转曲或字体别名。")
    elif path.suffix.lower() == ".svg":
        need(shutil.which("fc-match"), "检查本机字体映射需要 Fontconfig 的 fc-match")
        for family in requested:
            need(family.strip() and not family.startswith("-"), "无效字体名")
            result = subprocess.check_output(["fc-match", "-f", "%{family}", family],
                                             encoding="utf-8")
            print(f"SVG 本机字体映射 {family} → {result}，仍需核实实际文字对象。")
            need(normalized(family) in {normalized(s) for s in result.split(",")},
                 f"Font substitution: {family} → {result}")
    else:
        raise ValueError("--font-family requires a PDF or SVG file")


def recorded_ppi(image):
    """Return both physical densities or None if the file does not declare them."""
    try:
        if image.format == "TIFF":
            # Pillow may supply 1 for missing axes. Require both resolution
            # tags and an explicit unit (inches or centimetres).
            tags = image.tag_v2
            factor = {2: 1.0, 3: 2.54}.get(tags.get(296))
            if factor is None or 282 not in tags or 283 not in tags:
                return None
            ppi = tuple(float(tags[key]) * factor for key in (282, 283))
        else:
            ppi = tuple(float(value) for value in image.info.get("dpi", ()))
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None
    return ppi if len(ppi) == 2 and all(math.isfinite(v) and v > 0 for v in ppi) else None


def inspect_file(path, args):
    path = path.resolve(strict=True)
    need(path.is_file(), f"Expected a figure file: {path}")
    suffix = path.suffix.lower()
    raster_format = {".png": "PNG", ".tif": "TIFF", ".tiff": "TIFF", ".jpg": "JPEG", ".jpeg": "JPEG"}
    need(suffix in raster_format or suffix in (".svg", ".pdf"), f"Unsupported figure type: {suffix}")
    need(suffix in raster_format or not (args.pixels or args.min_ppi or args.mode),
         "--pixels, --min-ppi and --mode apply to raster image files")
    print(f"{path} ({path.stat().st_size} bytes)")
    if args.max_bytes is not None:
        need(path.stat().st_size <= args.max_bytes, f"File exceeds {args.max_bytes} bytes")
    if suffix == ".svg":
        dimensions = svg_dimensions(path, optional=True)
        if dimensions is None:
            print("SVG has no absolute width and height. Check its intended placement size.")
        else:
            print(f"SVG canvas: {dimensions[0]:g} × {dimensions[1]:g} mm")
        sizes = [("SVG", dimensions)]
    elif suffix == ".pdf":
        pages = pdf_dimensions(path)
        print(f"PDF pages: {len(pages)}")
        sizes = []
        for i, (media, displayed_size) in enumerate(pages, 1):
            print(f"Page {i}: {displayed_size[0]:g} × {displayed_size[1]:g} mm (visible box)")
            if media != displayed_size:
                print(f"  MediaBox: {media[0]:g} × {media[1]:g} mm")
            sizes.append((f"PDF page {i}", displayed_size))
    else:
        with Image.open(path) as image:
            need(image.format == raster_format[suffix], f"Suffix and raster format disagree: {image.format}")
            frames = getattr(image, "n_frames", 1)
            need(frames == 1, f"Expected a single raster frame, found {frames}")
            image.load()
            expected_compression = {"PNG": "DEFLATE", "JPEG": "JPEG", "TIFF": "unknown"}[image.format]
            print(f"{image.format}: {image.width} × {image.height} px, {image.mode}, "
                  f"compression={image.info.get('compression', expected_compression)}, "
                  f"ICC={bool(image.info.get('icc_profile'))}")
            if args.pixels:
                need(image.size == tuple(args.pixels), f"Raster pixel dimensions differ from {args.pixels}")
            if args.mode:
                need(image.mode == args.mode, f"Raster colour mode differs from {args.mode}")
            ppi = recorded_ppi(image)
            if ppi:
                print(f"Recorded resolution: {ppi[0]:g} × {ppi[1]:g} ppi")
                dimensions = tuple(n * 25.4 / v for n, v in zip(image.size, ppi))
                print(f"Size at recorded resolution: {dimensions[0]:g} × {dimensions[1]:g} mm")
            else:
                dimensions = None
                print("Raster resolution metadata is unavailable.")
            if args.min_ppi:
                # PNG stores integer pixels per metre, so allow the corresponding rounding error.
                need(ppi and min(ppi) + .013 >= args.min_ppi,
                     f"Recorded resolution is missing or below {args.min_ppi:g} ppi")
            sizes = [(image.format, dimensions)]
    if args.size_mm:
        for name, dimensions in sizes:
            need(dimensions and all(math.isclose(v, w, rel_tol=0, abs_tol=.04)
                                    for v, w in zip(dimensions, args.size_mm)),
                 f"{name} has size {dimensions} mm instead of {args.size_mm} mm")
    check_fonts(path, args.font_family)
    print("Technical file checks passed. Inspect the deliverable visually at the intended size.")


def artwork(spec, location):
    expected = {spec.stem + ext for ext in SUFFIXES}
    actual = {p.name for p in location.iterdir()}
    need(actual == expected, f"Output mismatch in {location}: missing {expected-actual}, extra {actual-expected}")
    for name in expected:
        file = location / name
        need(file.is_file() and not file.is_symlink(), f"Invalid output: {file}")
    svg_mm = svg_dimensions(location / (spec.stem + ".svg"))
    pages = pdf_dimensions(location / (spec.stem + ".pdf"))
    need(len(pages) == 1, "Expected a one-page PDF")
    _, visible_mm = pages[0]
    for name, dims in (("SVG", svg_mm), ("PDF", visible_mm)):
        need(all(math.isclose(v, w, rel_tol=0, abs_tol=.04) for v,w in zip(dims, spec.mm)),
             f"{name} page size {dims} differs from declared {spec.mm} mm")
    for ext, fmt in ((".png", "PNG"), (".tiff", "TIFF")):
        with Image.open(location / (spec.stem + ext)) as image:
            frames = getattr(image, "n_frames", 1)
            need(image.format == fmt and frames == 1 and image.size == spec.pixels,
                 f"{fmt} format, frames or pixel size differs: {image.format}, {frames}, {image.size}")
            dpi = recorded_ppi(image)
            need(dpi and all(abs(v-spec.dpi) < .1 for v in dpi), f"{fmt} dpi: {dpi}")
            image.load()


def run_checked(args, **kwargs):
    subprocess.run([str(a) for a in args], check=True, **kwargs)


def restricted_build(spec, work, runtime):
    if not sys.platform.startswith("linux"):
        raise IsolationUnavailable("Bubblewrap rebuild requires Linux")
    binary = shutil.which("bwrap")
    if not binary:
        raise IsolationUnavailable("Bubblewrap unavailable")
    stage = work / "project"
    stage.mkdir()
    result = work / "results"
    result.mkdir()
    opts = [binary, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    for path in ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc/fonts",
                 "/etc/alternatives", "/etc/ld.so.cache", "/etc/localtime", "/var/cache/fontconfig"):
        p = Path(path)
        if p.is_symlink():
            opts.extend(["--symlink", os.readlink(p), path])
        elif p.exists():
            opts.extend(["--ro-bind", path, path])
    if Path("/usr/local").exists():
        opts.extend(["--tmpfs", "/usr/local"])
    path_env = "/usr/bin:/bin"
    for path in runtime:
        path = path.resolve(strict=True)
        need((path/"conda-meta").is_dir() or (path/"pyvenv.cfg").is_file(),
             f"Runtime must be an installed conda environment or venv: {path}")
        need(not spec.root.is_relative_to(path), "Runtime would expose the project")
        opts.extend(["--ro-bind", path, path])
        path_env = str(path / "bin") + ":" + path_env
    for path in spec.files:
        if path.is_relative_to(spec.root):
            target = stage / path.relative_to(spec.root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            shutil.copymode(path, target)
        else:
            opts.extend(["--ro-bind", path, path])
    cwd = spec.cwd.relative_to(spec.root)
    (stage / cwd).mkdir(exist_ok=True, parents=True)
    opts.extend(["--ro-bind", stage, "/project", "--bind", result, TRIAL,
                 "--chdir", Path("/project") / cwd, "--setenv", "PATH", path_env,
                 "--setenv", "HOME", "/tmp", "--setenv", "LC_ALL", "C.UTF-8",
                 "--setenv", "MPLCONFIGDIR", "/tmp/mpl", "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
                 "--setenv", "XDG_CACHE_HOME", "/tmp/cache", "--setenv", "GSETTINGS_BACKEND", "memory"])
    probe = subprocess.run([*opts, "/usr/bin/true"], text=True, capture_output=True)
    if probe.returncode:
        raise IsolationUnavailable(probe.stderr.strip() or "Bubblewrap namespace probe failed")
    run_checked([*opts, *spec.argv])
    return result


def displayed(image, background):
    """Render using an embedded ICC profile if present, then composite in display RGB."""
    alpha = image.convert("RGBA").getchannel("A")
    profile = image.info.get("icc_profile")
    if profile:
        source = image if image.mode in ("RGB", "CMYK", "L", "LAB") else image.convert("RGB")
        try:
            rgb = ImageCms.profileToProfile(source, BytesIO(profile),
                                            ImageCms.createProfile("sRGB"), outputMode="RGB")
        except ImageCms.PyCMSError as error:
            raise ValueError(f"Cannot render {image.filename} with its ICC profile: {error}") from error
    else:
        rgb = image.convert("RGB")
    base = Image.new("RGB", image.size, ImageColor.getrgb(background))
    base.paste(rgb, mask=alpha)
    return base


def pdf_stroke_widths(pdf, work):
    """Measure explicit strokes in Poppler's point-sized SVG, under uniform transforms."""
    with tempfile.TemporaryDirectory(dir=work) as scratch:
        svg = Path(scratch) / "page.svg"
        run_checked(["pdftocairo", "-svg", pdf, svg])
        root = ET.parse(svg).getroot()
    view = [float(n) for n in root.attrib["viewBox"].split()]
    scales = [length_mm(root.attrib[k]) * 72 / 25.4 / span
              for k, span in zip(("width", "height"), view[2:])]
    widths = set()
    if not math.isclose(*scales, rel_tol=1e-4):
        return widths

    def measure(element, scale):
        if element.tag.split("}")[-1] in {"defs", "symbol", "clipPath", "mask", "pattern"}:
            return
        transform = element.get("transform")
        if transform:
            matrix = re.fullmatch(r"matrix\(([^()]+)\)", transform)
            if not matrix:
                return
            a, b, c, d, _, _ = map(float, re.split(r"[,\s]+", matrix[1].strip()))
            sx, sy = math.hypot(a, b), math.hypot(c, d)
            if not math.isclose(sx, sy, rel_tol=1e-5) or abs(a*c + b*d) > 1e-5*sx*sy:
                return
            scale *= sx
        width = element.get("stroke-width")
        if width and element.get("stroke", "none") != "none" and re.fullmatch(NUMBER, width):
            widths.add(round(float(width) * scale, 2))
        for child in element:
            measure(child, scale)

    measure(root, scales[0])
    return widths


def publication_checks(spec, location, work):
    pdf = location / (spec.stem + ".pdf")
    locale = {**os.environ, "LC_ALL": "C"}
    report = []
    for program, flags in (("pdffonts", []), ("pdfimages", ["-list"])):
        table = subprocess.check_output([program, *flags, pdf], text=True, env=locale)
        report.append(f"{program} ({pdf.name})\n{table}")
    report.append("x-ppi/y-ppi use embedded pixels at PDF placement size. Check original crop "
                  "pixels / placed inches separately when a bitmap has been resampled.")
    for name, horizontal, vertical, target in spec.raster_sources:
        result = "below target" if min(horizontal, vertical) < target else "meets target"
        report.append(f"{name}: source crop at declared final placement "
                      f"{horizontal:.1f} x {vertical:.1f} ppi; {result} ({target:g} ppi).")
    sizes = subprocess.check_output(["pdftohtml", "-xml", "-zoom", "2", "-i", "-stdout", pdf],
                                    env=locale)
    for font in ET.fromstring(sizes).iter("fontspec"):
        report.append(f"PDF text size estimate: {font.get('family')}, "
                      f"{float(font.attrib['size']) / 2:g} pt (half-point resolution).")
    widths = pdf_stroke_widths(pdf, work)
    report.append(f"Measurable explicit PDF strokes in pt (uniform transforms, rounded): {sorted(widths)}")
    report.append("Verify outlined/raster labels and stroke widths against transformed master "
                  "objects and inspect the upload file at its final dimensions.")
    for path in sorted(location.iterdir()):
        line = f"{path.name}: {path.stat().st_size} bytes"
        if path.suffix in (".png", ".tiff"):
            with Image.open(path) as image:
                compression = image.info.get("compression", "DEFLATE" if path.suffix == ".png" else "unknown")
                line += f", {image.mode}, compression={compression}, ICC={bool(image.info.get('icc_profile'))}"
        report.append(line)
    if spec.comparison == "identical":
        with Image.open(location / (spec.stem + ".png")) as png, Image.open(location / (spec.stem + ".tiff")) as tif:
            first = displayed(png, spec.background)
            second = displayed(tif, spec.background)
            box = ImageChops.difference(first, second).getbbox()
            need(box is None, f"PNG and TIFF display pixels differ within {box}")
        report.append(f"PNG/TIFF displayed pixels identical on {spec.background}.")
    else:
        report.append("PNG/TIFF visual comparison requested; inspect all four proofs.")
    target = work / "publication-checks.txt"
    target.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Font, placement PPI and export report: {target}")


def render(spec, location, work):
    proof = work / "render"
    proof.mkdir()
    separate_process = [f"--app-id-tag=figure{uuid4().hex}"] if sys.platform.startswith("linux") else []
    run_checked(["inkscape", *separate_process, "--export-dpi=127", f"--export-filename={proof/'svg.png'}",
                 location / (spec.stem + ".svg")],
                env={**os.environ, "INKSCAPE_PROFILE_DIR":str(work/"inkscape"), "GSETTINGS_BACKEND":"memory"})
    width, height = (round(mm * 127 / 25.4) for mm in spec.mm)
    # Some Poppler versions ignore UserUnit at fixed DPI. Fit the visible crop
    # to its verified physical long edge, preserving rotation and aspect ratio.
    run_checked(["pdftoppm", "-png", "-cropbox", "-scale-to", max(width, height),
                 "-singlefile", location / (spec.stem + ".pdf"), proof/"pdf"])
    paths = [proof/"svg.png", proof/"pdf.png", location/(spec.stem+".png"), location/(spec.stem+".tiff")]
    sheet = Image.new("RGB", (2*width, 2*(height+20)), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (label, path) in enumerate(zip(("SVG", "PDF", "PNG", "TIFF"), paths)):
        x, y = (i % 2)*width, (i // 2)*(height+20)
        with Image.open(path) as image:
            if label == "PDF":
                need(abs(image.width - width) <= 2 and abs(image.height - height) <= 2,
                     f"Rendered PDF crop {image.size} differs from expected {(width, height)} px")
            panel = displayed(image, spec.background).resize((width, height), Image.Resampling.LANCZOS)
        draw.text((x+4, y+2), label, fill="black")
        sheet.paste(panel, (x, y+20))
    sheet.save(proof/"four-formats.png", dpi=(127, 127))
    print(f"Rendered proofs at 127 dpi in {proof}. Review at {spec.mm[0]:g} × {spec.mm[1]:g} mm.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path, help="SVG, PDF, PNG, TIFF or JPEG file, or the strict delivery README.md")
    p.add_argument("--project", type=Path, help="Project root for the strict README check")
    p.add_argument("--rebuild", action="store_true", help="Build in a filesystem and network namespace")
    p.add_argument("--work-dir", type=Path, help="New external directory for trial and review files")
    p.add_argument("--runtime", action="append", type=Path, default=[], help="Read-only trusted tool environment")
    p.add_argument("--allow-file", action="append", type=Path, default=[],
                   help="One user-authorized external file, linked by its resolved absolute path in the README")
    p.add_argument("--size-mm", metavar=("WIDTH", "HEIGHT"), type=float, nargs=2,
                   help="Check the physical dimensions of a stand-alone figure")
    p.add_argument("--pixels", metavar=("WIDTH", "HEIGHT"), type=int, nargs=2,
                   help="Check the pixel dimensions of a stand-alone raster image")
    p.add_argument("--min-ppi", type=float, help="Minimum recorded resolution on both raster axes")
    p.add_argument("--mode", help="Expected Pillow colour mode of a stand-alone raster image")
    p.add_argument("--max-bytes", type=int, help="Maximum size of a stand-alone file")
    p.add_argument("--font-family", action="append", help="Expected PDF family or SVG local font mapping")
    args = p.parse_args()
    measurements = (args.size_mm, args.pixels, args.min_ppi, args.mode, args.max_bytes)
    if args.input.suffix.lower() != ".md":
        if args.project or args.rebuild or args.work_dir or args.runtime or args.allow_file:
            p.error("project and rebuild options apply to a strict README.md delivery")
        values = [*(args.size_mm or []), *(args.pixels or [])]
        values += [v for v in (args.min_ppi, args.max_bytes) if v is not None]
        if any(not math.isfinite(value) or value <= 0 for value in values):
            p.error("measurement targets must be finite and positive")
        inspect_file(args.input, args)
        return
    if not args.project:
        p.error("--project is required when checking a strict README.md delivery")
    if any(value is not None for value in measurements):
        p.error("single-file measurement options require a figure file rather than a README")
    if args.rebuild and not sys.platform.startswith("linux"):
        raise IsolationUnavailable("Bubblewrap rebuild requires Linux")
    tools = ("pdffonts", "pdfimages", "pdftohtml", "pdftocairo", "pdftoppm", "inkscape")
    missing = [name for name in tools if not shutil.which(name)]
    need(not missing, f"Strict delivery check requires these commands on PATH: {', '.join(missing)}")
    allowed = {p.resolve(strict=True) for p in args.allow_file}
    spec = parse(args.input, args.project, allowed)
    if args.work_dir:
        work = args.work_dir.resolve()
        need(not work.is_relative_to(spec.root), "Review directory must be outside the project")
        work.mkdir(parents=True, exist_ok=False)
    else:
        work = Path(tempfile.mkdtemp(prefix="figure-verification-"))
    print(f"Review workspace: {work}", flush=True)
    source = restricted_build(spec, work, args.runtime) if args.rebuild else spec.results
    artwork(spec, source)
    for suffix in (".svg", ".pdf"):
        check_fonts(source / (spec.stem + suffix), args.font_family)
    publication_checks(spec, source, work)
    render(spec, source, work)
    print(f"Passed README and four-file technical checks ({'isolated build' if args.rebuild else 'existing files only'}).")
    print("Record the actual visual observations in Verification before delivery.")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except IsolationUnavailable as error:
        print(f"Isolated rebuild unverified: {error}", file=sys.stderr)
        sys.exit(3)
    except subprocess.CalledProcessError as error:
        print(f"Verification failed: {Path(error.cmd[0]).name} exited with status {error.returncode}", file=sys.stderr)
        sys.exit(1)
    except (ValueError, OSError, SyntaxError, ET.ParseError, Image.DecompressionBombError) as error:
        print(f"Verification failed: {error}", file=sys.stderr)
        sys.exit(1)
