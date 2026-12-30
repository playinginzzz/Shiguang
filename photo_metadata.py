"""Desktop photo metadata and safe source folder names."""
import io
from datetime import datetime
from pathlib import Path

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
ILLEGAL_CHARS = '<>:"/\\|?*'

UNCLEAR_SOURCE = "本机"

# 图片来源线索：文件名里的游戏名 → 显示名
GAME_SOURCES = (
    (("zenless zone zero", "绝区零", "zzz"), "绝区零"),
    (("honkai star rail", "崩坏星穹铁道", "崩坏：星穹铁道", "star rail", "hsr"), "崩坏星穹铁道"),
    (("genshin", "原神"), "原神"),
    (("wuthering waves", "鸣潮"), "鸣潮"),
    (("arknights", "明日方舟"), "明日方舟"),
    (("blue archive", "蔚蓝档案"), "蔚蓝档案"),
)
CAMERA_BRANDS = {
    "sony": "Sony", "canon": "Canon", "nikon": "Nikon", "fujifilm": "Fujifilm",
    "olympus": "Olympus", "panasonic": "Panasonic", "leica": "Leica",
    "apple": "Apple", "samsung": "Samsung", "xiaomi": "Xiaomi", "huawei": "Huawei",
    "oppo": "OPPO", "vivo": "vivo", "google": "Google", "oneplus": "OnePlus",
    "dji": "DJI", "gopro": "GoPro", "ricoh": "Ricoh", "pentax": "Pentax",
}


def safe_filename(name, fallback="photo"):
    """把任意文件名收敛成 Windows 可用的安全名称。"""
    base = Path(str(name).replace("\\", "/")).name
    cleaned = "".join(c for c in base if c.isprintable() and c not in ILLEGAL_CHARS).strip(" .")
    return cleaned[:150] or fallback


def safe_folder_part(name, fallback="其他"):
    """二级目录名同样过滤非法字符，禁止路径穿越。"""
    cleaned = "".join(c for c in str(name) if c.isprintable() and c not in ILLEGAL_CHARS).strip(" .")
    cleaned = cleaned.replace("..", "").strip()
    return cleaned[:40] or fallback


def pretty_camera(meta):
    """把 EXIF 的「厂商标识 + 机型」整理成可读的设备名，例如 Sony ILCE-7RM2。"""
    camera = " ".join(str(meta.get("camera") or "").split())
    if not camera:
        return ""
    lowered = camera.lower()
    for key, brand in CAMERA_BRANDS.items():
        if lowered.startswith(key):
            rest = camera[len(key):].strip(" -_/")
            # 有些手机把厂商名重复写进型号（Xiaomi + Xiaomi 15），去掉重复前缀
            if rest.lower().startswith(brand.lower()):
                rest = rest[len(brand):].strip(" -_/")
            return (brand + (" " + rest if rest else "")).strip()
    return camera


def game_source(name):
    """从文件名里识别游戏来源（截图工具通常把游戏名写进文件名）。"""
    lowered = str(name or "").lower()
    for keys, tag in GAME_SOURCES:
        if any(key in lowered for key in keys):
            return tag
    return ""


def software_source(meta):
    """EXIF 里的制作软件，代表「图片来源信息」，过长的版本号会被截断。"""
    software = " ".join(str(meta.get("software") or "").split())
    return software[:28]


def source_label(name, meta):
    """归档目录的前缀：拍摄设备 → 游戏来源 → 制作软件 → 本机。"""
    camera = pretty_camera(meta)
    if camera:
        return camera
    game = game_source(name)
    if game:
        return game
    software = software_source(meta)
    if software:
        return software
    return UNCLEAR_SOURCE


def extract_meta(data: bytes):
    """读取图片自带信息：拍摄时间、相机、GPS 是否存在。Pillow 缺失时返回空。"""
    meta = {"taken_source": "file", "camera": "", "gps": False}
    try:
        from PIL import Image
        from PIL.ExifTags import TAGS
    except ImportError:
        return meta
    try:
        with Image.open(io.BytesIO(data)) as image:
            exif = image.getexif()
            if not exif:
                return meta
            values = {TAGS.get(key, key): value for key, value in exif.items()}
            for key in ("DateTimeOriginal", "DateTimeDigitized", "DateTime"):
                raw = values.get(key)
                if isinstance(raw, str):
                    try:
                        taken = datetime.strptime(raw[:19], "%Y:%m:%d %H:%M:%S")
                    except ValueError:
                        continue
                    if 1970 <= taken.year <= datetime.now().year + 1:
                        meta["taken_source"] = "exif"
                        meta["taken"] = taken.date().isoformat()
                        break
            camera = " ".join(str(values.get(k, "")).strip() for k in ("Make", "Model") if str(values.get(k, "")).strip())
            meta["camera"] = camera[:80]
            software = str(values.get("Software") or "").strip()
            if software:
                meta["software"] = software[:60]
            meta["gps"] = bool(values.get("GPSInfo")) or bool(exif.get_ifd(0x8825))
    except Exception:
        return {"taken_source": "file", "camera": "", "gps": False}
    return meta



