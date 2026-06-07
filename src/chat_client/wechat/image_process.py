import io
import win32clipboard
from PIL import Image


def copy_image_to_clipboard(image_path):
    """将指定路径的图片复制到系统剪贴板中 (支持 PNG, JPG 等)"""
    try:
        # 1. 使用 Pillow 打开图片并转换为 BMP 格式的内存流
        image = Image.open(image_path)

        # 如果图片包含透明通道 (RGBA)，需要转为 RGB，否则转 BMP 会报错
        if image.mode in ("RGBA", "LA") or (
            image.mode == "P" and "transparency" in image.info
        ):
            # 创建白色背景画布，将透明图片贴上去
            alpha_removed = Image.new("RGB", image.size, (255, 255, 255))
            alpha_removed.paste(image, mask=image.split()[-1])
            image = alpha_removed
        else:
            image = image.convert("RGB")

        output = io.BytesIO()
        image.save(output, "BMP")
        # BMP 文件头占 14 字节，Windows 剪贴板的 CF_DIB 格式不需要文件头，只需后面的 DIB 数据
        data = output.getvalue()[14:]
        output.close()

        # 2. 写入 Windows 剪贴板
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            # CF_DIB (8) 是标准的位图剪贴板格式
            win32clipboard.SetClipboardData(win32clipboard.CF_DIB, data)
            print("图片已成功复制到剪贴板！")
        finally:
            win32clipboard.CloseClipboard()

    except Exception as e:
        print(f"复制失败，错误原因: {e}")


if __name__ == "__main__":
    # 测试函数
    test_image_path = r"src\wechat_utils\message_pic\message.png"  # 替换为你的图片路径
    copy_image_to_clipboard(test_image_path)