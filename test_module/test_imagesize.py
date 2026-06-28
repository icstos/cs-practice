"""
从二进制文件头中检测图片的尺寸/DPI/色彩数/通道数。
支持格式: GIF, PNG, JPEG, JPEG2000, HEIF/AVIF, TIFF, BigTIFF, SVG, Netpbm, WebP, BMP.
"""

import io
import re
import struct
from decimal import Decimal
from os import PathLike as OsPathLike
from typing import BinaryIO, NamedTuple, Protocol, runtime_checkable
from urllib.parse import urlparse
from urllib.request import urlopen

# ---- DPI 转换相关单位常量 ----
_UNIT_DENSITY_MAP: dict[int, float] = {
    -3: 0.0000254,  # 千米
    -2: 0.000254,  # 百米
    -1: 0.00254,  # 十米
    0: 0.0254,  # 米
    1: 0.254,  # 十厘米
    2: 2.54,  # 厘米
    3: 25.4,  # 毫米
    4: 254.0,  # 0.1 毫米
    5: 2540.0,  # 0.01 毫米
    6: 25400.0,  # 微米
}

_UNIT_1M = 0  # 米
_UNIT_CM = 2  # 厘米

# HEIF/AVIF 品牌标识
_HEIF_BRANDS: set[bytes] = {
    b"avif",
    b"avis",
    b"heic",
    b"heix",
    b"hevc",
    b"hevx",
    b"mif1",
    b"msf1",
}

# JPEG 中非 SOF（Start of Frame）的标记字节
_JPEG_NO_SOF_MARKERS: set[int] = {0xC4, 0xC8, 0xCC}


@runtime_checkable
class ReadSeekBinary(Protocol):
    """支持读写和定位的二进制流协议。"""

    def read(self, size: int = -1) -> bytes: ...
    def seek(self, offset: int, whence: int = 0) -> int: ...
    def readline(self, size: int = -1) -> bytes: ...
    def close(self) -> None: ...


# 路径/文件输入的类型别名
PathInput = str | bytes | OsPathLike[str] | OsPathLike[bytes]
FileInput = PathInput | BinaryIO | ReadSeekBinary


class ImageInfo(NamedTuple):
    """图片元信息命名元组。"""

    width: int = -1  # 宽度（像素）
    height: int = -1  # 高度（像素）
    xdpi: int = -1  # 水平 DPI
    ydpi: int = -1  # 垂直 DPI
    colors: int = -1  # 色彩数
    channels: int = -1  # 通道数


# ---- 文件打开辅助函数 ----


def _open_file(filepath: FileInput) -> tuple[BinaryIO | ReadSeekBinary, bool]:
    """打开文件（路径/URL/类文件对象），返回 (句柄, 是否需要关闭)。"""
    if isinstance(filepath, (BinaryIO, ReadSeekBinary)):  # pyright: ignore[reportUnsafeOverlap]
        return filepath, False
    if isinstance(filepath, str | bytes):
        if isinstance(filepath, str):
            parsed = urlparse(filepath)
            if parsed.scheme in ("http", "https"):
                with urlopen(filepath) as response:
                    return io.BytesIO(response.read()), True
        return open(filepath, "rb"), True
    return open(filepath, "rb"), True


# ---- 单位转换辅助函数 ----


def _convert_to_dpi(density: int, unit: int) -> int:
    """将指定单位的密度值转换为标准 DPI。"""
    multiplier = _UNIT_DENSITY_MAP.get(unit)
    if multiplier is None:
        return density
    return int(density * multiplier + 0.5)


def _convert_to_px(value: str) -> float:
    """将 CSS 风格的长度字符串（如 '100px'、'2cm'）转换为 96 DPI 下的像素值。"""
    matched = re.match(r"(\d+(?:\.\d+)?)?([a-z]*)$", value)
    if not matched:
        raise ValueError(f"未知的长度值: {value}")

    length_str, unit = matched.groups()
    length = Decimal(length_str)

    match unit:
        case "":
            return float(length)
        case "cm":
            return float(length * Decimal("96") / Decimal("2.54"))
        case "mm":
            return float(length * Decimal("96") / Decimal("25.4"))
        case "in":
            return float(length * Decimal("96"))
        case "pc":
            return float(length * Decimal("96") / Decimal("6"))
        case "pt":
            return float(length * Decimal("96") / Decimal("72"))
        case "px":
            return float(length)
        case _:
            raise ValueError(f"未知的单位类型: {unit}")


# ---- JPEG 辅助函数 ----


def _read_jpeg_segment_header(fhandle: BinaryIO | ReadSeekBinary) -> tuple[int, int]:
    """读取 JPEG 段标记头，返回 (标记, 数据区大小)。"""
    marker_byte = fhandle.read(1)
    while marker_byte == b"\xff":
        marker_byte = fhandle.read(1)
    if not marker_byte:
        raise ValueError("JPEG 文件意外结束")
    marker = marker_byte[0]
    segment_size = struct.unpack(">H", fhandle.read(2))[0] - 2
    if segment_size < 0:
        raise ValueError("无效的 JPEG 段大小")
    return marker, segment_size


def _seek_to_jpeg_sof(fhandle: BinaryIO | ReadSeekBinary) -> tuple[int, int]:
    """定位到 JPEG 文件的 SOF（Start of Frame）标记处。"""
    block_size = 2
    marker = 0
    while not (0xC0 <= marker <= 0xCF and marker not in _JPEG_NO_SOF_MARKERS):
        fhandle.seek(block_size, 1)
        marker, block_size = _read_jpeg_segment_header(fhandle)
    return marker, block_size


# ---- HEIF/AVIF 辅助函数 ----


def _iter_iso_boxes(data: bytes, start: int, end: int):
    """遍历 ISO 盒子，生成 (偏移, 大小, 盒子类型, 头部大小) 元组。"""
    offset = start
    while offset + 8 <= end:
        size = struct.unpack(">L", data[offset : offset + 4])[0]
        box_type = data[offset + 4 : offset + 8]
        header_size = 8
        if size == 1:  # 64 位扩展大小
            if offset + 16 > end:
                return
            size = struct.unpack(">Q", data[offset + 8 : offset + 16])[0]
            header_size = 16
        elif size == 0:  # 延伸到文件末尾
            size = end - offset
        if size < header_size or offset + size > end:
            return
        yield offset, size, box_type, header_size
        offset += size


def _read_heif_metadata(fhandle: BinaryIO | ReadSeekBinary) -> tuple[int, int]:
    """从 HEIF/AVIF 元数据盒子中提取宽度和高度。"""
    fhandle.seek(0)
    data = fhandle.read()

    # 定位 'meta' 盒子
    meta_box = None
    for offset, size, box_type, header_size in _iter_iso_boxes(data, 0, len(data)):
        if box_type == b"meta":
            meta_box = (offset, size, header_size)
            break
    if meta_box is None:
        return -1, -1

    meta_offset, meta_size, meta_header = meta_box
    meta_start = meta_offset + meta_header + 4
    meta_end = meta_offset + meta_size

    primary_item_id = None
    properties: list[tuple[int, int, bytes, int]] = []
    associations: dict[int, list[int]] = {}
    item_types: dict[int, bytes] = {}
    item_extents: dict[int, list[tuple[int, int]]] = {}

    for offset, size, box_type, header_size in _iter_iso_boxes(
        data, meta_start, meta_end
    ):
        payload_start = offset + header_size
        payload_end = offset + size

        if box_type == b"pitm":  # 主条目盒子
            version = data[payload_start]
            if version == 0 and payload_start + 6 <= payload_end:
                primary_item_id = struct.unpack(
                    ">H", data[payload_start + 4 : payload_start + 6]
                )[0]
            elif version > 0 and payload_start + 8 <= payload_end:
                primary_item_id = struct.unpack(
                    ">L", data[payload_start + 4 : payload_start + 8]
                )[0]

        elif box_type == b"iinf" and payload_start + 6 <= payload_end:  # 条目信息盒子
            version = data[payload_start]
            if version == 0:
                entry_count = struct.unpack(
                    ">H", data[payload_start + 4 : payload_start + 6]
                )[0]
                cursor = payload_start + 6
            else:
                if payload_start + 8 > payload_end:
                    continue
                entry_count = struct.unpack(
                    ">L", data[payload_start + 4 : payload_start + 8]
                )[0]
                cursor = payload_start + 8

            for _ in range(entry_count):
                if cursor + 8 > payload_end:
                    break
                entry_size = struct.unpack(">L", data[cursor : cursor + 4])[0]
                entry_type = data[cursor + 4 : cursor + 8]
                entry_end = cursor + entry_size
                if entry_size < 8 or entry_end > payload_end:
                    break
                if entry_type == b"infe" and cursor + 13 <= payload_end:
                    infe_payload = cursor + 8
                    infe_version = data[infe_payload]
                    if infe_version == 2 and infe_payload + 12 <= entry_end:
                        item_id = struct.unpack(
                            ">H", data[infe_payload + 4 : infe_payload + 6]
                        )[0]
                        item_type = data[infe_payload + 8 : infe_payload + 12]
                        item_types[item_id] = item_type
                    elif infe_version >= 3 and infe_payload + 16 <= entry_end:
                        item_id = struct.unpack(
                            ">L", data[infe_payload + 4 : infe_payload + 8]
                        )[0]
                        item_type = data[infe_payload + 12 : infe_payload + 16]
                        item_types[item_id] = item_type
                cursor = entry_end

        elif box_type == b"iloc" and payload_start + 8 <= payload_end:  # 条目位置盒子
            version = data[payload_start]
            cursor = payload_start + 4
            if cursor + 2 > payload_end:
                continue
            offset_size = data[cursor] >> 4
            length_size = data[cursor] & 0x0F
            cursor += 1
            base_offset_size = data[cursor] >> 4
            index_size = (data[cursor] & 0x0F) if version in (1, 2) else 0
            cursor += 1

            if version < 2:
                if cursor + 2 > payload_end:
                    continue
                item_count = struct.unpack(">H", data[cursor : cursor + 2])[0]
                cursor += 2
            else:
                if cursor + 4 > payload_end:
                    continue
                item_count = struct.unpack(">L", data[cursor : cursor + 4])[0]
                cursor += 4

            for _ in range(item_count):
                if version < 2:
                    if cursor + 2 > payload_end:
                        break
                    item_id = struct.unpack(">H", data[cursor : cursor + 2])[0]
                    cursor += 2
                else:
                    if cursor + 4 > payload_end:
                        break
                    item_id = struct.unpack(">L", data[cursor : cursor + 4])[0]
                    cursor += 4

                if version in (1, 2):
                    if cursor + 2 > payload_end:
                        break
                    cursor += 2

                if cursor + 2 > payload_end:
                    break
                cursor += 2

                if cursor + base_offset_size > payload_end:
                    break
                base_offset = (
                    int.from_bytes(data[cursor : cursor + base_offset_size], "big")
                    if base_offset_size
                    else 0
                )
                cursor += base_offset_size

                if cursor + 2 > payload_end:
                    break
                extent_count = struct.unpack(">H", data[cursor : cursor + 2])[0]
                cursor += 2

                extents: list[tuple[int, int]] = []
                for _ in range(extent_count):
                    if version in (1, 2) and index_size:
                        if cursor + index_size > payload_end:
                            break
                        cursor += index_size
                    if cursor + offset_size + length_size > payload_end:
                        break
                    extent_offset = (
                        int.from_bytes(data[cursor : cursor + offset_size], "big")
                        if offset_size
                        else 0
                    )
                    cursor += offset_size
                    extent_length = (
                        int.from_bytes(data[cursor : cursor + length_size], "big")
                        if length_size
                        else 0
                    )
                    cursor += length_size
                    extents.append((base_offset + extent_offset, extent_length))

                if extents:
                    item_extents[item_id] = extents

        elif box_type == b"iprp":  # 条目属性盒子
            for p_offset, p_size, p_type, p_header in _iter_iso_boxes(
                data, payload_start, payload_end
            ):
                p_payload_start = p_offset + p_header
                p_payload_end = p_offset + p_size
                if p_type == b"ipco":
                    properties = list(
                        _iter_iso_boxes(data, p_payload_start, p_payload_end)
                    )
                elif p_type == b"ipma" and p_payload_start + 8 <= p_payload_end:
                    flags = int.from_bytes(
                        data[p_payload_start + 1 : p_payload_start + 4], "big"
                    )
                    is_large_index = bool(flags & 1)
                    cursor = p_payload_start + 4
                    if cursor + 4 > p_payload_end:
                        continue
                    entry_count = struct.unpack(">L", data[cursor : cursor + 4])[0]
                    cursor += 4
                    for _ in range(entry_count):
                        if cursor + 3 > p_payload_end:
                            break
                        item_id = struct.unpack(">H", data[cursor : cursor + 2])[0]
                        cursor += 2
                        assoc_count = data[cursor]
                        cursor += 1
                        item_props: list[int] = []
                        for _ in range(assoc_count):
                            if is_large_index:
                                if cursor + 2 > p_payload_end:
                                    break
                                value = struct.unpack(">H", data[cursor : cursor + 2])[
                                    0
                                ]
                                cursor += 2
                                item_props.append(value & 0x7FFF)
                            else:
                                if cursor + 1 > p_payload_end:
                                    break
                                value = data[cursor]
                                cursor += 1
                                item_props.append(value & 0x7F)
                        associations[item_id] = item_props

    if not properties:
        return -1, -1

    target_indexes: list[int] = (
        associations.get(primary_item_id)
        if primary_item_id is not None
        else list(range(1, len(properties) + 1))
    ) or list(range(1, len(properties) + 1))

    width = height = -1
    for index in target_indexes:
        if not (1 <= index <= len(properties)):
            continue
        p_offset, p_size, p_type, p_header = properties[index - 1]
        p_payload_start = p_offset + p_header
        if p_type == b"ispe" and p_payload_start + 12 <= p_offset + p_size:
            width, height = struct.unpack(
                ">LL", data[p_payload_start + 4 : p_payload_start + 12]
            )

    return width, height


# ---- 各格式尺寸检测 ----


def _get_size(fhandle: BinaryIO | ReadSeekBinary) -> tuple[int, int]:
    """从二进制文件头检测图片的宽度和高度。"""
    height = -1
    width = -1
    fhandle.seek(0)
    head = fhandle.read(64)
    size = len(head)

    # GIF
    if size >= 10 and head[:6] in (b"GIF87a", b"GIF89a"):
        try:
            width, height = struct.unpack("<hh", head[6:10])
        except struct.error:
            raise ValueError("无效的 GIF 文件")

    # PNG（IHDR 在标准偏移位置）
    elif (
        size >= 24 and head.startswith(b"\211PNG\r\n\032\n") and head[12:16] == b"IHDR"
    ):
        try:
            width, height = struct.unpack(">LL", head[16:24])
        except struct.error:
            raise ValueError("无效的 PNG 文件")

    # PNG（旧版本格式）
    elif size >= 16 and head.startswith(b"\211PNG\r\n\032\n"):
        try:
            width, height = struct.unpack(">LL", head[8:16])
        except struct.error:
            raise ValueError("无效的 PNG 文件")

    # JPEG
    elif size >= 2 and head.startswith(b"\377\330"):
        try:
            fhandle.seek(0)
            _seek_to_jpeg_sof(fhandle)
            fhandle.seek(1, 1)  # 跳过精度字节
            height, width = struct.unpack(">HH", fhandle.read(4))
        except (struct.error, ValueError):
            raise ValueError("无效的 JPEG 文件")

    # JPEG2000
    elif size >= 12 and head.startswith(b"\x00\x00\x00\x0cjP  \r\n\x87\n"):
        fhandle.seek(48)
        try:
            height, width = struct.unpack(">LL", fhandle.read(8))
        except struct.error:
            raise ValueError("无效的 JPEG2000 文件")

    # HEIF / AVIF
    elif size >= 16 and head[4:8] == b"ftyp":
        ftyp_size = struct.unpack(">L", head[:4])[0]
        if ftyp_size < 8:
            raise ValueError("无效的 HEIF 文件")
        fhandle.seek(8)
        ftyp_payload = fhandle.read(ftyp_size - 8)
        if any(brand in ftyp_payload for brand in _HEIF_BRANDS):
            width, height = _read_heif_metadata(fhandle)
            if width != -1 and height != -1:
                return width, height
            raise ValueError("无效的 HEIF 文件")

    # TIFF（大端序）
    elif size >= 8 and head.startswith(b"\x4d\x4d\x00\x2a"):
        offset = struct.unpack(">L", head[4:8])[0]
        fhandle.seek(offset)
        ifd_size = struct.unpack(">H", fhandle.read(2))[0]
        for _ in range(ifd_size):
            tag, datatype, count, data = struct.unpack(">HHLL", fhandle.read(12))
            if tag == 256:  # ImageWidth 标签
                if datatype == 3:
                    width = int(data / 65536)
                elif datatype == 4:
                    width = data
                else:
                    raise ValueError(
                        "无效的 TIFF 文件：宽度列数据类型应为 SHORT/LONG。"
                    )
            elif tag == 257:  # ImageLength 标签
                if datatype == 3:
                    height = int(data / 65536)
                elif datatype == 4:
                    height = data
                else:
                    raise ValueError(
                        "无效的 TIFF 文件：高度列数据类型应为 SHORT/LONG。"
                    )
            if width != -1 and height != -1:
                break
        if width == -1 or height == -1:
            raise ValueError("无效的 TIFF 文件：缺少宽度和/或高度的 IDS 条目。")

    # TIFF（小端序）
    elif size >= 8 and head.startswith(b"\x49\x49\x2a\x00"):
        offset = struct.unpack("<L", head[4:8])[0]
        fhandle.seek(offset)
        ifd_size = struct.unpack("<H", fhandle.read(2))[0]
        for _ in range(ifd_size):
            tag, datatype, count, data = struct.unpack("<HHLL", fhandle.read(12))
            if tag == 256:  # ImageWidth 标签
                width = data
            elif tag == 257:  # ImageLength 标签
                height = data
            if width != -1 and height != -1:
                break
        if width == -1 or height == -1:
            raise ValueError("无效的 TIFF 文件：缺少宽度和/或高度的 IDS 条目。")

    # BigTIFF（小端序）
    elif size >= 8 and head.startswith(b"\x49\x49\x2b\x00"):
        bytesize_offset = struct.unpack("<L", head[4:8])[0]
        if bytesize_offset != 8:
            raise ValueError(
                f"无效的 BigTIFF 文件：期望偏移量为 8，实际为 {bytesize_offset}。"
            )
        offset = struct.unpack("<Q", head[8:16])[0]
        fhandle.seek(offset)
        ifd_size = struct.unpack("<Q", fhandle.read(8))[0]
        for _ in range(ifd_size):
            tag, datatype, count, data = struct.unpack("<HHQQ", fhandle.read(20))
            if tag == 256:
                width = data
            elif tag == 257:
                height = data
            if width != -1 and height != -1:
                break
        if width == -1 or height == -1:
            raise ValueError("无效的 BigTIFF 文件：缺少宽度和/或高度的 IDS 条目。")

    # SVG
    elif size >= 5 and (head.startswith(b"<?xml") or head.startswith(b"<svg")):
        fhandle.seek(0)
        data = fhandle.read(1024)
        try:
            data = data.decode("utf-8")
            width_match = re.search(r'[^-]width="(.*?)"', data)
            height_match = re.search(r'[^-]height="(.*?)"', data)
            if not width_match or not height_match:
                raise ValueError("无效的 SVG 文件：缺少 width/height 属性")
        except Exception:
            raise ValueError("无效的 SVG 文件")
        width = int(_convert_to_px(width_match.group(1)))
        height = int(_convert_to_px(height_match.group(1)))

    # Netpbm（PBM/PGM/PPM）
    elif head[:1] == b"P" and head[1:2] in b"123456":
        fhandle.seek(2)
        sizes: list[int] = []
        while True:
            next_chr = fhandle.read(1)
            if next_chr.isspace():
                continue
            if next_chr == b"":
                raise ValueError("无效的 Netpbm 文件")
            if next_chr == b"#":
                fhandle.readline()
                continue
            if not next_chr.isdigit():
                raise ValueError("Netpbm 文件中存在无效字符")

            size_val = next_chr
            next_chr = fhandle.read(1)
            while next_chr.isdigit():
                size_val += next_chr
                next_chr = fhandle.read(1)

            sizes.append(int(size_val))
            if len(sizes) == 2:
                break
            # whence=1 即从当前位置开始偏移（等效 os.SEEK_CUR）
            fhandle.seek(-1, 1)
        width, height = sizes

    # WebP
    elif head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        if head[12:16] == b"VP8 ":  # 无损 VP8
            width, height = struct.unpack("<HH", head[26:30])
        elif head[12:16] == b"VP8X":  # 扩展 VP8X
            width = struct.unpack("<I", head[24:27] + b"\0")[0] + 1
            height = struct.unpack("<I", head[27:30] + b"\0")[0] + 1
        elif head[12:16] == b"VP8L":  # 有损 VP8L
            b = head[21:25]
            width = (((b[1] & 63) << 8) | b[0]) + 1
            height = (((b[3] & 15) << 10) | (b[2] << 2) | ((b[1] & 192) >> 6)) + 1
        else:
            raise ValueError("不支持的 WebP 文件")

    # BMP
    elif head.startswith(b"BM"):
        width, height = struct.unpack("<ll", head[18:26])

    return width, height


# ---- 各格式 DPI 检测 ----


def _get_dpi(fhandle: BinaryIO | ReadSeekBinary) -> tuple[int, int]:
    """从二进制文件头检测图片的 DPI（水平, 垂直）。"""
    x_dpi = -1
    y_dpi = -1

    fhandle.seek(0)
    head = fhandle.read(24)
    size = len(head)

    # GIF 不包含密度信息

    # PNG
    if size >= 24 and head.startswith(b"\211PNG\r\n\032\n"):
        chunk_offset = 8
        chunk = head[8:]
        while True:
            chunk_type = chunk[4:8]
            if chunk_type == b"pHYs":  # 物理像素尺寸块
                try:
                    x_density, y_density, unit = struct.unpack(">LLB", chunk[8:])
                except struct.error:
                    raise ValueError("无效的 PNG 文件")
                if unit:
                    x_dpi = _convert_to_dpi(x_density, _UNIT_1M)
                    y_dpi = _convert_to_dpi(y_density, _UNIT_1M)
                else:
                    x_dpi = x_density
                    y_dpi = y_density
                break
            elif chunk_type == b"IDAT":  # 图像数据块，DPI 信息应在之前出现
                break
            else:
                try:
                    (data_size,) = struct.unpack(">L", chunk[0:4])
                except struct.error:
                    raise ValueError("无效的 PNG 文件")
                chunk_offset += data_size + 12
                fhandle.seek(chunk_offset)
                chunk = fhandle.read(17)

    # JPEG
    elif size >= 2 and head.startswith(b"\377\330"):
        try:
            fhandle.seek(0)
            block_size = 2
            marker = 0
            while not (0xC0 <= marker <= 0xCF):
                fhandle.seek(block_size, 1)
                marker, block_size = _read_jpeg_segment_header(fhandle)
                if marker == 0xE0:  # APP0 标记（JFIF）
                    fhandle.seek(7, 1)
                    unit, x_density, y_density = struct.unpack(">BHH", fhandle.read(5))
                    if unit in (0, 1):
                        x_dpi = x_density
                        y_dpi = y_density
                    elif unit == 2:
                        x_dpi = _convert_to_dpi(x_density, _UNIT_CM)
                        y_dpi = _convert_to_dpi(y_density, _UNIT_CM)
                    break
        except (struct.error, ValueError):
            raise ValueError("无效的 JPEG 文件")

    # JPEG2000
    elif size >= 12 and head.startswith(b"\x00\x00\x00\x0cjP  \r\n\x87\n"):
        fhandle.seek(32)
        header_size = struct.unpack(">L", fhandle.read(4))[0] - 8
        fhandle.seek(4, 1)
        found_res_box = False
        try:
            while header_size > 0:
                box_header = fhandle.read(8)
                box_type = box_header[4:]
                if box_type == b"res ":  # 分辨率超级盒子
                    found_res_box = True
                    header_size -= 8
                    break
                (box_size,) = struct.unpack(">L", box_header[:4])
                fhandle.seek(box_size - 8, 1)
                header_size -= box_size
            if found_res_box:
                while header_size > 0:
                    box_header = fhandle.read(8)
                    box_type = box_header[4:]
                    if box_type == b"resd":  # 显示分辨率盒子
                        y_density, x_density, y_unit, x_unit = struct.unpack(
                            ">HHBB", fhandle.read(10)
                        )
                        x_dpi = _convert_to_dpi(x_density, x_unit)
                        y_dpi = _convert_to_dpi(y_density, y_unit)
                        break
                    (box_size,) = struct.unpack(">L", box_header[:4])
                    fhandle.seek(box_size - 8, 1)
                    header_size -= box_size
        except struct.error:
            raise ValueError("无效的 JPEG2000 文件")

    return x_dpi, y_dpi


# ---- 各格式色彩/通道检测 ----


def _get_colors(fhandle: BinaryIO | ReadSeekBinary) -> int:
    """从二进制文件头检测图片的色彩数。"""
    fhandle.seek(0)
    head = fhandle.read(32)

    # GIF：全局调色板信息
    if len(head) >= 11 and head[:6] in (b"GIF87a", b"GIF89a"):
        packed = head[10]
        if packed & 0x80:
            return 2 ** ((packed & 0x07) + 1)

    # PNG：位深度 × 通道数
    if (
        len(head) >= 26
        and head.startswith(b"\211PNG\r\n\032\n")
        and head[12:16] == b"IHDR"
    ):
        bit_depth = head[24]
        color_type = head[25]
        num_channels = {0: 1, 2: 3, 3: 1, 4: 1, 6: 3}.get(color_type)
        if num_channels:
            return 2 ** (bit_depth * num_channels)

    return -1


def _get_channels(fhandle: BinaryIO | ReadSeekBinary) -> int:
    """从二进制文件头检测图片的颜色通道数。"""
    fhandle.seek(0)
    head = fhandle.read(32)
    size = len(head)

    # PNG：由颜色类型确定通道数
    if size >= 26 and head.startswith(b"\211PNG\r\n\032\n") and head[12:16] == b"IHDR":
        color_type = head[25]
        return {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type, -1)

    # JPEG：SOF 中的通道数字段
    if size >= 2 and head.startswith(b"\377\330"):
        try:
            fhandle.seek(0)
            _seek_to_jpeg_sof(fhandle)
            fhandle.seek(5, 1)
            return struct.unpack(">B", fhandle.read(1))[0]
        except (struct.error, ValueError):
            raise ValueError("无效的 JPEG 文件")

    # GIF：始终为 3 通道（RGB）
    if size >= 11 and head[:6] in (b"GIF87a", b"GIF89a"):
        return 3

    # BMP：由位深度决定
    if size >= 26 and head.startswith(b"BM"):
        bit_depth = struct.unpack("<H", head[28:30])[0]
        if bit_depth <= 8:
            return 1
        elif bit_depth == 24:
            return 3
        elif bit_depth == 32:
            return 4

    return -1


# ---- 公开 API ----


def get_info(
    filepath: FileInput,
    *,
    size: bool = True,
    dpi: bool = True,
    colors: bool = True,
    channels: bool = True,
) -> ImageInfo:
    """从文件路径、URL 或类文件对象中提取完整的图片元信息。

    参数:
        filepath: 路径字符串、URL 或支持 read/seek 的类文件对象。
        size:     是否检测宽度/高度。
        dpi:      是否检测 DPI。
        colors:   是否检测色彩数。
        channels: 是否检测通道数。

    返回:
        包含所有请求字段的 ImageInfo 命名元组。
    """
    fhandle, should_close = _open_file(filepath)
    try:
        width = height = xdpi = ydpi = color_count = channel_count = -1
        if size:
            width, height = _get_size(fhandle)
        if dpi:
            xdpi, ydpi = _get_dpi(fhandle)
        if colors:
            color_count = _get_colors(fhandle)
        if channels:
            channel_count = _get_channels(fhandle)
        return ImageInfo(
            width=width,
            height=height,
            xdpi=xdpi,
            ydpi=ydpi,
            colors=color_count,
            channels=channel_count,
        )
    finally:
        if should_close:
            fhandle.close()


def get(filepath: FileInput) -> tuple[int, int]:
    """获取图片的 (宽度, 高度)。

    :type filepath: str | bytes | pathlib.Path | BinaryIO
    :rtype tuple[int, int]
    """
    try:
        info = get_info(filepath, size=True, dpi=False, colors=False, channels=False)
    except Exception:
        return -1, -1
    return info.width, info.height


def get_dpi(filepath: FileInput) -> tuple[int, int]:
    """获取图片的 (水平DPI, 垂直DPI)。

    :type filepath: str | bytes | pathlib.Path | BinaryIO
    :rtype tuple[int, int]
    """
    try:
        info = get_info(filepath, size=False, dpi=True, colors=False)
    except Exception:
        return -1, -1
    return info.xdpi, info.ydpi


if __name__ == "__main__":
    print(get_info(filepath=r"D:\Pictures\v2-673d9fc50e9d040a64d1fbd05971b6e7_r.jpg"))
