from langchain.tools import tool

@tool
def search_emojis():
    """搜索表情"""
    return "搜索表情的结果"

@tool
def extract_content_from_image(image_path: str):
    """从图片中提取文本"""
    return f"从图片 {image_path} 中提取的文本结果"

@tool
def interpret_emojis(image_path: str):
    """解释表情"""
    return f"解释图片 {image_path} 中的表情结果"

@tool 
def internet_memes():
    """网络热梗"""
    return "网络热梗的结果"