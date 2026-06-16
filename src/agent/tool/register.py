from agents import function_tool


@function_tool
def search_emojis() -> str:
    """搜索表情"""
    return "搜索表情的结果"


@function_tool
def extract_content_from_image(image_path: str) -> str:
    """从图片中提取文本"""
    return f"从图片 {image_path} 中提取的文本结果"


@function_tool
def interpret_emojis(image_path: str) -> str:
    """解释表情"""
    return f"解释图片 {image_path} 中的表情结果"


@function_tool
def internet_memes() -> str:
    """网络热梗"""
    return "网络热梗的结果"
