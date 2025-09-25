import asyncio
import os
import random
import time
from typing import Dict, Set
import json
from astrbot.api.event import filter, AstrMessageEvent
from astrbot.api.star import Context, Star, register
from astrbot.api import logger
from astrbot.core.star import StarTools
import astrbot.api.message_components as seg
from astrbot.core.config import AstrBotConfig

@register(
    "violence_at",
    "GitHub Copilot",
    "暴力@插件，可以设置对指定用户进行自动@并发送表情包",
    "1.0.0"
)
class ViolenceAtPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        
        # 获取配置
        self.cooldown_seconds = config.get("cooldown_seconds", 60)
        self.enable_at_detection = config.get("enable_at_detection", True)
        self.meme_folder_name = config.get("meme_folder_name", "meme")
        
        # 数据存储
        self.data_dir = StarTools.get_data_dir("astrbot_plugin_violence_at")
        os.makedirs(self.data_dir, exist_ok=True)
        self.data_file = os.path.join(self.data_dir, "violence_targets.json")
        
        # 表情包目录
        self.plugin_dir = os.path.dirname(__file__)
        self.meme_dir = os.path.join(self.plugin_dir, self.meme_folder_name)
        os.makedirs(self.meme_dir, exist_ok=True)
        
        # 运行时数据
        self.violence_targets: Dict[str, Set[str]] = {}  # {group_id: {user_id1, user_id2, ...}}
        self.last_trigger_time: Dict[str, Dict[str, float]] = {}  # {group_id: {user_id: timestamp}}
        
        # 加载已保存的数据
        self._load_data()
        
        logger.info(f"暴力@插件初始化完成，冷却时间: {self.cooldown_seconds}秒")

    def _load_data(self):
        """加载暴力@目标数据"""
        try:
            if os.path.exists(self.data_file):
                with open(self.data_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    # 转换为 Set 类型
                    for group_id, user_list in data.get('violence_targets', {}).items():
                        self.violence_targets[group_id] = set(user_list)
                    self.last_trigger_time = data.get('last_trigger_time', {})
        except Exception as e:
            logger.error(f"加载暴力@数据失败: {e}")
            self.violence_targets = {}
            self.last_trigger_time = {}

    def _save_data(self):
        """保存暴力@目标数据"""
        try:
            data = {
                'violence_targets': {
                    group_id: list(user_set) 
                    for group_id, user_set in self.violence_targets.items()
                },
                'last_trigger_time': self.last_trigger_time
            }
            with open(self.data_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存暴力@数据失败: {e}")

    def _get_random_meme(self) -> str:
        """随机获取一张表情包"""
        try:
            meme_files = []
            for file in os.listdir(self.meme_dir):
                if file.lower().endswith(('.jpg', '.jpeg', '.png', '.gif', '.webp')):
                    meme_files.append(os.path.join(self.meme_dir, file))
            
            if meme_files:
                return random.choice(meme_files)
            else:
                logger.warning("表情包目录为空")
                return None
        except Exception as e:
            logger.error(f"获取表情包失败: {e}")
            return None

    def _is_in_cooldown(self, group_id: str, user_id: str) -> bool:
        """检查是否在冷却时间内"""
        current_time = time.time()
        if group_id in self.last_trigger_time and user_id in self.last_trigger_time[group_id]:
            last_time = self.last_trigger_time[group_id][user_id]
            return current_time - last_time < self.cooldown_seconds
        return False

    def _update_trigger_time(self, group_id: str, user_id: str):
        """更新触发时间"""
        current_time = time.time()
        if group_id not in self.last_trigger_time:
            self.last_trigger_time[group_id] = {}
        self.last_trigger_time[group_id][user_id] = current_time

    def _extract_user_info(self, message_chain, message_text: str):
        """从消息中提取用户信息（支持@和用户名）"""
        # 提取@用户
        at_users = []
        for component in message_chain:
            if hasattr(component, 'type') and component.type == 'at':
                at_users.append(component.data.get('qq', ''))
        
        # 如果没有@用户，尝试从文本中提取用户名
        user_names = []
        if not at_users:
            # 移除命令部分，获取用户名
            parts = message_text.split(maxsplit=1)
            if len(parts) > 1:
                user_names.append(parts[1].strip())
        
        return at_users, user_names

    @filter.command("暴力")
    async def add_violence_target(self, event: AstrMessageEvent):
        """添加暴力@目标"""
        message_chain = event.get_messages()
        message_text = event.message_str
        group_id = event.get_session_id()
        sender_id = event.get_sender_id()
        
        # 提取目标用户信息
        at_users, user_names = self._extract_user_info(message_chain, message_text)
        
        if not at_users and not user_names:
            yield event.plain_result("请指定要暴力@的用户，可以@用户或输入用户名\n例如：/暴力 @某人 或 /暴力 用户名")
            return
        
        # 初始化群组记录
        if group_id not in self.violence_targets:
            self.violence_targets[group_id] = set()
        
        added_users = []
        
        # 处理@的用户
        for user_id in at_users:
            if user_id and user_id != sender_id:  # 不能@自己
                self.violence_targets[group_id].add(user_id)
                added_users.append(f"@{user_id}")
        
        # 处理用户名（这里简化处理，实际可能需要用户ID映射）
        for user_name in user_names:
            if user_name:
                # 这里简化处理，使用用户名作为标识
                # 实际使用中可能需要建立用户名到用户ID的映射
                self.violence_targets[group_id].add(f"name:{user_name}")
                added_users.append(user_name)
        
        if added_users:
            self._save_data()
            users_str = "、".join(added_users)
            yield event.plain_result(f"已添加暴力@目标：{users_str}\n冷却时间：{self.cooldown_seconds}秒")
        else:
            yield event.plain_result("添加失败，请检查用户信息")

    @filter.command("取消暴力")
    async def remove_violence_target(self, event: AstrMessageEvent):
        """取消暴力@目标"""
        message_chain = event.get_messages()
        message_text = event.message_str
        group_id = event.get_session_id()
        
        # 提取目标用户信息
        at_users, user_names = self._extract_user_info(message_chain, message_text)
        
        if not at_users and not user_names:
            yield event.plain_result("请指定要取消暴力@的用户，可以@用户或输入用户名\n例如：/取消暴力 @某人 或 /取消暴力 用户名")
            return
        
        if group_id not in self.violence_targets:
            yield event.plain_result("当前群组没有暴力@目标")
            return
        
        removed_users = []
        
        # 处理@的用户
        for user_id in at_users:
            if user_id in self.violence_targets[group_id]:
                self.violence_targets[group_id].remove(user_id)
                removed_users.append(f"@{user_id}")
        
        # 处理用户名
        for user_name in user_names:
            name_key = f"name:{user_name}"
            if name_key in self.violence_targets[group_id]:
                self.violence_targets[group_id].remove(name_key)
                removed_users.append(user_name)
        
        if removed_users:
            self._save_data()
            users_str = "、".join(removed_users)
            yield event.plain_result(f"已取消暴力@目标：{users_str}")
        else:
            yield event.plain_result("未找到要取消的暴力@目标")

    @filter.command("暴力列表")
    async def list_violence_targets(self, event: AstrMessageEvent):
        """查看当前群组的暴力@目标列表"""
        group_id = event.get_session_id()
        
        if group_id not in self.violence_targets or not self.violence_targets[group_id]:
            yield event.plain_result("当前群组没有暴力@目标")
            return
        
        targets = []
        for target in self.violence_targets[group_id]:
            if target.startswith("name:"):
                targets.append(target[5:])  # 移除 "name:" 前缀
            else:
                targets.append(f"@{target}")
        
        targets_str = "、".join(targets)
        yield event.plain_result(f"当前暴力@目标：{targets_str}\n冷却时间：{self.cooldown_seconds}秒")

    @filter.on_message()
    async def on_message(self, event: AstrMessageEvent):
        """监听所有消息，检查是否需要暴力@"""
        group_id = event.get_session_id()
        sender_id = event.get_sender_id()
        sender_name = event.get_sender_name()
        
        # 检查是否是群聊消息且不是命令
        if not group_id or event.message_str.startswith('/'):
            return
        
        # 检查当前群组是否有暴力@目标
        if group_id not in self.violence_targets or not self.violence_targets[group_id]:
            return
        
        # 检查发送者是否是暴力@目标
        is_target = False
        target_identifier = None
        
        # 检查用户ID
        if sender_id in self.violence_targets[group_id]:
            is_target = True
            target_identifier = sender_id
        
        # 检查用户名
        name_key = f"name:{sender_name}"
        if name_key in self.violence_targets[group_id]:
            is_target = True
            target_identifier = name_key
        
        if not is_target:
            return
        
        # 检查冷却时间
        if self._is_in_cooldown(group_id, target_identifier):
            return
        
        # 获取随机表情包
        meme_path = self._get_random_meme()
        
        # 更新触发时间
        self._update_trigger_time(group_id, target_identifier)
        
        # 发送@和表情包
        if meme_path:
            # 构建消息链：@用户 + 表情包
            yield event.chain_result([
                seg.At(sender_id),
                seg.Plain(" "),
                seg.Image.fromFileSystem(meme_path)
            ])
        else:
            # 如果没有表情包，只发送@
            yield event.chain_result([
                seg.At(sender_id),
                seg.Plain(" 暴力@！")
            ])
        
        logger.info(f"暴力@触发：群组{group_id}，目标用户{sender_name}({sender_id})")

    @filter.command("暴力帮助")
    async def help_command(self, event: AstrMessageEvent):
        """显示帮助信息"""
        help_text = (
            "=== 暴力@插件帮助 ===\n\n"
            "📋 指令列表：\n"
            "  /暴力 <用户> - 添加暴力@目标\n"
            "  /取消暴力 <用户> - 取消暴力@目标\n"
            "  /暴力列表 - 查看当前暴力@目标\n"
            "  /暴力帮助 - 显示此帮助\n\n"
            "💡 使用说明：\n"
            "  • 可以@用户或直接输入用户名\n"
            "  • 当目标用户发言时会自动@并发表情包\n"
            "  • 表情包存放在插件的meme目录下\n"
            f"  • 冷却时间：{self.cooldown_seconds}秒\n\n"
            "📝 示例：\n"
            "  /暴力 @某人\n"
            "  /暴力 用户名\n"
            "  /取消暴力 @某人"
        )
        yield event.plain_result(help_text)

    async def terminate(self):
        """插件卸载时保存数据"""
        self._save_data()
        logger.info("暴力@插件已卸载")