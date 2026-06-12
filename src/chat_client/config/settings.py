import os

CONSERVATION_BASE_DIR = os.getenv("CONSERVATION_BASE_DIR", "conservation")
MESSAGE_CLASS_MAP = {
    "mmui::ChatTextItemView": "text",
    "mmui::ChatBubbleReferItemView": "vision",
    "mmui::SearchUniqueSubtypeCellView": "vision",
    "mmui::ChatItemView": "other"
}