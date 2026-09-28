import struct
import os
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ImageInfo:
    filename: str = ""
    format: str = "?"
    width: int = 0
    height: int = 0
    dpi_x: float = 0.0
    dpi_y: float = 0.0
    bit_depth: int = 0
    color_type: str = ""
    compression: str = "нет"
    colors: Optional[int] = None
    extra: dict = field(default_factory=dict)
    status: str = "OK"
    error: str = ""


def _read(f, n):
    data = f.read(n)
    if len(data) < n:
        raise EOFError(f"нужно {n}, получено {len(data)}")
    return data


def _u16be(b, o=0): return struct.unpack_from(">H", b, o)[0]
def _u32be(b, o=0): return struct.unpack_from(">I", b, o)[0]
def _u16le(b, o=0): return struct.unpack_from("<H", b, o)[0]
def _u32le(b, o=0): return struct.unpack_from("<I", b, o)[0]


BMP_COMPRESSION = {
    0: "BI_RGB (без сжатия)",
    1: "BI_RLE8",
    2: "BI_RLE4",
    3: "BI_BITFIELDS",
    4: "BI_JPEG",
    5: "BI_PNG",
}


def parse_bmp(f, info):
    f.seek(0)
    header = _read(f, 14)
    if header[:2] != b"BM":
        raise ValueError("нет сигнатуры BM")
    file_size = _u32le(header, 2)
    data_offset = _u32le(header, 10)
    real_size = os.fstat(f.fileno()).st_size
    if file_size and file_size > real_size:
        info.status = "Повреждён"
        info.error = f"в заголовке {file_size} Б, в файле {real_size} Б"

    dib_size = _u32le(_read(f, 4), 0)
    if dib_size < 12:
        raise ValueError("неверный размер DIB-заголовка")
    dib = _read(f, dib_size - 4)

    if dib_size >= 40:
        width = struct.unpack_from("<i", dib, 0)[0]
        height = struct.unpack_from("<i", dib, 4)[0]
        bpp = _u16le(dib, 10)
        compr = _u32le(dib, 12)
        xppm = struct.unpack_from("<i", dib, 20)[0]
        yppm = struct.unpack_from("<i", dib, 24)[0]
        clr_used = _u32le(dib, 28)
    else:
        width = _u16le(dib, 0)
        height = _u16le(dib, 2)
        bpp = _u16le(dib, 6)
        compr, xppm, yppm, clr_used = 0, 0, 0, 0

    info.format = "BMP"
    info.width = abs(width)
    info.height = abs(height)
    info.bit_depth = bpp
    info.compression = BMP_COMPRESSION.get(compr, f"неизвестное ({compr})")
    info.dpi_x = xppm * 0.0254 if xppm else 0
    info.dpi_y = yppm * 0.0254 if yppm else 0

    if bpp <= 8:
        info.color_type = "палитра"
        n = clr_used or (1 << bpp)
        info.colors = n
        info.extra["размер палитры"] = f"{n} цветов (BGRA, {n*4} Б)"
        if 14 + dib_size + n * 4 > data_offset:
            info.status = "Повреждён"
            info.error = (info.error + " | палитра выходит за смещение данных").strip(" |")
    else:
        info.color_type = {16: "rgb16", 24: "rgb", 32: "argb"}.get(bpp, f"{bpp} бит/пиксель")

    info.extra["смещение данных"] = f"{data_offset} Б"


PNG_COLOR_TYPE = {
    0: "оттенки серого",
    2: "rgb",
    3: "палитра",
    4: "оттенки серого + альфа",
    6: "rgba",
}
PNG_FILTER = {0: "нет", 1: "Sub", 2: "Up", 3: "Average", 4: "Paeth"}


def parse_png(f, info):
    f.seek(0)
    if _read(f, 8) != b"\x89PNG\r\n\x1a\n":
        raise ValueError("нет сигнатуры PNG")

    file_size = os.fstat(f.fileno()).st_size
    found_iend = False
    found_ihdr = False

    while True:
        hdr = f.read(8)
        if len(hdr) < 8:
            break
        length = _u32be(hdr, 0)
        ctype = hdr[4:8]

        if length > 0x7FFFFFFF:
            info.status = "Повреждён"
            info.error = "некорректная длина чанка"
            return

        if ctype == b"IHDR":
            data = _read(f, 13)
            info.format = "PNG"
            info.width = _u32be(data, 0)
            info.height = _u32be(data, 4)
            bit_depth = data[8]
            color_type = data[9]
            compr = data[10]
            filter_m = data[11]
            interlace = data[12]
            info.bit_depth = bit_depth
            info.color_type = PNG_COLOR_TYPE.get(color_type, f"тип {color_type}")
            info.compression = {0: "deflate (zlib)"}.get(compr, f"неизвестное ({compr})")
            info.extra["фильтрация"] = PNG_FILTER.get(filter_m, "?")
            info.extra["чересстрочность"] = "Adam7" if interlace else "нет"
            found_ihdr = True
            f.seek(4, 1)
        elif ctype == b"pHYs":
            data = _read(f, min(length, 9))
            if len(data) >= 9:
                xppu = _u32be(data, 0)
                yppu = _u32be(data, 4)
                unit = data[8]
                if unit == 1:
                    info.dpi_x = xppu * 0.0254
                    info.dpi_y = yppu * 0.0254
            f.seek(4 + length - min(length, 9), 1)
        elif ctype == b"PLTE":
            info.colors = length // 3
            info.extra["цветов в палитре"] = info.colors
            f.seek(length + 4, 1)
        elif ctype == b"IEND":
            found_iend = True
            f.seek(length + 4, 1)
            break
        else:
            f.seek(length + 4, 1)

        if f.tell() > file_size:
            info.status = "Повреждён"
            info.error = "чанк выходит за границы файла"
            return

    if not found_ihdr:
        info.status = "Повреждён"
        info.error = (info.error + " | нет чанка IHDR").strip(" |")
    if not found_iend:
        info.status = "Повреждён"
        info.error = (info.error + " | нет чанка IEND").strip(" |")


JPEG_MARKERS = {
    0xC0: "SOF0 (baseline)",
    0xC1: "SOF1",
    0xC2: "SOF2 (progressive)",
    0xC3: "SOF3",
    0xC5: "SOF5",
    0xC6: "SOF6",
    0xC7: "SOF7",
    0xC9: "SOF9",
    0xCA: "SOF10",
    0xCB: "SOF11",
    0xCD: "SOF13",
    0xCE: "SOF14",
    0xCF: "SOF15",
}


def parse_jpg(f, info):
    f.seek(0)
    if _read(f, 2) != b"\xff\xd8":
        raise ValueError("нет маркера SOI")
    info.format = "JPEG"
    file_size = os.fstat(f.fileno()).st_size
    found_sof = False
    found_eoi = False

    while True:
        b = f.read(1)
        while b and b != b"\xff":
            b = f.read(1)
        if not b:
            break
        marker = f.read(1)
        while marker == b"\xff":
            marker = f.read(1)
        if not marker:
            break
        m = marker[0]

        if m == 0xD9:
            found_eoi = True
            break

        if m == 0xDA:
            seg_len_b = f.read(2)
            if len(seg_len_b) < 2:
                break
            seg_len = _u16be(seg_len_b, 0) - 2
            if seg_len < 0:
                break
            f.seek(seg_len, 1)
            while True:
                chunk = f.read(4096)
                if not chunk:
                    break
                i = 0
                while True:
                    j = chunk.find(b"\xff", i)
                    if j < 0 or j == len(chunk) - 1:
                        break
                    nxt = chunk[j + 1]
                    if nxt == 0xD9:
                        found_eoi = True
                        break
                    if nxt == 0x00 or 0xD0 <= nxt <= 0xD7:
                        i = j + 2
                        continue
                    break
                if found_eoi:
                    break
            break

        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
            continue

        seg_len_b = f.read(2)
        if len(seg_len_b) < 2:
            break
        seg_len = _u16be(seg_len_b, 0) - 2
        if seg_len < 0:
            info.status = "Повреждён"
            info.error = "отрицательная длина сегмента"
            return

        if m in JPEG_MARKERS:
            seg = _read(f, seg_len)
            precision = seg[0]
            h = _u16be(seg, 1)
            w = _u16be(seg, 3)
            ncomp = seg[5]
            info.width = w
            info.height = h
            info.bit_depth = precision
            info.color_type = {1: "оттенки серого", 3: "ycbcr", 4: "cmyk"}.get(
                ncomp, f"{ncomp} компонент")
            info.compression = JPEG_MARKERS[m]
            found_sof = True
        elif m == 0xDB:
            seg = _read(f, seg_len)
            pqtq = seg[0]
            precision_q = pqtq >> 4
            tq = pqtq & 0x0F
            if precision_q == 0:
                q = seg[1:65]
                info.extra["матрица квантования (первые 8)"] = list(q[:8])
            else:
                q = struct.unpack_from(">64H", seg, 1)
                info.extra["матрица квантования (первые 8)"] = list(q[:8])
            info.extra["номер таблицы квантования"] = tq
        elif m == 0xE0:
            seg = _read(f, seg_len)
            if seg[:5] == b"JFIF\x00" and len(seg) >= 14:
                units = seg[7]
                xd = _u16be(seg, 8)
                yd = _u16be(seg, 10)
                if units == 1:
                    info.dpi_x, info.dpi_y = xd, yd
                elif units == 2:
                    info.dpi_x, info.dpi_y = xd * 2.54, yd * 2.54
        else:
            f.seek(seg_len, 1)

    if not found_sof:
        info.status = "Повреждён"
        info.error = (info.error + " | нет сегмента SOF").strip(" |")
    if not found_eoi:
        info.status = "Повреждён"
        info.error = (info.error + " | нет маркера EOI (FF D9)").strip(" |")


def parse_gif(f, info):
    f.seek(0)
    sig = _read(f, 6)
    if sig not in (b"GIF87a", b"GIF89a"):
        raise ValueError("нет сигнатуры GIF")
    info.format = "GIF"
    lsd = _read(f, 7)
    info.width = _u16le(lsd, 0)
    info.height = _u16le(lsd, 2)
    packed = lsd[4]
    gct_flag = (packed >> 7) & 1
    color_res = ((packed >> 4) & 0x07) + 1
    gct_size = 1 << ((packed & 0x07) + 1)
    info.bit_depth = color_res
    info.color_type = "палитра"
    info.compression = "LZW"
    if gct_flag:
        info.colors = gct_size
        info.extra["глобальная палитра"] = f"{gct_size} цветов"
        f.seek(gct_size * 3, 1)

    file_size = os.fstat(f.fileno()).st_size
    if file_size < 13:
        info.status = "Повреждён"
        info.error = "файл меньше минимального GIF"
        return
    f.seek(file_size - 1)
    if f.read(1) != b"\x3B":
        info.status = "Повреждён"
        info.error = "нет трейлера 0x3B"


TIFF_COMPRESSION = {
    1: "нет",
    2: "CCITT RLE",
    3: "CCITT G3",
    4: "CCITT G4",
    5: "LZW",
    6: "JPEG (старый)",
    7: "JPEG",
    8: "Deflate",
    32773: "PackBits",
}
TIFF_TYPE_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}


def _tiff_read_values(f, ftype, count, value_field, endian):
    fmt_map = {1: "B", 3: "H", 4: "I", 6: "b", 8: "h", 9: "i", 11: "f", 12: "d"}
    size = TIFF_TYPE_SIZE.get(ftype, 1) * count
    if size <= 4:
        data = value_field
    else:
        offset = struct.unpack(endian + "I", value_field)[0]
        cur = f.tell()
        f.seek(offset)
        data = f.read(size)
        f.seek(cur)
    if ftype == 2:
        return [data.split(b"\x00", 1)[0].decode("latin-1", "replace")]
    fmt = fmt_map.get(ftype)
    if not fmt:
        return []
    try:
        return list(struct.unpack(endian + fmt * count, data[:struct.calcsize(fmt) * count]))
    except struct.error:
        return []


def parse_tif(f, info):
    f.seek(0)
    head = _read(f, 8)
    if head[:2] == b"II":
        endian = "<"
    elif head[:2] == b"MM":
        endian = ">"
    else:
        raise ValueError("нет сигнатуры TIFF")
    magic = struct.unpack(endian + "H", head[2:4])[0]
    if magic != 42:
        raise ValueError("нет TIFF-магии 42")
    ifd_offset = struct.unpack(endian + "I", head[4:8])[0]

    file_size = os.fstat(f.fileno()).st_size
    if ifd_offset >= file_size or ifd_offset < 8:
        info.status = "Повреждён"
        info.error = "смещение IFD за пределами файла"
        return

    info.format = "TIFF"
    info.extra["порядок байт"] = "II (little-endian)" if endian == "<" else "MM (big-endian)"

    f.seek(ifd_offset)
    n_entries_b = f.read(2)
    if len(n_entries_b) < 2:
        info.status = "Повреждён"
        info.error = "нет записей IFD"
        return
    n_entries = struct.unpack(endian + "H", n_entries_b)[0]

    if n_entries > 4096:
        info.status = "Повреждён"
        info.error = "слишком много записей IFD"
        return

    bps = None
    xres = None
    yres = None
    res_unit = 2
    samples = 1

    for _ in range(n_entries):
        entry = f.read(12)
        if len(entry) < 12:
            info.status = "Повреждён"
            info.error = "обрыв IFD"
            return
        tag = struct.unpack(endian + "H", entry[0:2])[0]
        ftype = struct.unpack(endian + "H", entry[2:4])[0]
        count = struct.unpack(endian + "I", entry[4:8])[0]
        value_field = entry[8:12]

        if count > 100000:
            continue

        try:
            vals = _tiff_read_values(f, ftype, count, value_field, endian)
        except Exception:
            continue
        if not vals:
            continue

        if tag == 256:
            info.width = int(vals[0])
        elif tag == 257:
            info.height = int(vals[0])
        elif tag == 258:
            bps = int(vals[0]) if vals else None
        elif tag == 259:
            compr = int(vals[0])
            info.compression = TIFF_COMPRESSION.get(compr, f"неизвестное ({compr})")
        elif tag == 262:
            info.extra["фотометрическая интерпретация"] = int(vals[0])
        elif tag == 277:
            samples = int(vals[0])
        elif tag == 282:
            if ftype in (5, 10) and len(vals) >= 2:
                xres = vals[0] / vals[1] if vals[1] else 0
            else:
                xres = float(vals[0])
        elif tag == 283:
            if ftype in (5, 10) and len(vals) >= 2:
                yres = vals[0] / vals[1] if vals[1] else 0
            else:
                yres = float(vals[0])
        elif tag == 296:
            res_unit = int(vals[0])
        elif tag == 305:
            info.extra["программа"] = vals[0] if vals else ""

    if bps is not None:
        info.bit_depth = bps

    if samples == 1:
        info.color_type = "оттенки серого"
    elif samples == 3:
        info.color_type = "rgb"
    elif samples == 4:
        info.color_type = "cmyk"
    else:
        info.color_type = f"{samples} компонент"

    if xres and res_unit == 2:
        info.dpi_x = xres
    elif xres and res_unit == 3:
        info.dpi_x = xres * 2.54
    if yres and res_unit == 2:
        info.dpi_y = yres
    elif yres and res_unit == 3:
        info.dpi_y = yres * 2.54

    if info.width == 0 or info.height == 0:
        info.status = "Повреждён"
        info.error = (info.error + " | нет размеров изображения").strip(" |")


PCX_ENCODING = {0: "нет", 1: "RLE"}


def parse_pcx(f, info):
    f.seek(0)
    hdr = _read(f, 128)
    if hdr[0] != 0x0A:
        raise ValueError("нет PCX-магии 0x0A")

    version = hdr[1]
    encoding = hdr[2]
    bpp = hdr[3]
    xmin = _u16le(hdr, 4)
    ymin = _u16le(hdr, 6)
    xmax = _u16le(hdr, 8)
    ymax = _u16le(hdr, 10)
    hdpi = _u16le(hdr, 12)
    vdpi = _u16le(hdr, 14)
    nplanes = hdr[65]
    bytes_per_line = _u16le(hdr, 66)
    palette_info = _u16le(hdr, 68)

    info.format = "PCX"
    info.width = xmax - xmin + 1
    info.height = ymax - ymin + 1
    info.bit_depth = bpp
    info.dpi_x = hdpi
    info.dpi_y = vdpi
    info.compression = PCX_ENCODING.get(encoding, f"неизвестное ({encoding})")
    info.extra["версия"] = version
    info.extra["плоскостей"] = nplanes
    info.extra["байт в строке"] = bytes_per_line

    if nplanes == 1 and bpp == 8:
        info.color_type = "палитра"
        if version == 5:
            info.colors = 256
            info.extra["палитра"] = "256 цветов (VGA)"
        elif palette_info == 2:
            info.colors = 16
            info.extra["палитра"] = "16 цветов (CGA)"
        else:
            info.colors = 16
    elif nplanes == 3 and bpp == 8:
        info.color_type = "rgb"
    elif nplanes == 4 and bpp == 1:
        info.color_type = "палитра"
        info.colors = 16
    elif nplanes == 1 and bpp == 1:
        info.color_type = "монохром"
        info.colors = 2
    else:
        info.color_type = f"{nplanes} плоскостей x {bpp} бит"

    file_size = os.fstat(f.fileno()).st_size
    if file_size < 128:
        info.status = "Повреждён"
        info.error = "файл меньше минимального PCX"
        return

    if version == 5 and nplanes == 1 and bpp == 8:
        f.seek(file_size - 769)
        if f.read(1) != b"\x0C":
            info.status = "Повреждён"
            info.error = "нет маркера 256-цветной палитры 0x0C"


def parse_file(path):
    info = ImageInfo(filename=os.path.basename(path))
    try:
        with open(path, "rb") as f:
            head = f.read(16)
            if len(head) < 4:
                info.status = "Повреждён"
                info.error = "файл слишком мал"
                return info

            if head[:2] == b"BM":
                parse_bmp(f, info)
            elif head[:8] == b"\x89PNG\r\n\x1a\n":
                parse_png(f, info)
            elif head[:2] == b"\xff\xd8":
                parse_jpg(f, info)
            elif head[:6] in (b"GIF87a", b"GIF89a"):
                parse_gif(f, info)
            elif head[:2] in (b"II", b"MM") and len(head) >= 4:
                magic = struct.unpack(("<" if head[:2] == b"II" else ">") + "H", head[2:4])[0]
                if magic == 42:
                    parse_tif(f, info)
                else:
                    info.status = "Не изображение"
                    info.error = "неизвестный формат"
            elif head[0] == 0x0A:
                parse_pcx(f, info)
            else:
                info.status = "Не изображение"
                info.error = "неизвестный формат"
    except EOFError as e:
        info.status = "Повреждён"
        info.error = f"неожиданный конец файла: {e}"
    except ValueError as e:
        info.status = "Повреждён"
        info.error = str(e)
    except Exception as e:
        info.status = "Повреждён"
        info.error = f"{type(e).__name__}: {e}"
    return info