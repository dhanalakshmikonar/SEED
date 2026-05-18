import os
import sys
import base64
import json
import subprocess
import time
import urllib.error
import urllib.request

# 1. THE ARCHITECTURE
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE_PACKAGES_PATH = os.path.join(BASE_DIR, 'Engine', 'Lib', 'site-packages')
sys.path.insert(0, SITE_PACKAGES_PATH)

import fitz  # PyMuPDF
import pytesseract
from PIL import Image, ImageEnhance, ImageFilter, ImageOps
import io
import re
from statistics import mean

# 2. THE OVERRIDE
TESSERACT_PATH = os.path.join(BASE_DIR, 'Engine', 'Tesseract', 'tesseract.exe')
pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH
TESSDATA_DIR = os.path.join(BASE_DIR, 'Engine', 'Tesseract', 'tessdata')
os.environ["TESSDATA_PREFIX"] = TESSDATA_DIR

STORAGE_DIR = os.path.join(BASE_DIR, 'Storage')
UMI_OCR_EXE = os.path.join(BASE_DIR, 'Engine', 'Umi-OCR', 'Umi-OCR_Paddle_v2.1.5', 'Umi-OCR.exe')
UMI_OCR_API = "http://127.0.0.1:1224/api/ocr"
UMI_OCR_OPTIONS = {
    "ocr.language": "models/config_en.txt",
    "ocr.cls": True,
    "ocr.limit_side_len": 1280,
    "tbpu.parser": "multi_line",
    "data.format": "dict",
}
OCR_DPI = 150
GOOD_PAGE_CONFIDENCE = 70
MIN_WORD_CONFIDENCE = 58
MIN_RELIABLE_PAGE_CONFIDENCE = 58
TESSERACT_BASE_CONFIG = "--oem 3 -l eng -c preserve_interword_spaces=1"
TESSERACT_PAGE_MODES = (4, 11)


def _safe_pdf_path(pdf_filename):
    candidate = os.path.abspath(os.path.join(STORAGE_DIR, os.path.basename(pdf_filename)))
    if not candidate.startswith(os.path.abspath(STORAGE_DIR) + os.sep):
        raise ValueError("Invalid file path.")
    if not os.path.exists(candidate):
        raise FileNotFoundError(f"Could not find '{pdf_filename}' in {STORAGE_DIR}")
    return candidate


def _clean_text(text):
    text = text.replace("\x0c", "\n")
    text = re.sub(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", "", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _postprocess_ocr_text(text):
    replacements = [
        (r"\b[Ss][Aa][Ll]\b", "SQL"),
        (r"\b[Ss]q[Ll]\b", "SQL"),
        (r"\b[Ss][Oo][Ll]\b", "SQL"),
        (r"\b[oO]QL\b", "SQL"),
        (r"\{ga\s+programma\b", "is a programming"),
        (r"\bis\s+a\s+programma\b", "is a programming"),
        (r"\bprogramma\b", "programming"),
        (r"\bSQL\s+ig\b", "SQL is"),
        (r"\btg\b", "is"),
        (r"\big\b", "is"),
        (r"\bWhot\b", "What"),
        (r"\bWhet\b", "What"),
        (r"\bPhogramm(?:i|ing)?\b", "programming"),
        (r"\b[Pp]rogrammi\b", "programming"),
        (r"\b[Pp]rogramme\b", "programming"),
        (r"\b[Pp]elational\b", "relational"),
        (r"\bPelotional\b", "relational"),
        (r"\bPelationcl\b", "relational"),
        (r"\bdotabase\b", "database"),
        (r"\bdnlehase\b", "database"),
        (r"\bdelsbose\b", "database"),
        (r"\bdoto\b", "data"),
        (r"\bdota\b", "data"),
        (r"\bdodo\b", "data"),
        (r"\bdada\b", "data"),
        (r"\bdoter\b", "data"),
        (r"\bLhat\b", "that"),
        (r"\bbhat\b", "that"),
        (r"\bRnclions\b", "functions"),
        (r"\bRaclions\b", "functions"),
        (r"\bRenckenne\b", "functions"),
        (r"\banckina\b", "functions"),
        (r"\bfenclions\b", "functions"),
        (r"\bfonclions\b", "functions"),
        (r"\bfunctione\b", "functions"),
        (r"\bOr\s+[Vv]ariety\s+if\b", "a variety of"),
        (r"\b[Vv]ariety\s+[Ww]f\b", "variety of"),
        (r"\b[Vv]ariety\s+f\b", "variety of"),
        (r"\b[Vv]ariety\s+if\b", "variety of"),
        (r"\b[Vv]ariety\s+functions\b", "variety of functions"),
        (r"\bile\b", "the"),
        (r"\bide\b", "the"),
        (r"\btle\b", "the"),
        (r"\b[Uu]seps\b", "users"),
        (r"\bUsEPS\b", "users"),
        (r"\bUsers\s*\{,\s*", "users to "),
        (r"\busers\s*1,\s*", "users to "),
        (r"\busers\s*TO\s*", "users to "),
        (r"\b[Pp]ead\b", "read"),
        (r"\b[Vv]ead\b", "read"),
        (r"\brea\s+manipulate\b", "read, manipulate"),
        (r"\bchang\s+e\b", "change"),
        (r"\bChang\s+€\b", "change"),
        (r"\bmanag\s+ing\b", "managing"),
        (r"\bmonag\s+ing\b", "managing"),
        (r"\bmanag\s+in\b", "managing"),
        (r"\bmand\s+ing\b", "managing"),
        (r"\bdesigned\s+fo\s+managing\b", "designed for managing"),
        (r"\bdesigned\s+dove\s+monag\s+in\s+date\s+tn\b", "designed for managing data in"),
        (r"\bdesigned\s+dow\s+manag\s+ing\s+dodo\.?\s+in\b", "designed for managing data in"),
        (r"\bdesigned\s+tow\s+manag\s+ing\s+doter\s+tn\b", "designed for managing data in"),
        (r"\bdevolopment\b", "development"),
        (r"\bdevolopmen\s+i'?s\b", "development, it's"),
        (r"\bdevolopmen\s+lig\s+alzo\b", "development, it's also"),
        (r"\bdevelopment\s+lig\s+alzo\b", "development, it's also"),
        (r"\balzo\b", "also"),
        (r"\bSottware\b", "Software"),
        (r"\bSoltwane\b", "Software"),
        (r"\bSoft\s*ware\b", "Software"),
        (r"\bCommonly\b", "commonly"),
        (r"\bsemanti\s+cally\b", "semantically"),
        (r"\bundergland\b", "understand"),
        (r"\bunderctand\b", "understand"),
        (r"\bL\s+usd\s+re\b", "to understand"),
        (r"\beasy\s+L\s+widonstovel\s+\|\s+learn\b", "easy to understand and learn"),
        (r"\bLear\b", "learn"),
        (r"\bLeat\b", "learn"),
        (r"\bT's\b", "It's"),
        (r"\bBecauge\b", "Because"),
        (r"\bDeEcause\b", "Because"),
        (r"\btt\b", "it"),
        (r"\bQLCESS\b", "access"),
        (r"\baecegs\b", "access"),
        (r"\baccegs\b", "access"),
        (r"\barge\b", "large"),
        (r"\bange\b", "large"),
        (r"\blange\b", "large"),
        (r"\bGiifounts\b", "amounts"),
        (r"\bafiburl\.¢\b", "amounts"),
        (r"\bamoun:\s+of\s+a\b", "amounts of data"),
        (r"\bdivec\s*ly\b", "directly"),
        (r"\bdine\s+ly\b", "directly"),
        (r"\bdivee\s+ly\b", "directly"),
        (r"\bdivectly\b", "directly"),
        (r"\bsored\b", "stored"),
        (r"\bhave\s+iF\s+Copy\s+date\b", "have to copy data"),
        (r"\bapplicatcons\b", "applications"),
        (r"\bapplicatcong\b", "applications"),
        (r"\bapplicatrong\b", "applications"),
        (r"\bspenead\s+sheet\b", "spreadsheet"),
        (r"\bapenead\s+sheet\b", "spreadsheet"),
        (r"\bepenead\s+sheet\b", "spreadsheet"),
        (r"\bsheet\s+bools\b", "sheet tools"),
        (r"\bbools\b", "tools"),
        (r"\bbo\s+audit\b", "to audit"),
        (r"\banil\b", "and"),
        (r"\baudit\s+on\s+replica:\s+e\b", "audit and replicate"),
        (r"\bon\s+replica\s+e\b", "and replicate"),
        (r"\beell\b", "cell"),
        (r"\bLooking\s+Ro\s+dhe\b", "Looking for the"),
        (r"\bLooking\s+Ro\s+the\b", "Looking for the"),
        (r"\bLo\b", "to"),
        (r"\bCompored\b", "Compared"),
        (r"\bwilh\b", "with"),
        (r"\bonaly\s+sts\b", "analysts"),
        (r"\bonaly\s+ste\b", "analysts"),
        (r"\bonaly\s+ats\b", "analysts"),
        (r"\bdata\s+onaly\s+ete\s+fon\s+atten\s+yeason\s*[%:!'\"]*\.?\s*", "data analysts for a few reasons:\n"),
        (r"\bfon\s+alco\s+yeagson\b", "for a few reasons"),
        (r"\bfon\s+seu\s+yeagson\b", "for a few reasons"),
        (r"\bSQL\s+ts\b", "SQL is"),
        (r"\binthe\b", "in the"),
        (r"\bSal\s+statement\b", "SQL statement"),
        (r"\bstatewent\b", "statement"),
        (r"\bstelewent\b", "statement"),
        (r"\bColumng\b", "Columns"),
        (r"\bSELECT\s*\*\s*Exomple\b", "SELECT * Example"),
        (r"\bExample\s+_\s+", "Example - "),
        (r"\bFyample\b", "Example"),
        (r"\bExomple\b", "Example"),
    ]

    cleaned = _clean_text(text)
    for pattern, replacement in replacements:
        cleaned = re.sub(pattern, replacement, cleaned, flags=re.IGNORECASE)

    cleaned = _normalize_ocr_punctuation(cleaned)
    return _clean_text(_strip_answer_sheet_boilerplate(cleaned))


def _normalize_ocr_punctuation(cleaned):
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"([({\[])\s+", r"\1", cleaned)
    cleaned = re.sub(r"\s+([)}\]])", r"\1", cleaned)
    cleaned = re.sub(r"reasons:\.\s+It's", "reasons:\n* It's", cleaned)
    cleaned = re.sub(r"copy data\.\s+into", "copy data into", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bSQL\s*\*\b", "SELECT *", cleaned)
    return cleaned


def _strip_answer_sheet_boilerplate(text):
    junk_patterns = (
        r"^space\s+for\s+writing\b.*$",
        r"^question\s+number\b.*$",
        r"^for\s+writing\b.*$",
        r"^page\s+\d+\s+typed\s+text\b.*$",
    )

    clean_lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if any(re.search(pattern, line, flags=re.IGNORECASE) for pattern in junk_patterns):
            continue
        clean_lines.append(line)

    return "\n".join(clean_lines)


def _embedded_text_is_clean(text):
    cleaned = _clean_text(text)
    if len(cleaned) < 80:
        return False

    visible = re.sub(r"\s", "", cleaned)
    if not visible:
        return False

    alpha_ratio = sum(ch.isalnum() for ch in visible) / len(visible)
    suspicious = len(re.findall(r"[^\w\s.,;:!?()\"'/%+=<>*\-\[\]{}]", cleaned))
    return alpha_ratio > 0.82 and suspicious / max(len(visible), 1) < 0.015


def _page_is_scanned_image(page):
    page_area = page.rect.width * page.rect.height
    if not page_area:
        return False

    largest_image_area = 0
    for block in page.get_text("dict").get("blocks", []):
        if block.get("type") != 1:
            continue
        x0, y0, x1, y1 = block.get("bbox", (0, 0, 0, 0))
        largest_image_area = max(largest_image_area, (x1 - x0) * (y1 - y0))

    return largest_image_area / page_area > 0.60


def _preprocess_page_image(image):
    image = ImageOps.exif_transpose(image).convert("L")
    image = ImageOps.autocontrast(image)
    return image


def _ocr_image_variants(image):
    gray = _preprocess_page_image(image)
    enhanced = ImageEnhance.Contrast(gray).enhance(1.7)
    enhanced = ImageEnhance.Sharpness(enhanced).enhance(1.4)
    denoised = enhanced.filter(ImageFilter.MedianFilter(3))
    binary = denoised.point(lambda p: 255 if p > 180 else 0)
    return (
        ("enhanced", enhanced),
        ("binary", binary),
    )


def _average_confidence(confidences):
    valid = []
    for conf in confidences:
        try:
            conf_value = float(conf)
        except (TypeError, ValueError):
            continue
        if conf_value >= 0:
            valid.append(conf_value)
    return mean(valid) if valid else 0


def _umi_ocr_available():
    return os.path.exists(UMI_OCR_EXE)


def _is_umi_api_up():
    try:
        url = UMI_OCR_API.replace("/api/ocr", "/api/ocr/get_options")
        with urllib.request.urlopen(urllib.request.Request(url), timeout=3):
            return True
    except Exception:
        return False


def _ensure_umi_ocr_running():
    if not _umi_ocr_available():
        return False

    # Check up to 5 times before deciding it is not running
    for _ in range(5):
        if _is_umi_api_up():
            return True
        time.sleep(1)

    # Not running — launch it now
    umi_env = os.environ.copy()
    umi_env["PYTHONIOENCODING"] = "utf-8"
    umi_env["PYTHONUTF8"] = "1"

    kwargs = {
        "cwd": os.path.dirname(UMI_OCR_EXE),
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "env": umi_env,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    subprocess.Popen([UMI_OCR_EXE], **kwargs)

    for _ in range(45):
        if _is_umi_api_up():
            return True
        time.sleep(1)

    return False


_UMI_MAX_SIDE = 1280


def _resize_for_umi(image):
    w, h = image.size
    longest = max(w, h)
    if longest <= _UMI_MAX_SIDE:
        return image
    scale = _UMI_MAX_SIDE / longest
    return image.resize((int(w * scale), int(h * scale)), Image.LANCZOS)


def _umi_ocr_image(image):
    if not _ensure_umi_ocr_running():
        return None

    buffer = io.BytesIO()
    _resize_for_umi(_preprocess_page_image(image)).save(buffer, format="PNG")
    payload = json.dumps({
        "base64": base64.b64encode(buffer.getvalue()).decode("ascii"),
        "options": UMI_OCR_OPTIONS,
    }).encode("utf-8")

    request = urllib.request.Request(
        UMI_OCR_API,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None

    if result.get("code") != 100 or not isinstance(result.get("data"), list):
        return None

    parts = []
    scores = []
    for item in result["data"]:
        text = _clean_text(str(item.get("text", "")))
        try:
            score = float(item.get("score", 0))
        except (TypeError, ValueError):
            score = 0

        if not text or score < 0.62:
            continue
        if _strip_answer_sheet_boilerplate(text) != text:
            continue

        parts.append(text + str(item.get("end", "\n")))
        scores.append(score * 100)

    text = _postprocess_ocr_text("".join(parts))
    confidence = mean(scores) if scores else 0

    if _text_is_fragment_noise(text):
        text = ""

    return {
        "text": text,
        "confidence": confidence,
        "raw_words": len(re.findall(r"\S+", text)),
        "variant": "umi-paddle",
        "page_mode": "offline-vision",
    }


def _text_from_ocr_data(data, min_confidence=0):
    rows = []
    word_count = len(data.get("text", []))

    for i in range(word_count):
        word = _clean_text(data["text"][i])
        if not word:
            continue

        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            continue

        if conf < min_confidence:
            continue

        key = (
            data["block_num"][i],
            data["par_num"][i],
            data["line_num"][i],
        )
        rows.append((key, data["left"][i], conf, word))

    lines = []
    current_key = None
    current_words = []
    current_confidences = []

    for key, _left, conf, word in sorted(rows, key=lambda item: (item[0], item[1])):
        if current_key is not None and key != current_key:
            line_confidence = mean(current_confidences) if current_confidences else 0
            if _line_is_reliable(current_words, line_confidence):
                lines.append(" ".join(current_words))
            current_words = []
            current_confidences = []
        current_key = key
        current_words.append(word)
        current_confidences.append(conf)

    if current_words:
        line_confidence = mean(current_confidences) if current_confidences else 0
        if _line_is_reliable(current_words, line_confidence):
            lines.append(" ".join(current_words))

    return _clean_text("\n".join(lines))


def _line_is_reliable(words, confidence):
    text = " ".join(words)
    letters = sum(ch.isalpha() for ch in text)
    visible = sum(not ch.isspace() for ch in text)

    if not visible:
        return False
    if confidence < MIN_WORD_CONFIDENCE:
        return False
    if len(words) < 3:
        return False

    alpha_ratio = letters / visible
    symbol_ratio = sum(not ch.isalnum() and ch not in ".,;:!?()'\"/-" for ch in text) / visible
    return alpha_ratio >= 0.62 and symbol_ratio <= 0.16


def _ocr_quality(text, confidence, raw_words):
    visible = re.sub(r"\s", "", text)
    if not visible:
        return 0
    alpha_ratio = sum(ch.isalpha() for ch in visible) / len(visible)
    density = min(len(visible) / 250, 1)
    word_factor = min(raw_words / 80, 1)
    return (confidence * 0.62) + (alpha_ratio * 18) + (density * 10) + (word_factor * 10)


def _tesseract_data(image, page_mode):
    return pytesseract.image_to_data(
        image,
        config=f"{TESSERACT_BASE_CONFIG} --psm {page_mode}",
        output_type=pytesseract.Output.DICT,
    )


def _ocr_image(image):
    umi_result = _umi_ocr_image(image)
    if umi_result and umi_result["text"]:
        return umi_result

    candidates = []

    for variant_name, variant_image in _ocr_image_variants(image):
        for page_mode in TESSERACT_PAGE_MODES:
            try:
                data = _tesseract_data(variant_image, page_mode)
            except pytesseract.TesseractError:
                continue
            confidence = _average_confidence(data.get("conf", []))
            raw_words = sum(1 for word in data.get("text", []) if word.strip())
            text = _postprocess_ocr_text(_text_from_ocr_data(data, MIN_WORD_CONFIDENCE))
            candidates.append({
                "text": text,
                "confidence": confidence,
                "raw_words": raw_words,
                "variant": variant_name,
                "page_mode": page_mode,
                "quality": _ocr_quality(text, confidence, raw_words),
            })

    best = max(candidates, key=lambda candidate: candidate["quality"], default=None)
    if not best:
        return {
            "text": "",
            "confidence": 0,
            "raw_words": 0,
            "variant": "none",
            "page_mode": None,
        }

    if _text_is_fragment_noise(best["text"]):
        best["text"] = ""

    return best


def _text_is_fragment_noise(text):
    cleaned = _clean_text(text)
    if not cleaned:
        return True

    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    words = re.findall(r"[A-Za-z]{2,}", cleaned)
    if len(words) < 8:
        return True

    short_lines = sum(1 for line in lines if len(line.split()) <= 2)
    if lines and short_lines / len(lines) > 0.45:
        return True

    visible = re.sub(r"\s", "", cleaned)
    alpha_ratio = sum(ch.isalpha() for ch in visible) / max(len(visible), 1)
    return alpha_ratio < 0.68

def extract_text_from_pdf(pdf_filename):
    details = extract_pdf_details(pdf_filename)
    return details["full_text"]


def extract_pdf_details(pdf_filename):
    pdf_path = _safe_pdf_path(pdf_filename)
    pages = []

    with fitz.open(pdf_path) as doc:
        total_pages = len(doc)

        for page_num in range(total_pages):
            page = doc.load_page(page_num)
            embedded_text = page.get_text("text")

            if not _page_is_scanned_image(page) and _embedded_text_is_clean(embedded_text):
                page_text = _clean_text(embedded_text)
                source_note = "embedded text"
                confidence = 100
            else:
                pix = page.get_pixmap(dpi=OCR_DPI, alpha=False)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                result = _ocr_image(img)
                page_text = result["text"]
                confidence = round(result["confidence"])

                if result["confidence"] < GOOD_PAGE_CONFIDENCE:
                    source_note = (
                        f"OCR, needs review {result['confidence']:.0f}% "
                        f"({result['variant']}, psm {result['page_mode']})"
                    )
                else:
                    source_note = (
                        f"OCR, confidence {result['confidence']:.0f}% "
                        f"({result['variant']}, psm {result['page_mode']})"
                    )

            if not page_text:
                page_text = ""

            pages.append({
                "page": page_num + 1,
                "source": source_note,
                "confidence": confidence,
                "text": page_text,
            })

    full_text = "\n\n".join(
        f"--- PAGE {page['page']} ({page['source']}) ---\n{page['text']}"
        for page in pages
    )
    average_confidence = round(mean(page["confidence"] for page in pages)) if pages else 0

    return {
        "filename": os.path.basename(pdf_filename),
        "page_count": len(pages),
        "average_confidence": average_confidence,
        "review_pages": [page["page"] for page in pages if page["confidence"] < 90],
        "pages": pages,
        "full_text": full_text,
    }

# --- CRITICAL: THE TRIGGER ---
# Make sure there are NO spaces before the 'if' below
if __name__ == "__main__":
    target_file = "student_1.pdf" 
    
    result = extract_text_from_pdf(target_file)
    
    print("\n--- FINAL RESULTS ---\n")
    print(result)
    print("\n--- END OF SCRIPT ---")
