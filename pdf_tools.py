"""Konverter PDF lokal (Python murni + dukungan opsional Pillow).

Fitur:
- Gambar (JPG/PNG/WEBP/BMP/GIF) -> PDF multi-halaman (ukuran A4/F4/Letter/Fit,
  orientasi Otomatis/Potret/Lanskap, margin Tanpa/Kecil/Sedang).
- Teks / Markdown / Kode sumber -> PDF rapi dengan word-wrap dan nomor halaman.
- Cache in-memory untuk pratinjau langsung (iframe PDF) dan unduhan/simpan ke Downloads.

Tanpa dependensi wajib: JPG & PNG diproses langsung memakai stdlib Python (struct + zlib).
Jika Pillow (PIL) terpasang, format tambahan (WEBP/BMP/GIF/EXIF rotasi) otomatis aktif.
"""
import io
import os
import re
import secrets
import struct
import threading
import time
import zlib

try:
    from PIL import Image, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# Ukuran halaman dalam PDF points (1 pt = 1/72 inci)
PAGE_SIZES = {
    "a4": (595.28, 841.89),
    "letter": (612.0, 792.0),
    "f4": (609.45, 935.43),  # Folio Indonesia 215 x 330 mm
}

MARGINS = {
    "none": 0.0,
    "small": 20.0,
    "medium": 40.0,
}

# Cache PDF sementara di memori (maks 10 file terbaru)
_CACHE_LOCK = threading.Lock()
_PDF_CACHE = {}
_CACHE_ORDER = []
_CACHE_MAX = 10


def cache_put(pdf_bytes: bytes, filename: str, pages: int) -> dict:
    fid = secrets.token_hex(8)
    safe = sanitize_filename(filename)
    entry = {
        "id": fid,
        "filename": safe,
        "bytes": pdf_bytes,
        "size": len(pdf_bytes),
        "pages": pages,
        "created": time.time(),
    }
    with _CACHE_LOCK:
        _PDF_CACHE[fid] = entry
        _CACHE_ORDER.append(fid)
        while len(_CACHE_ORDER) > _CACHE_MAX:
            old = _CACHE_ORDER.pop(0)
            _PDF_CACHE.pop(old, None)
    return entry


def cache_get(fid: str):
    with _CACHE_LOCK:
        return _PDF_CACHE.get(fid)


_WIN_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitize_filename(name: str, default: str = "dokumen-upi.pdf") -> str:
    name = os.path.basename((name or "").strip())
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name).strip(" .")
    if not name:
        name = default
    stem, _ = os.path.splitext(name)
    base_stem = stem.split(".", 1)[0].strip().upper()
    if base_stem in _WIN_RESERVED_NAMES:
        name = "file_" + name
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
    return name


def save_to_downloads(pdf_bytes: bytes, filename: str) -> str:
    """Simpan PDF langsung ke folder Downloads user dengan nama unik."""
    dl_dir = os.path.join(os.path.expanduser("~"), "Downloads")
    os.makedirs(dl_dir, exist_ok=True)
    safe = sanitize_filename(filename)
    stem, ext = os.path.splitext(safe)
    path = os.path.join(dl_dir, safe)
    idx = 1
    while os.path.exists(path) and idx < 10000:
        path = os.path.join(dl_dir, f"{stem} ({idx}){ext}")
        idx += 1
    with open(path, "wb") as f:
        f.write(pdf_bytes)
    return path


# ------------------------------------------------------------------
# Low-level PDF 1.4 writer (stdlib murni)
# ------------------------------------------------------------------

def _build_pdf(objects: list) -> bytes:
    """Susun byte PDF 1.4 valid dari list body objek (indeks 0 -> obj 1)."""
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{i} 0 obj\n".encode("ascii"))
        out.extend(body)
        if not body.endswith(b"\n"):
            out.extend(b"\n")
        out.extend(b"endobj\n")

    xref_pos = len(out)
    n = len(objects) + 1
    out.extend(f"xref\n0 {n}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {n} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


# ------------------------------------------------------------------
# Image decoders (Pillow opsional + pure-Python fallback JPG & PNG)
# ------------------------------------------------------------------

def _parse_jpeg_info(data: bytes):
    """Ekstrak (width, height, components) dari header SOF JPEG."""
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        raise ValueError("Bukan file JPEG yang valid")
    i = 2
    n = len(data)
    sof_markers = {
        0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
        0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
    }
    while i < n:
        if data[i] != 0xFF:
            i += 1
            continue
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = data[i]
        i += 1
        if marker in (0xD8, 0x01) or (0xD0 <= marker <= 0xD7):
            continue
        if marker in (0xD9, 0xDA):
            break
        if i + 2 > n:
            break
        seg_len = struct.unpack(">H", data[i:i + 2])[0]
        if seg_len < 2 or i + seg_len > n:
            break
        if marker in sof_markers and seg_len >= 8:
            h, w, comps = struct.unpack(">HHB", data[i + 3:i + 8])
            if w <= 0 or h <= 0:
                raise ValueError("Dimensi JPEG tidak valid")
            return w, h, comps
        i += seg_len
    raise ValueError("Dimensi JPEG tidak ditemukan")


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _decode_png_pure(data: bytes) -> dict:
    """Decode PNG 8-bit non-interlaced memakai stdlib Python (zlib + struct)."""
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Bukan file PNG yang valid")
    try:
        i = 8
        n = len(data)
        w = h = bit_depth = color_type = interlace = 0
        idat = bytearray()
        palette = None
        trns = None
        while i + 8 <= n:
            clen, ctype = struct.unpack(">I4s", data[i:i + 8])
            i += 8
            if clen > n - i:
                raise ValueError("Chunk PNG terpotong atau korup")
            cdata = data[i:i + clen]
            i += clen + 4  # lewati CRC
            if ctype == b"IHDR":
                if len(cdata) < 13:
                    raise ValueError("Header IHDR PNG terpotong atau korup")
                w, h, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", cdata[:13])
            elif ctype == b"PLTE":
                palette = cdata
            elif ctype == b"tRNS":
                trns = cdata
            elif ctype == b"IDAT":
                idat.extend(cdata)
            elif ctype == b"IEND":
                break

        if w <= 0 or h <= 0 or (w * h) > 50_000_000:
            raise ValueError("Header PNG tidak valid")
        if interlace != 0 or bit_depth != 8 or color_type not in (0, 2, 3, 4, 6):
            raise ValueError("PNG interlaced/16-bit membutuhkan library Pillow (pip install pillow)")
        if not idat:
            raise ValueError("Data gambar PNG kosong atau terpotong")

        raw = zlib.decompress(bytes(idat))
        bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
        stride = w * bpp
        expected_len = h * (1 + stride)
        if len(raw) < expected_len:
            raise ValueError("Data piksel PNG terpotong atau korup")

        prev = bytearray(stride)
        out_rgb = bytearray()
        pos = 0
        for _ in range(h):
            ftype = raw[pos]
            pos += 1
            row = bytearray(raw[pos:pos + stride])
            pos += stride
            if ftype == 1:  # Sub
                for x in range(bpp, stride):
                    row[x] = (row[x] + row[x - bpp]) & 0xFF
            elif ftype == 2:  # Up
                for x in range(stride):
                    row[x] = (row[x] + prev[x]) & 0xFF
            elif ftype == 3:  # Average
                for x in range(stride):
                    left = row[x - bpp] if x >= bpp else 0
                    row[x] = (row[x] + ((left + prev[x]) >> 1)) & 0xFF
            elif ftype == 4:  # Paeth
                for x in range(stride):
                    left = row[x - bpp] if x >= bpp else 0
                    up = prev[x]
                    up_left = prev[x - bpp] if x >= bpp else 0
                    row[x] = (row[x] + _paeth(left, up, up_left)) & 0xFF
            elif ftype != 0:
                raise ValueError(f"Filter PNG tidak dikenal: {ftype}")

            if color_type == 2:  # RGB
                out_rgb.extend(row)
            elif color_type == 0:  # Grayscale -> RGB
                for v in row:
                    out_rgb.extend((v, v, v))
            elif color_type == 4:  # Gray+Alpha -> composite putih
                for x in range(0, stride, 2):
                    g, a = row[x], row[x + 1]
                    v = (g * a + 255 * (255 - a) + 127) // 255
                    out_rgb.extend((v, v, v))
            elif color_type == 6:  # RGBA -> composite putih
                for x in range(0, stride, 4):
                    r, g, b, a = row[x], row[x + 1], row[x + 2], row[x + 3]
                    if a == 255:
                        out_rgb.extend((r, g, b))
                    elif a == 0:
                        out_rgb.extend((255, 255, 255))
                    else:
                        inv = 255 - a
                        out_rgb.extend((
                            (r * a + 255 * inv + 127) // 255,
                            (g * a + 255 * inv + 127) // 255,
                            (b * a + 255 * inv + 127) // 255,
                        ))
            elif color_type == 3:  # Indexed palette
                if not palette:
                    raise ValueError("PNG palet tanpa PLTE")
                plen = len(palette)
                for idx in row:
                    po = idx * 3
                    if po + 2 >= plen:
                        raise ValueError("Indeks palet PNG di luar batas")
                    r, g, b = palette[po], palette[po + 1], palette[po + 2]
                    if trns and idx < len(trns):
                        a = trns[idx]
                        inv = 255 - a
                        r = (r * a + 255 * inv + 127) // 255
                        g = (g * a + 255 * inv + 127) // 255
                        b = (b * a + 255 * inv + 127) // 255
                    out_rgb.extend((r, g, b))
            prev = row

        return {
            "w": w,
            "h": h,
            "data": zlib.compress(bytes(out_rgb), 6),
            "filter": "/FlateDecode",
            "cs": "/DeviceRGB",
            "bpc": 8,
        }
    except ValueError:
        raise
    except (struct.error, zlib.error, IndexError) as exc:
        raise ValueError(f"File PNG rusak atau terpotong: {exc}") from exc


def _decode_image(raw: bytes, filename: str = "") -> dict:
    """Konversi bytes gambar menjadi stream siap tanam di PDF XObject."""
    if not raw:
        raise ValueError(f"File kosong: {filename}")

    if HAS_PIL:
        im = Image.open(io.BytesIO(raw))
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            bg = Image.new("RGB", im.size, (255, 255, 255))
            rgba = im.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[3])
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=92, optimize=True)
        return {
            "w": im.width,
            "h": im.height,
            "data": buf.getvalue(),
            "filter": "/DCTDecode",
            "cs": "/DeviceRGB",
            "bpc": 8,
        }

    # Pure-Python fallback (tanpa Pillow)
    if raw[:2] == b"\xff\xd8":
        w, h, comps = _parse_jpeg_info(raw)
        cs = {1: "/DeviceGray", 3: "/DeviceRGB", 4: "/DeviceCMYK"}.get(comps, "/DeviceRGB")
        info = {
            "w": w, "h": h, "data": raw,
            "filter": "/DCTDecode", "cs": cs, "bpc": 8,
        }
        if cs == "/DeviceCMYK":
            # JPEG CMYK (Adobe) tersimpan terbalik; /Decode mencegah warna negatif
            info["decode"] = "[1 0 1 0 1 0 1 0]"
        return info
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return _decode_png_pure(raw)

    raise ValueError(
        f"Format '{os.path.basename(filename)}' butuh Pillow (pip install pillow). "
        "Tanpa Pillow, format yang didukung langsung adalah JPG dan PNG."
    )


def images_to_pdf(
    items: list,
    page_size: str = "a4",
    orientation: str = "auto",
    margin: str = "small",
    cancel_check=None,
) -> tuple:
    """Ubah daftar gambar [{'name': ..., 'bytes': ...}] -> (pdf_bytes, page_count)."""
    if not items:
        raise ValueError("Pilih minimal 1 gambar untuk dikonversi.")

    decoded = []
    for it in items:
        if cancel_check is not None and cancel_check():
            raise InterruptedError("Dibatalkan")
        decoded.append(_decode_image(it["bytes"], it.get("name", "")))
    size_key = (page_size or "a4").strip().lower()
    orient = (orientation or "auto").strip().lower()
    m_pt = MARGINS.get((margin or "small").strip().lower(), 20.0)

    # Objek 1: Catalog, Objek 2: Pages
    # Tiap halaman i (0..k-1) memakai 3 objek: Page, Content, Image XObject
    objects = [b"", b""]
    page_refs = []

    for img in decoded:
        if cancel_check is not None and cancel_check():
            raise InterruptedError("Dibatalkan")
        iw, ih = float(img["w"]), float(img["h"])
        if size_key == "fit":
            # Sesuai proporsi gambar (maks lebar 595 pt agar nyaman dibaca)
            scale = min(1.0, 595.28 / max(iw, 1.0))
            pw = iw * scale + 2 * m_pt
            ph = ih * scale + 2 * m_pt
        else:
            bw, bh = PAGE_SIZES.get(size_key, PAGE_SIZES["a4"])
            if orient == "landscape" or (orient == "auto" and iw > ih):
                pw, ph = max(bw, bh), min(bw, bh)
            else:
                pw, ph = min(bw, bh), max(bw, bh)

        avail_w = max(10.0, pw - 2 * m_pt)
        avail_h = max(10.0, ph - 2 * m_pt)
        scale = min(avail_w / max(iw, 1.0), avail_h / max(ih, 1.0))
        dw = iw * scale
        dh = ih * scale
        dx = (pw - dw) / 2.0
        dy = (ph - dh) / 2.0

        page_id = len(objects) + 1
        content_id = page_id + 1
        img_id = page_id + 2
        page_refs.append(f"{page_id} 0 R")

        stream_cmd = f"q\n{dw:.2f} 0 0 {dh:.2f} {dx:.2f} {dy:.2f} cm\n/Im0 Do\nQ\n".encode("ascii")
        page_obj = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {pw:.2f} {ph:.2f}] "
            f"/Resources << /XObject << /Im0 {img_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        content_obj = (
            f"<< /Length {len(stream_cmd)} >>\nstream\n".encode("ascii")
            + stream_cmd
            + b"endstream"
        )
        img_data = img["data"]
        decode_part = f" /Decode {img['decode']}" if img.get("decode") else ""
        img_obj = (
            f"<< /Type /XObject /Subtype /Image /Width {img['w']} /Height {img['h']} "
            f"/ColorSpace {img['cs']}{decode_part} /BitsPerComponent {img['bpc']} "
            f"/Filter {img['filter']} /Length {len(img_data)} >>\nstream\n".encode("ascii")
            + img_data
            + b"\nendstream"
        )
        objects.extend([page_obj, content_obj, img_obj])

    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(page_refs)}] /Count {len(page_refs)} >>".encode("ascii")
    return _build_pdf(objects), len(page_refs)


# ------------------------------------------------------------------
# Text / Code -> PDF (stdlib murni)
# ------------------------------------------------------------------

_UNICODE_MAP = {
    "\u2014": "--", "\u2013": "-", "\u2018": "'", "\u2019": "'",
    "\u201c": '"', "\u201d": '"', "\u2022": "*", "\u00b7": "-",
    "\u2026": "...", "\u2264": "<=", "\u2265": ">=", "\u00d7": "x",
    "\u2192": "->", "\u2190": "<-", "\u00a0": " ", "\t": "    ",
}


def _transliterate_text(s: str) -> str:
    """Transliterasi simbol Unicode ke ASCII/WinAnsi sebelum word-wrap agar lebar baris akurat."""
    for k, v in _UNICODE_MAP.items():
        s = s.replace(k, v)
    return s


def _pdf_safe_text(s: str) -> str:
    s = _transliterate_text(s)
    out = []
    for ch in s:
        code = ord(ch)
        if 32 <= code <= 126 or 160 <= code <= 255:
            out.append(ch)
        else:
            out.append("?")
    escaped = "".join(out).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return escaped


def _wrap_line(line: str, max_chars: int) -> list:
    if not line:
        return [""]
    line = line.replace("\t", "    ")
    if len(line) <= max_chars:
        return [line]
    res = []
    cur = line
    while len(cur) > max_chars:
        cut = cur.rfind(" ", 0, max_chars + 1)
        if cut <= 0:
            cut = max_chars
            res.append(cur[:cut])
            cur = cur[cut:]
        else:
            res.append(cur[:cut])
            cur = cur[cut + 1:]
    if cur:
        res.append(cur)
    return res


def text_to_pdf(
    text: str,
    title: str = "",
    page_size: str = "a4",
    margin: str = "medium",
    font: str = "helvetica",
    font_size: int = 11,
) -> tuple:
    """Konversi teks/kode ke PDF multi-halaman dengan nomor halaman."""
    if not (text or "").strip():
        raise ValueError("Isi teks masih kosong.")

    pw, ph = PAGE_SIZES.get((page_size or "a4").strip().lower(), PAGE_SIZES["a4"])
    m_pt = max(24.0, MARGINS.get((margin or "medium").strip().lower(), 40.0))
    fs = max(8, min(int(font_size or 11), 24))
    font_key = (font or "helvetica").strip().lower()
    is_mono = font_key in ("courier", "mono", "monospace")
    is_times = font_key in ("times", "times-roman", "serif")
    if is_mono:
        pdf_font = "/Courier"
        bold_font = "/Courier-Bold"
        char_w = fs * 0.60
    elif is_times:
        pdf_font = "/Times-Roman"
        bold_font = "/Times-Bold"
        char_w = fs * 0.50
    else:
        pdf_font = "/Helvetica"
        bold_font = "/Helvetica-Bold"
        char_w = fs * 0.50

    max_chars = max(20, int((pw - 2 * m_pt) / char_w))
    leading = fs * 1.45

    lines = []
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        expanded = _transliterate_text(raw_line)
        lines.extend(_wrap_line(expanded, max_chars))

    # Wrap judul panjang (transliterasi dulu sebelum wrap) & paginasi judul agar tidak menabrak footer
    title_clean = (title or "").strip()
    title_fs = fs + 4
    title_leading = title_fs * 1.25
    title_char_w = title_fs * (0.60 if is_mono else 0.54)
    title_max_chars = max(12, int((pw - 2 * m_pt) / title_char_w))
    title_lines = []
    if title_clean:
        for tline in title_clean.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            t_exp = _transliterate_text(tline).strip()
            if t_exp:
                title_lines.extend(_wrap_line(t_exp, title_max_chars))

    footer_y = m_pt * 0.55
    min_y = max(m_pt, footer_y + 18.0)

    # Susun rencana halaman: setiap elemen adalah (chunk_title_lines, draw_rule, chunk_body_lines)
    page_specs = []
    b_idx = 0
    if title_lines:
        y_t0 = (ph - m_pt) - title_fs
        t_per_page = max(1, 1 + int((y_t0 - (min_y + 8.0)) // title_leading))
        t_idx = 0
        while t_idx < len(title_lines):
            chunk_t = title_lines[t_idx:t_idx + t_per_page]
            t_idx += len(chunk_t)
            is_last_title = (t_idx >= len(title_lines))
            if not is_last_title:
                page_specs.append((chunk_t, False, []))
            else:
                y_last_t = y_t0 - (len(chunk_t) - 1) * title_leading
                y_rule = y_last_t - 8.0
                y_body0 = y_rule - (fs + 10.0)
                if y_body0 >= min_y and b_idx < len(lines):
                    b_fit = 1 + int((y_body0 - min_y) // leading)
                    page_specs.append((chunk_t, True, lines[b_idx:b_idx + b_fit]))
                    b_idx += b_fit
                else:
                    page_specs.append((chunk_t, True, []))

    y_body_full0 = (ph - m_pt) - fs
    body_per_page = max(1, 1 + int((y_body_full0 - min_y) // leading))
    while b_idx < len(lines):
        page_specs.append(([], False, lines[b_idx:b_idx + body_per_page]))
        b_idx += body_per_page
    if not page_specs:
        page_specs.append(([], False, [""]))

    # Objek: 1=Catalog, 2=Pages, 3=FontRegular, 4=FontBold, lalu (Page, Content) per halaman
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",
        f"<< /Type /Font /Subtype /Type1 /BaseFont {pdf_font} /Encoding /WinAnsiEncoding >>".encode("ascii"),
        f"<< /Type /Font /Subtype /Type1 /BaseFont {bold_font} /Encoding /WinAnsiEncoding >>".encode("ascii"),
    ]
    page_refs = []
    total_pages = len(page_specs)

    for pno, (p_title, draw_rule, plines) in enumerate(page_specs, start=1):
        cmds = []
        y = ph - m_pt
        if p_title:
            y -= title_fs
            cmds.append(f"BT /F2 {title_fs} Tf {title_leading:.2f} TL {m_pt:.2f} {y:.2f} Td")
            for ti, tline in enumerate(p_title):
                tsafe = _pdf_safe_text(tline)
                if ti == 0:
                    cmds.append(f"({tsafe}) Tj")
                else:
                    cmds.append(f"T* ({tsafe}) Tj")
            cmds.append("ET")
            y -= (len(p_title) - 1) * title_leading
            if draw_rule:
                y -= 8.0
                cmds.append(f"0.85 0.88 0.92 RG 0.8 w {m_pt:.2f} {y:.2f} m {pw - m_pt:.2f} {y:.2f} l S")
                y -= (fs + 10.0)
        else:
            y -= fs

        if plines:
            cmds.append(f"BT /F1 {fs} Tf {leading:.2f} TL {m_pt:.2f} {y:.2f} Td")
            for li, line in enumerate(plines):
                safe = _pdf_safe_text(line)
                if li == 0:
                    cmds.append(f"({safe}) Tj")
                else:
                    cmds.append(f"T* ({safe}) Tj")
            cmds.append("ET")

        # Nomor halaman di bawah tengah
        foot = f"Halaman {pno} / {total_pages}"
        fx = (pw - len(foot) * 4.5) / 2.0
        cmds.append(f"0.45 0.50 0.56 rg BT /F1 9 Tf {fx:.2f} {footer_y:.2f} Td ({foot}) Tj ET 0 0 0 rg")

        stream_bytes = ("\n".join(cmds) + "\n").encode("latin-1", errors="replace")
        page_id = len(objects) + 1
        content_id = page_id + 1
        page_refs.append(f"{page_id} 0 R")

        page_obj = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {pw:.2f} {ph:.2f}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        content_obj = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        objects.extend([page_obj, content_obj])

    objects[1] = f"<< /Type /Pages /Kids [{' '.join(page_refs)}] /Count {total_pages} >>".encode("ascii")
    return _build_pdf(objects), total_pages
