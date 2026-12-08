from __future__ import annotations

import copy
import csv
import io
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from apps.engine import private_staging

from apps.engine.parse_budget import checkpoint
from apps.engine.imageprep import (
    assess as _assess_image,
    deskew as _deskew_image,
    resolution_scale as _resolution_scale,
    variant_sequence as _variant_sequence,
)
from apps.engine.pdf_extract import ExtractedPdf, LineBox, PageText, WordBox

_REPO_ROOT = Path(__file__).resolve().parents[2]
_MIN_WORD_CONF = 40.0
_MIN_RAPID_SCORE = 0.35
_RENDER_SCALE = 2.0
_RETRY_SCALE = 3.0
_MAX_OCR_IMAGE_SIDE = 4500
_MIN_OCR_IMAGE_SIDE = 1200
# OCR result quality targets used to decide whether a better variant or a
# higher-resolution retry is worth trying (Phase 3/4 quality selection).
_GOOD_ENOUGH_MEAN_CONF = 0.86
_IMAGE_ENGINE_RETRY_CONF = 0.78
_IMAGE_LOW_CONF = 0.60
_IMAGE_TINY_LONG_EDGE = 240
_IMAGE_TINY_SHORT_EDGE = 80
_rapidocr_singleton = None
_rapidocr_lock = threading.Lock()

# --- Image extraction cache -------------------------------------------------
# The classifier OCRs a raster to decide what it is, then the bank/invoice
# parser OCRs the very same file moments later.  Running the engine twice
# doubles the wall time of a scanned dump, so the last few image extractions
# are kept in memory, keyed on the file's identity (resolved path + mtime +
# size).  A replaced or re-imported file gets a different key, so cached text
# can never leak into a new file's parse.
_EXTRACTION_CACHE_LOCK = threading.Lock()
_EXTRACTION_CACHE: "OrderedDict[tuple[str, int, int], tuple[int, ExtractedPdf]]" = OrderedDict()
_EXTRACTION_CACHE_MAX_ENTRIES = 16
_EXTRACTION_CACHE_MAX_BYTES = 32 * 1024 * 1024
_extraction_cache_bytes = 0
# Rough per-object cost of a LineBox/WordBox dataclass (fields + __dict__).
_BOX_BYTES_ESTIMATE = 200


def _rapidocr_engine():
    global _rapidocr_singleton
    if _rapidocr_singleton is False:
        return None
    if _rapidocr_singleton is not None:
        return _rapidocr_singleton
    with _rapidocr_lock:
        # Re-check inside the lock: two threads can pass the fast path.
        if _rapidocr_singleton is False:
            return None
        if _rapidocr_singleton is not None:
            return _rapidocr_singleton
        try:
            from rapidocr import RapidOCR

            _rapidocr_singleton = RapidOCR()
        except Exception:
            _rapidocr_singleton = False
            return None
        return _rapidocr_singleton


def ocr_available() -> bool:
    """A cheap availability answer: is an OCR engine *installed*?

    Building the RapidOCR engine loads its models and costs seconds, so
    asking "is OCR available?" never builds it — a module lookup answers
    that.  A broken engine fails loudly at OCR time instead of silently
    downgrading a batch to "not asserted".
    """

    try:
        from importlib.util import find_spec

        if find_spec("rapidocr") is not None:
            return True
    except (ImportError, ValueError):
        pass
    return find_tesseract() is not None


def _frozen_roots() -> list[Path]:
    import sys

    roots: list[Path] = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        roots.append(exe_dir)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            roots.append(Path(meipass))
    return roots


def find_tesseract() -> Path | None:
    """Search local tesseract.exe locations. First existing hit wins."""
    env = os.environ.get("CAUNPACKER_TESSERACT")
    if env:
        env_path = Path(env)
        if env_path.is_file():
            return env_path
        nested = env_path / "tesseract.exe"
        if nested.is_file():
            return nested

    local = os.environ.get("LOCALAPPDATA")
    candidates = []
    for root in _frozen_roots():
        candidates.append(root / "tesseract" / "tesseract.exe")
        candidates.append(root / "tesseract.exe")
    if local:
        candidates.append(Path(local) / "CAUnpacker" / "tesseract" / "tesseract.exe")
    # Tests override LOCALAPPDATA; still look at the real user library.
    candidates.append(Path.home() / "AppData" / "Local" / "CAUnpacker" / "tesseract" / "tesseract.exe")
    candidates.extend(
        [
            _REPO_ROOT / "third_party" / "tesseract" / "tesseract.exe",
            Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
            Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
        ]
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate

    which = shutil.which("tesseract")
    if which:
        found = Path(which)
        if found.is_file():
            return found
    return None


def tesseract_status() -> dict:
    """{found: bool, path: str|None, note: str} — never raises, never downloads."""
    exe = find_tesseract()
    if exe is None:
        return {
            "found": False,
            "path": None,
            "note": (
                "Tesseract not found. Set CAUNPACKER_TESSERACT, or place tesseract.exe "
                "under %LOCALAPPDATA%\\CAUnpacker\\tesseract\\ or "
                "third_party\\tesseract\\. No cloud OCR is used."
            ),
        }
    return {
        "found": True,
        "path": str(exe),
        "note": f"Local Tesseract at {exe}. Images stay on this PC; no cloud OCR.",
    }


def ocr_image_lines(
    image_path: Path,
    page: int,
    page_width_pts: float,
    page_height_pts: float,
    scale: float,
) -> list[LineBox]:
    """OCR a page image. Pixel boxes (top-left) become PDF user-space LineBoxes."""
    lines, _, _ = ocr_image_page(image_path, page, page_width_pts, page_height_pts, scale)
    return lines


def ocr_image_page(
    image_path: Path,
    page: int,
    page_width_pts: float,
    page_height_pts: float,
    scale: float,
    *,
    try_alternate_engine: bool = False,
) -> tuple[list[LineBox], list[WordBox], str]:
    """OCR one page image with preprocessing-variant selection.

    A small set of candidate preprocessing variants (original, contrast,
    denoise, local threshold) is OCR'd and the variant whose result carries
    the best *measured* recognition quality wins.  This is the controlled
    fallback from the scanning plan: no aggressive transform is applied
    blindly, and the winner is recorded.
    """
    return _ocr_variants(
        _variant_sequence_for(image_path), page, page_width_pts, page_height_pts, scale,
        try_alternate_engine=try_alternate_engine,
    )


def _ocr_variants(
    variants, page: int, page_width_pts: float, page_height_pts: float, scale: float,
    *, try_alternate_engine: bool = False,
) -> tuple[list[LineBox], list[WordBox], str]:
    best_words: list[tuple[float, float, float, float, str, float | None]] = []
    best_engine = "none"
    best_quality = -1.0
    best_variant = "original"
    best_path: Path | bytes | None = None

    def score(words: list[tuple[float, float, float, float, str, float | None]]) -> float:
        scores = [c for c in (item[5] for item in words) if c is not None]
        if not scores:
            return 0.0
        mean = sum(scores) / len(scores)
        # Too few recognised words means the variant destroyed content even if
        # the survivors look confident.  Scale quality down towards zero.
        if len(words) < 5:
            mean *= len(words) / 5.0
        # A digit run broken by a non-standard separator ("00·00086" for
        # "98,000.00") is a recognition failure the engine is confident about;
        # penalise it so another preprocessing variant gets a chance.
        if _has_suspicious_amount_token(item[4] for item in words):
            mean *= 0.5
        return mean

    most_words = 0
    most_words_result: tuple[list, str, float, Path | bytes] | None = None
    for variant_name, variant_path in variants:
        words: list[tuple[float, float, float, float, str, float | None]] = []
        engine = "none"
        words, engine = _rapidocr_words(variant_path, page_width_pts, page_height_pts, scale)
        if not words:
            words, engine = _tesseract_words(variant_path, page_width_pts, page_height_pts, scale)
        if not words:
            continue
        quality = score(words)
        if quality > best_quality:
            best_words = words
            best_engine = engine
            best_quality = quality
            best_variant = variant_name
            best_path = variant_path
        if len(words) > most_words:
            most_words = len(words)
            most_words_result = (words, engine, quality, variant_path)
        if quality >= _GOOD_ENOUGH_MEAN_CONF and not _has_suspicious_amount_token(
            item[4] for item in words
        ):
            break

    # A preprocessing variant can raise the *mean* confidence by losing the
    # hard region entirely — a stamp-blanked band of rows scores ~1.0 on the
    # few words that survive.  Never accept a winner that lost a substantial
    # share of the page: prefer the fullest reading when the confident
    # winner dropped more than a third of the words some variant could see.
    if (
        most_words_result is not None
        and len(best_words) < most_words * 0.67
        and (most_words_result[2] or 0.0) >= best_quality * 0.5
    ):
        best_words, best_engine, best_quality, best_path = most_words_result
        best_variant = f"{best_variant}+full"

    # A weak non-empty RapidOCR pass used to prevent Tesseract from getting a
    # chance. Retry once on the best preprocessing variant for standalone
    # images, without replacing a result with a short confident fragment.
    if (
        try_alternate_engine and best_path is not None
        and best_engine == "rapidocr" and best_quality < _IMAGE_ENGINE_RETRY_CONF
    ):
        alternate, alternate_engine = _tesseract_words(
            best_path, page_width_pts, page_height_pts, scale
        )
        if len(alternate) * 5 >= len(best_words) * 4 and score(alternate) > best_quality + 0.05:
            best_words, best_engine = alternate, alternate_engine

    page_no = page + 1 if page <= 0 else page
    lines = _lines_from_words(best_words, page_no)
    boxes = [
        WordBox(
            page=page_no,
            text=item[4],
            x=item[0],
            y=item[1],
            width=item[2],
            height=item[3],
            confidence=item[5],
        )
        for item in best_words
    ]
    engine_label = best_engine if best_words else "none"
    if best_variant != "original" and best_words:
        engine_label = f"{best_engine}:{best_variant}"
    return lines, boxes, engine_label


_SUSPICIOUS_AMOUNT_RE = re.compile(r"\d\s*[·•▪◦‣·]\s*\d")


def _has_suspicious_amount_token(tokens) -> bool:
    """True when any token looks like a broken amount (digits split by a
    bullet/separator glyph instead of a decimal point or comma)."""
    for token in tokens:
        text = str(token or "")
        if _SUSPICIOUS_AMOUNT_RE.search(text):
            return True
    return False


def _variant_sequence_for(image_path: Path) -> list[tuple[str, Path]]:
    """Build preprocessing variants next to the source image (best effort)."""
    try:
        from PIL import Image

        with Image.open(image_path) as source:
            image = source.convert("RGB")
        faint = bool(_assess_image(image).get("faint", False))
        variants = _variant_sequence(image, faint=faint)
    except Exception:
        return [("original", image_path)]
    out: list[tuple[str, Path]] = []
    for name, variant in variants:
        if name == "original":
            out.append((name, image_path))
            continue
        path = image_path.with_name(f"{image_path.stem}-{name}.png")
        try:
            variant.save(path, "PNG")
        except Exception:
            continue
        out.append((name, path))
    return out


def _rapidocr_words(
    image_path: Path | bytes, page_width_pts: float, page_height_pts: float, scale: float
) -> tuple[list[tuple[float, float, float, float, str, float | None]], str]:
    engine = _rapidocr_engine()
    if engine is None or scale <= 0:
        return [], "none"
    try:
        result = engine(image_path if isinstance(image_path, bytes) else str(image_path))
    except Exception:
        return [], "none"
    boxes = getattr(result, "boxes", None)
    txts = getattr(result, "txts", None)
    scores = getattr(result, "scores", None)
    if boxes is None or txts is None:
        return [], "none"
    words: list[tuple[float, float, float, float, str, float | None]] = []
    for index, text in enumerate(txts):
        token = (text or "").strip()
        if not token:
            continue
        confidence: float | None = None
        if scores is not None:
            try:
                score = float(scores[index])
            except (TypeError, ValueError, IndexError):
                score = None
            if score is not None:
                if score < _MIN_RAPID_SCORE:
                    continue
                confidence = score
        try:
            pts = boxes[index]
            xs = [float(pt[0]) for pt in pts]
            ys = [float(pt[1]) for pt in pts]
        except (TypeError, ValueError, IndexError):
            continue
        if not xs or not ys:
            continue
        left, top = min(xs), min(ys)
        right, bottom = max(xs), max(ys)
        width_px = right - left
        height_px = bottom - top
        if width_px <= 0 or height_px <= 0:
            continue
        x = left / scale
        width = width_px / scale
        height = height_px / scale
        y = page_height_pts - bottom / scale
        words.append((x, y, width, height, token, confidence))
    words.sort(key=lambda item: (-(item[1] + item[3] / 2.0), item[0]))
    return words, "rapidocr"


def _tesseract_words(
    image_path: Path | bytes, page_width_pts: float, page_height_pts: float, scale: float
) -> tuple[list[tuple[float, float, float, float, str, float | None]], str]:
    exe = find_tesseract()
    if exe is None:
        return [], "none"
    tessdata = exe.parent / "tessdata"
    env = os.environ.copy()
    if tessdata.is_dir():
        env.setdefault("TESSDATA_PREFIX", str(tessdata))
    try:
        image_bytes = image_path if isinstance(image_path, bytes) else image_path.read_bytes()
        result = subprocess.run(
            [str(exe), "stdin", "stdout", "tsv"], input=image_bytes,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
            timeout=45, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        reader = csv.DictReader(io.StringIO(result.stdout.decode("utf-8", "replace")), delimiter="\t", quoting=csv.QUOTE_NONE)
        rows = list(reader)
        data = {key: [row.get(key) or "" for row in rows] for key in (reader.fieldnames or [])}
    except (OSError, subprocess.SubprocessError, ValueError):
        return [], "none"

    words: list[tuple[float, float, float, float, str, float | None]] = []
    n = len(data.get("text") or [])
    for index in range(n):
        if data.get("level") is not None:
            try:
                if int(data["level"][index]) != 5:
                    continue
            except (TypeError, ValueError):
                pass
        text = (data["text"][index] or "").strip()
        if not text:
            continue
        try:
            conf = float(data["conf"][index])
        except (TypeError, ValueError):
            conf = -1.0
        if conf < _MIN_WORD_CONF:
            continue
        left = float(data["left"][index])
        top = float(data["top"][index])
        width_px = float(data["width"][index])
        height_px = float(data["height"][index])
        if width_px <= 0 or height_px <= 0 or scale <= 0:
            continue
        x = left / scale
        width = width_px / scale
        height = height_px / scale
        y = page_height_pts - (top + height_px) / scale
        words.append((x, y, width, height, text, conf / 100.0))
    words.sort(key=lambda item: (-(item[1] + item[3] / 2.0), item[0]))
    return words, "tesseract"


def _lines_from_words(
    words: list[tuple[float, float, float, float, str, float | None]], page_no: int
) -> list[LineBox]:
    bands: list[list[tuple[float, float, float, float, str, float | None]]] = []
    for word in words:
        placed = False
        for band in bands:
            if abs(word[1] - band[0][1]) <= max(3.0, word[3] * 0.6):
                band.append(word)
                placed = True
                break
        if not placed:
            bands.append([word])
    lines: list[LineBox] = []
    for band in bands:
        band.sort(key=lambda item: item[0])
        text = " ".join(item[4] for item in band)
        xs = [item[0] for item in band]
        ys = [item[1] for item in band]
        rights = [item[0] + item[2] for item in band]
        tops = [item[1] + item[3] for item in band]
        lines.append(
            LineBox(
                page=page_no,
                text=text,
                x=min(xs),
                y=min(ys),
                width=max(rights) - min(xs),
                height=max(tops) - min(ys),
            )
        )
    return lines


def extract_image(path: Path) -> ExtractedPdf:
    """OCR a raster statement or invoice.

    The image is normalised (EXIF orientation, colour mode) and scaled for a
    reliable OCR pass.  The page coordinate system remains the *original*
    oriented pixel grid, so source boxes still open the right crop in the UI.
    If no local OCR engine is present, return empty lines, engine='none'.

    Results are memoised per file identity for the life of the process, so a
    classifier pass and the parser pass over the same image share one engine
    run.  Every caller gets its own deep copy.
    """
    path = Path(path)
    key = _extraction_cache_key(path)
    cached = _extraction_cache_get(key)
    if cached is not None:
        return cached
    extracted = _extract_image_uncached(path)
    _extraction_cache_put(key, extracted)
    return extracted


def _image_quality_issue(width: float, height: float, words: list[WordBox]) -> str | None:
    from apps.engine.evidence import summarise_word_confidence

    readable = [word for word in words if any(char.isalnum() for char in word.text)]
    if not readable:
        return "low_quality_image"
    if len(readable) < 5 and (
        max(width, height) < _IMAGE_TINY_LONG_EDGE or min(width, height) < _IMAGE_TINY_SHORT_EDGE
    ):
        return "low_quality_image"

    summary = summarise_word_confidence(readable)
    if summary and summary["mean_confidence"] < _IMAGE_LOW_CONF:
        return "low_quality_image"
    # A good page-average can hide an isolated damaged amount. The same
    # separator check already steers OCR retries; keep unresolved suspect
    # amounts out of the pack rather than assuming a decimal point.
    if _has_suspicious_amount_token(word.text for word in readable):
        return "low_quality_image"
    return None


def _extract_image_uncached(path: Path) -> ExtractedPdf:
    if not ocr_available():
        return ExtractedPdf(pdf_type="image_based", page_count=1, image_review_code="image_ocr_unavailable")

    extracted = _ocr_image_once(path, min_side=_MIN_OCR_IMAGE_SIDE)
    # A statement row whose *number* came back with notably lower
    # confidence than the rest of the page is a digit misread in the
    # making (measured on a real low-resolution scan: one balance read
    # "3998660" at 0.64 while the rest of the page scored ~1.0).  One
    # re-read at a larger working size fixed it, so when a weak numeric
    # word exists and a larger pass is allowed, try once and keep the
    # pass with the better measured quality.
    if (
        0.0 < _weak_numeric_confidence(extracted) < 0.9
        and _MIN_OCR_IMAGE_SIDE * 2 <= _MAX_OCR_IMAGE_SIDE
    ):
        retry = _ocr_image_once(path, min_side=_MIN_OCR_IMAGE_SIDE * 2)
        if _ocr_quality(retry) > _ocr_quality(extracted):
            extracted = retry
    return extracted


def _ocr_image_once(path: Path, *, min_side: int) -> ExtractedPdf:
    with private_staging.TemporaryDirectory("raster") as inner:
        prepared = _prepare_image(path, Path(inner), min_side=min_side)
        if prepared is None:
            return ExtractedPdf(pdf_type="image_based", page_count=1, image_review_code="image_unreadable")
        ocr_path, width_pts, height_pts, scale = prepared
        lines, boxes, engine = ocr_image_page(
            ocr_path, 1, width_pts, height_pts, scale, try_alternate_engine=True
        )
        # The re-read crops the *prepared* image: the word boxes live in the
        # prepared image's coordinate space (it may have been deskewed), and
        # their y runs bottom-up (PDF-style), so the strip needs the flip.
        # The re-read works in tuple space (the shape _rapidocr_words
        # produces) and converts back to boxes for the returned result.
        word_tuples = [
            (b.x, b.y, b.width, b.height, b.text or "", b.confidence) for b in boxes
        ]
        rewords = _reread_weak_numeric_words(
            ocr_path, word_tuples, page_height_pts=height_pts, scale=scale
        )
        if rewords != word_tuples:
            lines = _lines_from_words(rewords, 1)
            boxes = [
                WordBox(
                    page=1,
                    text=item[4],
                    x=item[0],
                    y=item[1],
                    width=item[2],
                    height=item[3],
                    confidence=item[5],
                )
                for item in rewords
            ]
            engine = f"{engine}+cell_reread"

    text = "\n".join(line.text for line in lines)
    return ExtractedPdf(
        pdf_type="image_based",
        page_count=1,
        pages=[PageText(page=1, text=text, needs_ocr=False)],
        lines=lines,
        words=boxes,
        engine=engine if lines else "none",
        page_methods={1: engine} if lines else {},
        image_review_code=_image_quality_issue(width_pts, height_pts, boxes),
    )


_NUMERIC_WORD_RE = re.compile(r"\d")
_PLAIN_AMOUNT_RE = re.compile(r"^\d+(\.\d{1,2})?$")


def _reread_weak_numeric_words(
    ocr_path: Path,
    words: list[tuple[float, float, float, float, str, float | None]],
    *,
    page_height_pts: float,
    scale: float,
) -> list[tuple[float, float, float, float, str, float | None]]:
    """Re-read digit-bearing tokens whose confidence is not near-perfect.

    Measured on a real statement: RapidOCR read the printed ``9999.50`` as
    ``95`` at 0.73 while every other amount on the page scored ~1.0.  A
    narrow crop around the token came back empty (the detection lost it),
    but a 4x upscale of the token's **full-width row strip** read
    ``9999.50`` at 0.9999.  The strip is cut from the same prepared image
    the words came from, with the y band flipped (the word y runs
    bottom-up, PDF-style, over the prepared image's pixels); the re-read
    replaces the token only when a valid amount appears at the same
    horizontal position and the model is *more* confident about it.
    """

    from PIL import Image

    # ``words`` arrives in tuple space (the shape _rapidocr_words produces).
    suspicious = [
        w
        for w in words
        if (w[5] is not None and w[5] < 0.95) and w[4] and _NUMERIC_WORD_RE.search(w[4])
    ]
    if not suspicious:
        return words
    page = Image.open(ocr_path).convert("L")
    image_height = page.height
    out: list[tuple[float, float, float, float, str, float | None]] = []
    replaced = 0
    for word in words:
        if word not in suspicious:
            out.append(word)
            continue
        # The word's y runs bottom-up over the display grid; convert to the
        # prepared image's top-down pixel band.
        top_px = (page_height_pts - word[1] - word[3]) * scale
        bottom_px = (page_height_pts - word[1]) * scale
        crop = page.crop(
            (
                0,
                max(0, int(top_px - word[3] * scale)),
                page.width,
                min(image_height, int(bottom_px + word[3] * scale)),
            )
        )
        big = crop.resize(
            (crop.width * 4, crop.height * 4), Image.Resampling.LANCZOS
        )
        with private_staging.TemporaryDirectory("raster") as tmp:
            crop_path = Path(tmp) / "crop.png"
            big.save(crop_path)
            rewords, _engine = _rapidocr_words(crop_path, big.width, big.height, 1.0)
        centre = word[0] + word[2] / 2.0
        tolerance = max(word[2], word[3] * 2.0)
        best = None
        for reword in rewords:
            # _rapidocr_words returns (x, y, width, height, text, confidence).
            re_x, re_width = reword[0], reword[2]
            text = (reword[4] or "").strip()
            token = text.replace(",", "").replace("₹", "").replace(" ", "")
            if not token or not _PLAIN_AMOUNT_RE.match(token):
                continue
            # Map the re-read token's centre back to page coordinates (the
            # strip is a 4x upscale of the full-width row) and keep only the
            # token that sits where the original was.
            re_centre = (re_x + re_width / 2.0) / 4.0
            if abs(re_centre - centre) > tolerance:
                continue
            confidence = reword[5] if reword[5] is not None else 0.0
            if best is None or confidence > best[1]:
                best = (text, confidence)
        if best and best[1] > (word[5] if word[5] is not None else 0.0):
            replaced += 1
            out.append(
                (word[0], word[1], word[2], word[3], best[0], best[1])
            )
        else:
            out.append(word)
    if replaced:
        print(
            f"Re-read {replaced} weak numeric token(s) from their row strips",
            file=sys.stderr,
        )
    return out


def reread_row_amounts(
    path: Path,
    page_bbox: str,
    *,
    band_factor: float = 1.2,
    upscale: int = 4,
) -> list[tuple[str, float, float]]:
    """OCR one printed row's full-width strip at a larger scale.

    Used when a row's printed balance refuses to tie: the page is the evidence,
    so the row is read again from the *same* prepared image, with a band one
    row tall above and below, and the tokens come back as
    ``(text, confidence, centre_x)``.  Nothing is chosen here — the caller
    decides using the printed balance arithmetic, which is the only witness
    that can tell two candidate amounts apart.

    The band is deliberately wider than the tight strip used for weak-token
    repair: at ±1.2 row heights the target amount is whole, while a tighter
    band can clip its digits (measured: ``2345.50`` came back as ``234``).

    Results are memoised per (file, box, band, scale): the strategy ladder can
    ask for the same row from two readers, and preparing the page is the
    expensive half.
    """
    return list(_reread_row_amounts_cached(str(path), page_bbox, band_factor, upscale))


@lru_cache(maxsize=64)
def _reread_row_amounts_cached(
    path_text: str,
    page_bbox: str,
    band_factor: float,
    upscale: int,
) -> tuple[tuple[str, float, float], ...]:
    path = Path(path_text)
    try:
        _x, y, _w, h = (float(part) for part in str(page_bbox).split(","))
    except (TypeError, ValueError):
        return []
    if h <= 0:
        return []

    from PIL import Image

    with tempfile.TemporaryDirectory(prefix="caunpacker_row_reread_") as tmp:
        prepared = _prepare_image(Path(path), Path(tmp))
        if prepared is None:
            return []
        ocr_path, _width_pts, height_pts, scale = prepared
        page = Image.open(ocr_path).convert("L")
        top_px = (height_pts - (y + h * band_factor)) * scale
        bottom_px = (height_pts - (y - h * band_factor)) * scale
        strip = page.crop(
            (0, max(0, int(top_px)), page.width, min(page.height, int(bottom_px)))
        )
        if strip.width < 8 or strip.height < 4:
            return []
        big = strip.resize(
            (strip.width * upscale, strip.height * upscale), Image.Resampling.LANCZOS
        )
        crop_path = Path(tmp) / "row.png"
        big.save(crop_path)
        words, _engine = _rapidocr_words(crop_path, big.width, big.height, 1.0)

    amounts: list[tuple[str, float, float]] = []
    for word in words:
        text = (word[4] or "").strip()
        token = text.replace(",", "").replace("₹", "").replace(" ", "")
        if not token or not _PLAIN_AMOUNT_RE.match(token):
            continue
        confidence = float(word[5]) if word[5] is not None else 0.0
        amounts.append((token, confidence, word[0] + word[2] / 2.0))
    return tuple(amounts)


def _weak_numeric_confidence(extracted: ExtractedPdf) -> float:
    """The lowest confidence among digit-bearing words (1.0 when none)."""

    confidences = [
        word.confidence
        for word in extracted.words
        if word.confidence is not None and _NUMERIC_WORD_RE.search(word.text or "")
    ]
    return min(confidences) if confidences else 1.0


def _ocr_quality(extracted: ExtractedPdf) -> float:
    """Measured recognition quality, the same measure the variant ladder uses."""

    scores = [w.confidence for w in extracted.words if w.confidence is not None]
    if not scores:
        return 0.0
    mean = sum(scores) / len(scores)
    if len(extracted.words) < 5:
        mean *= len(extracted.words) / 5.0
    if _has_suspicious_amount_token(w.text for w in extracted.words):
        mean *= 0.5
    return mean


def _extraction_cache_key(path: Path) -> tuple[str, int, int] | None:
    """Identity of the file's current bytes. ``None`` bypasses the cache."""
    try:
        resolved = path.resolve()
        stat = resolved.stat()
    except OSError:
        return None
    if stat.st_size <= 0:
        return None
    return (str(resolved).lower(), stat.st_mtime_ns, stat.st_size)


def _extracted_size_estimate(extracted: ExtractedPdf) -> int:
    total = _BOX_BYTES_ESTIMATE
    for line in extracted.lines:
        total += _BOX_BYTES_ESTIMATE + len(line.text or "")
    for word in extracted.words:
        total += _BOX_BYTES_ESTIMATE + len(word.text or "")
    for page in extracted.pages:
        total += _BOX_BYTES_ESTIMATE + len(page.text or "")
    return total


def _extraction_cache_get(key: tuple[str, int, int] | None) -> ExtractedPdf | None:
    if key is None:
        return None
    with _EXTRACTION_CACHE_LOCK:
        stored = _EXTRACTION_CACHE.get(key)
        if stored is None:
            return None
        _EXTRACTION_CACHE.move_to_end(key)
        value = stored[1]
    # Parsers merge and reorder box lists, so hand out a private copy.
    return copy.deepcopy(value)


def _extraction_cache_put(
    key: tuple[str, int, int] | None, extracted: ExtractedPdf
) -> None:
    global _extraction_cache_bytes
    if key is None:
        return
    # An empty pass is a failure (no engine yet, driver crash, unreadable
    # image), not a result.  Pinning it would make the file unreadable for
    # the rest of the session after a driver fix, so failures are never kept.
    if not extracted.lines and not extracted.words:
        return
    size = _extracted_size_estimate(extracted)
    if size > _EXTRACTION_CACHE_MAX_BYTES:
        return
    stored = copy.deepcopy(extracted)
    with _EXTRACTION_CACHE_LOCK:
        previous = _EXTRACTION_CACHE.pop(key, None)
        if previous is not None:
            _extraction_cache_bytes -= previous[0]
        _EXTRACTION_CACHE[key] = (size, stored)
        _extraction_cache_bytes += size
        while _EXTRACTION_CACHE and (
            len(_EXTRACTION_CACHE) > _EXTRACTION_CACHE_MAX_ENTRIES
            or _extraction_cache_bytes > _EXTRACTION_CACHE_MAX_BYTES
        ):
            _evicted_key, (evicted_size, _value) = _EXTRACTION_CACHE.popitem(last=False)
            _extraction_cache_bytes -= evicted_size


def clear_extraction_cache() -> None:
    """Drop every cached image OCR result (used when the library is wiped)."""
    global _extraction_cache_bytes
    with _EXTRACTION_CACHE_LOCK:
        _EXTRACTION_CACHE.clear()
        _extraction_cache_bytes = 0


def extraction_cache_info() -> dict:
    """{entries, bytes, max_entries, max_bytes} — diagnostics and tests."""
    with _EXTRACTION_CACHE_LOCK:
        return {
            "entries": len(_EXTRACTION_CACHE),
            "bytes": _extraction_cache_bytes,
            "max_entries": _EXTRACTION_CACHE_MAX_ENTRIES,
            "max_bytes": _EXTRACTION_CACHE_MAX_BYTES,
        }


def _prepare_image(
    path: Path, tmp_dir: Path, *, min_side: int = _MIN_OCR_IMAGE_SIDE
) -> tuple[Path, float, float, float] | None:
    """Return (ocr copy, display width, display height, ocr scale).

    Display dimensions are the original oriented pixel dimensions.  ``scale``
    converts OCR pixels back to that grid; a 2x upscale therefore has scale 2.
    """
    try:
        from PIL import Image, ImageOps

        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source)
            image.load()
            width, height = image.size
            if width <= 0 or height <= 0:
                return None
            if image.mode not in {"RGB", "L"}:
                image = image.convert("RGB")
            if image.mode == "L":
                image = ImageOps.autocontrast(image, cutoff=1).convert("RGB")
            else:
                image = ImageOps.autocontrast(image.convert("L"), cutoff=1).convert("RGB")

            longest = max(width, height)
            scale = 1.0
            if longest > _MAX_OCR_IMAGE_SIDE:
                scale = _MAX_OCR_IMAGE_SIDE / float(longest)
            elif longest < min_side:
                scale = min(2.0, min_side / float(longest))
            if abs(scale - 1.0) > 0.01:
                target = (
                    max(1, int(round(width * scale))),
                    max(1, int(round(height * scale))),
                )
                image = image.resize(target, Image.Resampling.LANCZOS)
            # Skewed phone photos band into wrong OCR lines; level the page
            # when the measured skew is meaningful.  The display grid is the
            # original orientation, so crops keep working either way.
            angle = _estimate_skew_safe(image)
            if angle:
                image, _applied = _deskew_image(image, angle)
            dest = tmp_dir / "page.png"
            image.save(dest, "PNG")
    except Exception:
        return None
    return dest, float(width), float(height), float(scale)


def _estimate_skew_safe(image) -> float:
    try:
        from apps.engine.imageprep import estimate_skew

        angle = estimate_skew(image)
        # Only rotate on meaningful skews — sub-degree estimates are noise,
        # and rotating for nothing costs accuracy on clean pages.
        return angle if abs(angle) >= 1.0 else 0.0
    except Exception:
        return 0.0


def ocr_pdf(path: Path, password: str | None = None) -> ExtractedPdf:
    """Render each page locally and OCR. Never uploads. RapidOCR first, Tesseract fallback."""
    page_count = _pdf_page_count(path, password)
    empty = ExtractedPdf(pdf_type="scanned", page_count=page_count, engine="none")
    if not ocr_available():
        return empty
    try:
        import pypdfium2
    except ImportError:
        return empty

    try:
        document = pypdfium2.PdfDocument(str(path), password=password or None)
    except Exception:
        return empty

    lines: list[LineBox] = []
    words: list[WordBox] = []
    pages: list[PageText] = []
    page_methods: dict[int, str] = {}
    warnings: list[str] = []
    engine_name = "none"
    try:
        checkpoint(len(document))
        for index in range(len(document)):
            checkpoint(index + 1)
            page = document[index]
            page_no = index + 1
            try:
                width = float(page.get_width())
                height = float(page.get_height())
                page_lines, page_words, used = _ocr_rendered_page(
                    page, page_no, width, height
                )
                if used != "none":
                    engine_name = used.split(":", 1)[0]
                    page_methods[page_no] = used
                elif not page_lines:
                    warnings.append(f"page {page_no} could not be OCR read")
            except Exception:
                page_lines = []
                page_words = []
                warnings.append(f"page {page_no} could not be OCR read")
            finally:
                page.close()
            lines.extend(page_lines)
            words.extend(page_words)
            pages.append(
                PageText(
                    page=page_no,
                    text="\n".join(line.text for line in page_lines),
                    needs_ocr=False,
                )
            )
    finally:
        document.close()

    return ExtractedPdf(
        pdf_type="scanned",
        page_count=len(pages) or page_count,
        pages=pages,
        lines=lines,
        words=words,
        engine=engine_name if lines else "none",
        page_methods=page_methods,
        warnings=warnings,
    )


def _ocr_rendered_page(
    page,
    page_no: int,
    width: float,
    height: float,
) -> tuple[list[LineBox], list[WordBox], str]:
    """OCR one rendered PDF page, with a measured quality-based retry.

    First pass renders at the standard scale.  When recognition quality is
    poor (few words or low mean confidence) the page is retried at a higher
    render scale with preprocessing variants and the better result wins.
    """
    from apps.engine.evidence import summarise_word_confidence

    def render(scale: float):
        # Bound native allocation before PDFium reads or copies a pixel buffer.
        if not (math.isfinite(width) and math.isfinite(height)) or min(width, height) <= 0:
            raise ValueError("PDF page has invalid dimensions")
        longest = max(width, height)
        scale = min(scale, (_MAX_OCR_IMAGE_SIDE - 1) / longest)
        bitmap = page.render(scale=scale)
        try:
            image = bitmap.to_pil()
            if image.mode not in {"RGB", "L"}:
                image = image.convert("RGB")
            # PDFium may expose a view into the bitmap. Own the pixels before closing it.
            return image.copy(), scale
        finally:
            bitmap.close()

    def recognise(image, scale):
        def variants():
            faint = bool(_assess_image(image).get("faint", False))
            for name, variant in _variant_sequence(image, faint=faint):
                with io.BytesIO() as buffer:
                    variant.save(buffer, "PNG")
                    yield name, buffer.getvalue()

        return _ocr_variants(variants(), page_no, width, height, scale)

    lines, words, engine = recognise(*render(_RENDER_SCALE))

    summary = summarise_word_confidence(words)
    weak = not words or (
        summary is not None and summary["mean_confidence"] < _GOOD_ENOUGH_MEAN_CONF
    ) or len(words) < 12
    if weak:
        try:
            retry_image = render(_RETRY_SCALE)
        except Exception:
            retry_image = None
        if retry_image is not None:
            retry_lines, retry_words, retry_engine = recognise(*retry_image)
            retry_summary = summarise_word_confidence(retry_words)
            if _better_result(retry_summary, summary, retry_lines, lines):
                lines, words, engine = retry_lines, retry_words, retry_engine

    if not (lines or words):
        return [], [], "none"
    return lines, words, engine


def _better_result(
    candidate, current, candidate_lines: list[LineBox], current_lines: list[LineBox]
) -> bool:
    """Quality comparison between two OCR passes over the same page.

    A retry must beat the current result on mean confidence *and* recognise a
    comparable number of words — a confident-but-empty pass is not better.
    """
    if candidate is None:
        return False
    if current is None:
        current = {"mean_confidence": 0.0, "word_count": 0}
    cand_words = candidate.get("word_count", 0) or 0
    cur_words = current.get("word_count", 0) or 0
    cand_conf = candidate.get("mean_confidence", 0.0) or 0.0
    cur_conf = current.get("mean_confidence", 0.0) or 0.0
    if cand_words * 4 < cur_words:
        return False
    if not current_lines:
        return bool(candidate_lines)
    return cand_conf > cur_conf


def ocr_pdf_pages(
    path: Path,
    page_numbers: list[int],
    password: str | None = None,
) -> ExtractedPdf:
    """OCR only the requested pages of a PDF (used by hybrid per-page routing).

    Returns an ExtractedPdf whose page numbering matches ``page_numbers``
    (1-based).  Never uploads anything.
    """
    wanted = sorted({int(n) for n in page_numbers if int(n) >= 1})
    empty = ExtractedPdf(pdf_type="scanned", page_count=0, engine="none")
    if not wanted or not ocr_available():
        return empty
    try:
        import pypdfium2
    except ImportError:
        return empty

    try:
        document = pypdfium2.PdfDocument(str(path), password=password or None)
    except Exception:
        return empty

    lines: list[LineBox] = []
    words: list[WordBox] = []
    pages: list[PageText] = []
    page_methods: dict[int, str] = {}
    warnings: list[str] = []
    engine_name = "none"
    total_pages = 0
    try:
        total_pages = len(document)
        checkpoint(total_pages)
        for index in wanted:
            checkpoint(index)
            if index > len(document):
                warnings.append(f"page {index} does not exist in this document")
                continue
            page = document[index - 1]
            page_no = index
            try:
                width = float(page.get_width())
                height = float(page.get_height())
                page_lines, page_words, used = _ocr_rendered_page(
                    page, page_no, width, height
                )
                if used != "none":
                    engine_name = used.split(":", 1)[0]
                    page_methods[page_no] = used
                elif not page_lines:
                    warnings.append(f"page {page_no} could not be OCR read")
            except Exception:
                page_lines = []
                page_words = []
                warnings.append(f"page {page_no} could not be OCR read")
            finally:
                page.close()
            lines.extend(page_lines)
            words.extend(page_words)
            pages.append(
                PageText(
                    page=page_no,
                    text="\n".join(line.text for line in page_lines),
                    needs_ocr=False,
                )
            )
    finally:
        document.close()

    return ExtractedPdf(
        pdf_type="scanned",
        page_count=total_pages,
        pages=pages,
        lines=lines,
        words=words,
        engine=engine_name if lines else "none",
        page_methods=page_methods,
        warnings=warnings,
    )


def _pdf_page_count(path: Path, password: str | None) -> int:
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(path), strict=False)
        if reader.is_encrypted and password:
            reader.decrypt(password)
        return len(reader.pages)
    except Exception:
        pass
    try:
        import pypdfium2

        document = pypdfium2.PdfDocument(str(path), password=password or None)
        try:
            return len(document)
        finally:
            document.close()
    except Exception:
        return 0
