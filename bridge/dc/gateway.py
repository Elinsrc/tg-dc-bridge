# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Elinsrc

import re

import discord
from loguru import logger

from bridge.constants import DC_EMOJI_RE
from bridge.http import HttpClient
from bridge.models import MsgLink


class DiscordGateway:
    def __init__(self, client: discord.Client, http: HttpClient, webhook_url: str, channel_id: int):
        self.client = client
        self.http = http
        self.webhook_url = webhook_url
        self.channel_id = channel_id

    @property
    def webhook(self) -> discord.Webhook:
        return discord.Webhook.from_url(self.webhook_url, session=self.http.session)

    async def reply_header(self, dc_id: int) -> str:
        channel = self.client.get_channel(self.channel_id)
        if not channel:
            return ""
        try:
            message = await channel.fetch_message(dc_id)
        except discord.HTTPException as e:
            logger.warning("Discord reply fetch failed: {!r}", e)
            return ""

        if message.webhook_id is None:
            who = message.author.mention
        else:
            who = f"**{discord.utils.escape_markdown(message.author.display_name)}**"

        return f"-# ╭╴{who} [{self._snippet(message.clean_content)}]({message.jump_url})\n"

    @staticmethod
    def _snippet(text: str, limit: int = 60) -> str:
        text = re.sub(r"\A(?:-# ╭╴.*\n?)+", "", text)
        text = re.sub(r"\|\|.+?\|\|", "(spoiler)", text, flags=re.S)
        text = DC_EMOJI_RE.sub(r":\2:", text)
        text = re.sub(r"\[([^\]]+)\]\(<?https?://[^)]+\)", r"\1", text)
        text = re.sub(r"<?https?://\S+", "(link)", text)
        text = " ".join(text.split()) or "[Media]"
        if len(text) > limit:
            text = text[: limit - 1].rstrip() + "…"
        return discord.utils.escape_markdown(text.replace("[", "(").replace("]", ")"))

    @staticmethod
    def _mentions(reply_header: str) -> discord.AllowedMentions:
        match = re.match(r"-# ╭╴<@!?(\d+)>", reply_header)
        users = [discord.Object(id=int(match.group(1)))] if match else False
        return discord.AllowedMentions(everyone=False, roles=False, users=users)

    async def send_as_user(
        self, content, username: str, avatar_url: str, files, reply_header: str = "",
    ) -> discord.WebhookMessage | None:
        return await self.webhook.send(
            content=content,
            username=username,
            avatar_url=avatar_url,
            files=files,
            allowed_mentions=self._mentions(reply_header),
            wait=True,
        )

    async def edit_as_user(self, dc_id: int, content: str | None, reply_header: str = "") -> None:
        await self.webhook.edit_message(
            dc_id,
            content=content,
            allowed_mentions=self._mentions(reply_header),
        )

    async def delete(self, link: MsgLink) -> None:
        try:
            if link.origin == "tg":
                await self.webhook.delete_message(link.dc_id)
            else:
                channel = self.client.get_channel(self.channel_id)
                if channel:
                    await channel.get_partial_message(link.dc_id).delete()
        except discord.NotFound:
            pass
        except Exception as e:
            logger.error("Discord delete error: {!r}", e)