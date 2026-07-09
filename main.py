import argparse
import asyncio

from src.logging_config import get_logger, setup_logging

logger = get_logger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="微信自动回复")
    parser.add_argument("contact", help="要监听的一对一微信联系人名称")
    parser.add_argument(
        "--conversation-config",
        help="双方画像与关系配置文件（优先于 CHAT_AGENT_CONFIG）",
    )
    parser.add_argument("--interval", type=float, default=3.0, help="轮询秒数（默认 3）")
    parser.add_argument(
        "--reply-existing",
        action="store_true",
        help="若启动时最后一条是对方消息，也立即回复；默认只回复启动后的新消息",
    )
    parser.add_argument("--once", action="store_true", help="只初始化一次，用于检查配置")
    return parser


async def async_main() -> None:
    setup_logging()
    args = build_parser().parse_args()
    from src import Workflow

    app = Workflow(conversation_config_path=args.conversation_config)
    await app.auto_reply(
        args.contact,
        interval=args.interval,
        reply_existing=args.reply_existing,
        once=args.once,
    )


def main() -> None:
    try:
        asyncio.run(async_main())
    except KeyboardInterrupt:
        logger.info("自动回复已停止。")


if __name__ == "__main__":
    main()
