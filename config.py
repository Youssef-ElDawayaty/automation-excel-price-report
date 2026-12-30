import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = ROOT_DIR / "input" / "templates"
OUTPUT_DIR = ROOT_DIR / "output"
DATE_COLOR = "#27679D"
DATE_FONT_SIZE = 32
COVER_TEMPLATE = TEMPLATE_DIR / "ردار السوق فى مصر - editecover.jpg"
NEWS_TEMPLATE = TEMPLATE_DIR / "ردار السوق فى مصر - editeأهم 3 اخبار اليوم-5.jpg"
MANROPE_BOLD_FONT = ROOT_DIR / "assets" / "fonts" / "Manrope-Bold.ttf"
ZAIN_BOLD_FONT = ROOT_DIR / "assets" / "fonts" / "Zain-Bold.ttf"
COVER_DATE_BOX = (70, 71, 350, 50)
REPORT_DATE_BOX = (65, 98, 350, 48)
NEWS_HEADLINE_BOXES = (
    {"box": (455, 420, 530, 175), "text_width": 500, "font_size": 39, "line_height": 45},
    {"box": (455, 690, 530, 185), "text_width": 500, "font_size": 39, "line_height": 45},
    {"box": (455, 955, 530, 190), "text_width": 500, "font_size": 38, "line_height": 44},
)
NEWS_IMAGE_BOXES = (
    (72, 402, 352, 224),
    (72, 669, 352, 224),
    (72, 935, 352, 224),
)
NEWS_COUNT = 3
WORD_DIR = ROOT_DIR / "input" / "word"

def _resolve_word_file() -> Path:
    configured = os.environ.get("PRICE_WORD_FILE")
    if configured:
        return Path(configured).expanduser().resolve()

    candidates = [
        path
        for path in WORD_DIR.glob("*.docx")
        if not path.name.startswith("~$")
    ]
    if not candidates:
        return WORD_DIR / "No_Word_File_Selected.docx"
    return max(candidates, key=lambda path: (path.stat().st_mtime_ns, path.name))


WORD_FILE = _resolve_word_file()

PDF_WIDTH_INCHES = 8.0
SCHEDULE_TIMES = ("08:00", "12:00", "16:00")
WATCH_DEBOUNCE_SECONDS = 1.5
FILE_STABLE_INTERVAL_SECONDS = 0.5
FILE_STABLE_CHECKS = 3
FILE_READY_TIMEOUT_SECONDS = 30

REPORTS = {
    "currency": {
        "header": "العملة",
        "template": "ردار السوق فى مصر - editeاسعار العملات-2.jpg",
        "output": "Currency.pdf",
        "rows": {
            "الدولار الأمريكي": {
                "price": (365, 530, 190, 65),
                "change": (90, 530, 270, 65),
            },
            "اليورو": {
                "price": (365, 633, 190, 65),
                "change": (90, 633, 270, 65),
            },
            "الجنيه الإسترليني": {
                "price": (365, 736, 190, 65),
                "change": (90, 736, 270, 65),
            },
            "الريال السعودي": {
                "price": (365, 837, 190, 65),
                "change": (90, 837, 270, 65),
            },
            "الدرهم الإماراتي": {
                "price": (365, 939, 190, 65),
                "change": (90, 939, 270, 65),
            },
            "الدينار الكويتي": {
                "price": (365, 1040, 190, 65),
                "change": (90, 1040, 270, 65),
            },
        },
    },
    "gold": {
        "header": "الصنف",
        "template": "ردار السوق فى مصر - editeاسعار الدهب-1.jpg",
        "output": "Gold.pdf",
        "rows": {
            "عيار 24": {
                "price": (365, 565, 190, 65),
                "change": (80, 565, 300, 80),
            },
            "عيار 21": {
                "price": {
                    "box": (365, 702, 190, 65),
                    "fill": "#A5BDED",
                    "font_size": 53,
                    "color": "#111111",
                },
                "change": {
                    "box": (80, 702, 300, 80),
                    "fill": "#A5BDED",
                    "font_size": 53,
                    "arrow_size": 25,
                },
            },
            "عيار 18": {
                "price": (365, 840, 190, 65),
                "change": (80, 840, 300, 80),
            },
            "الأونصة العالمية": {
                "price": (365, 978, 190, 65),
                "change": (80, 978, 300, 80),
            },
        },
    },
    "building_materials": {
        "header": "السلعة",
        "template": "ردار السوق فى مصر - editeالأسمدة و مواد البناء-3.jpg",
        "output": "Building_Materials.pdf",
        "rows": {
            "حديد عز": {
                "price": (420, 630, 230, 65),
                "change": (80, 630, 300, 80),
            },
            "الأسمنت الرمادي": {
                "price": (420, 809, 230, 65),
                "change": (80, 809, 300, 80),
            },
            "اليوريا": {
                "price": (420, 991, 230, 65),
                "change": (80, 991, 300, 80),
            },
        },
    },
    "stock_market": {
        "header": "المؤشر",
        "template": "ردار السوق فى مصر - editeاداء البورصة المصرية-4.jpg",
        "output": "Stock_Market.pdf",
        "rows": {
            "أداء الجلسة": {
                "price": None,
                "change": {
                    "box": (644, 578, 350, 50),
                    "fill": "#3C7CAA",
                    "font_size": 53,
                    "color": "#FFFFFF",
                    "arrow_size": 35,
                },
            },
            "EGX30": {
                "price": (110, 933, 245, 65),
                "change": (110, 1018, 245, 65),
            },
            "EGX70 EWI": {
                "price": (416, 933, 250, 65),
                "change": (416, 1018, 250, 65),
            },
            "EGX100 EWI": {
                "price": (724, 933, 270, 65),
                "change": (724, 1018, 270, 65),
            },
        },
    },
}

DEFAULT_FIELD_STYLE = {
    "fill": "#FFFFFF",
    "font_size": 53,
    "color": "#111111",
    "arrow_size": 25,
}

