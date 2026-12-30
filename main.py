"""MCSR Ranked 查询插件（/bind /elo /match）

指令全部直出，不经过大模型。
"""

from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, StarTools, register
from astrbot.core.star.filter.command import GreedyStr

PLUGIN_NAME = "astrbot_plugin_mcsr_rank"
API_BASE = "https://api.mcsrranked.com"
API_TIMEOUT = 15
CST = timezone(timedelta(hours=8))


@register(
    PLUGIN_NAME,
    "鲸鲸",
    "MCSR Ranked 查询：/bind 绑定游戏ID，/elo 查 ELO，/match 查最近对局",
    "1.1.0",
)
class McsrRankPlugin(Star):
    def __init__(self, context: Context, config: dict | None = None) -> None:
        super().__init__(context)
        self.config = config or {}
        self.allowed_platforms = {
            str(x).strip()
            for x in (self.config.get("platform_ids") or [])
            if str(x).strip()
        }
        self.data_dir = StarTools.get_data_dir(PLUGIN_NAME)
        self.bind_file = self.data_dir / "bindings.json"

    # ------------------------------------------------------------ 绑定存取

    def _load_bindings(self) -> dict:
        try:
            if self.bind_file.exists():
                data = json.loads(self.bind_file.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
        except Exception as e:  # noqa: BLE001
            logger.error(f"[mcsr_rank] 读取绑定数据失败: {e}")
        return {}

    def _save_bindings(self, data: dict) -> None:
        try:
            self.bind_file.write_text(
                json.dumps(data, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )
        except Exception as e:  # noqa: BLE001
            logger.error(f"[mcsr_rank] 保存绑定数据失败: {e}")

    @staticmethod
    def _bind_key(event: AstrMessageEvent) -> str:
        # 同一个 QQ 机器人下，同一用户的 openid 跨群一致；
        # 前面带上平台 id，避免不同机器人的 openid 混在一起。
        return f"{event.get_platform_id()}:{event.get_sender_id()}"

    def _get_bound(self, event: AstrMessageEvent) -> str | None:
        return self._load_bindings().get(self._bind_key(event))

    def _off_platform(self, event: AstrMessageEvent) -> bool:
        # platform_ids 留空 = 所有平台都可用；填了则只在这些平台响应
        if not self.allowed_platforms or event.get_platform_id() in self.allowed_platforms:
            return False
        event.stop_event()
        return True

    # ------------------------------------------------------------ 接口请求

    @staticmethod
    def _fetch_sync(path: str, params: dict | None = None):
        url = API_BASE + path
        if params:
            query = urllib.parse.urlencode(
                {k: v for k, v in params.items() if v is not None}
            )
            url = f"{url}?{query}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "astrbot-plugin-mcsr-rank/1.0"},
        )
        with urllib.request.urlopen(req, timeout=API_TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except ValueError as e:
            raise RuntimeError(f"接口返回不是 JSON: {raw[:120]}") from e
        if not isinstance(payload, dict) or payload.get("status") != "success":
            data = payload.get("data") if isinstance(payload, dict) else None
            msg = data.get("error") if isinstance(data, dict) else data
            raise LookupError(str(msg or payload))
        return payload.get("data")

    async def _api(self, path: str, params: dict | None = None):
        return await asyncio.to_thread(self._fetch_sync, path, params)

    async def _user(self, ident: str):
        """查玩家资料；玩家不存在时返回 None。"""
        path = f"/users/{urllib.parse.quote(str(ident).strip(), safe='')}"
        try:
            return await self._api(path)
        except urllib.error.HTTPError as e:
            if e.code == 400:
                return None
            raise
        except LookupError:
            return None

    async def _current_season(self) -> int | None:
        try:
            board = await self._api("/leaderboard")
            number = ((board or {}).get("season") or {}).get("number")
            return int(number) if number is not None else None
        except Exception:  # noqa: BLE001
            return None

    # ------------------------------------------------------------ 指令

    @filter.command("bind")
    async def cmd_bind(self, event: AstrMessageEvent, args: GreedyStr):
        if self._off_platform(event):
            return
        game_id = (args or "").strip()
        if not game_id:
            yield event.plain_result("用法：/bind 游戏ID")
            return
        if len(game_id.split()) != 1:
            yield event.plain_result("游戏 ID 里不能有空格，用法：/bind 游戏ID")
            return
        try:
            user = await self._user(game_id)
        except Exception as e:  # noqa: BLE001
            logger.error(f"[mcsr_rank] 查询玩家失败: {e!r}")
            yield event.plain_result("MCSR Ranked 接口暂时访问失败，稍后再试")
            return
        if not user:
            yield event.plain_result(f"找不到玩家：{game_id}")
            return
        nickname = str(user.get("nickname") or game_id)
        bindings = self._load_bindings()
        bindings[self._bind_key(event)] = nickname
        self._save_bindings(bindings)
        yield event.plain_result(f"绑定成功：{nickname}")

    @filter.command("elo")
    async def cmd_elo(self, event: AstrMessageEvent, args: GreedyStr):
        if self._off_platform(event):
            return
        tokens = (args or "").split()

        if tokens and tokens[0].lower() == "all":
            if len(tokens) > 2:
                yield event.plain_result("用法：/elo all [玩家ID]")
                return
            ident = tokens[1] if len(tokens) == 2 else self._get_bound(event)
            if not ident:
                yield event.plain_result(
                    "还没绑定玩家，请先 /bind 游戏ID，或 /elo all 玩家ID"
                )
                return
            try:
                text = await self._elo_all_text(ident)
            except Exception as e:  # noqa: BLE001
                logger.error(f"[mcsr_rank] /elo all 失败: {e!r}")
                text = "MCSR Ranked 接口暂时访问失败，稍后再试"
            yield event.plain_result(text)
            return

        player = None
        season = None
        for tok in tokens:
            low = tok.lower()
            if low.startswith("s") and low[1:].isdigit():
                if season is not None:
                    yield event.plain_result("用法：/elo [玩家ID] [s赛季]")
                    return
                season = int(low[1:])
            elif player is None:
                player = tok
            else:
                yield event.plain_result("用法：/elo [玩家ID] [s赛季]")
                return

        ident = player or self._get_bound(event)
        if not ident:
            yield event.plain_result(
                "还没绑定玩家，请先 /bind 游戏ID，或 /elo 玩家ID"
            )
            return
        try:
            text = await self._elo_text(ident, season)
        except Exception as e:  # noqa: BLE001
            logger.error(f"[mcsr_rank] /elo 失败: {e!r}")
            text = "MCSR Ranked 接口暂时访问失败，稍后再试"
        yield event.plain_result(text)

    @filter.command("match")
    async def cmd_match(self, event: AstrMessageEvent, args: GreedyStr):
        if self._off_platform(event):
            return
        tokens = (args or "").split()
        if len(tokens) > 1:
            yield event.plain_result("用法：/match [玩家ID]")
            return
        ident = tokens[0] if tokens else self._get_bound(event)
        if not ident:
            yield event.plain_result(
                "还没绑定玩家，请先 /bind 游戏ID，或 /match 玩家ID"
            )
            return
        try:
            text = await self._match_text(ident)
        except Exception as e:  # noqa: BLE001
            logger.error(f"[mcsr_rank] /match 失败: {e!r}")
            text = "MCSR Ranked 接口暂时访问失败，稍后再试"
        yield event.plain_result(text)

    # ------------------------------------------------------------ 结果拼装

    async def _elo_text(self, ident: str, season: int | None) -> str:
        user = await self._user(ident)
        if not user:
            return f"找不到玩家：{ident}"
        nickname = str(user.get("nickname") or ident)

        if season is None:
            season = await self._current_season()
            elo = user.get("eloRate")
            rank = user.get("eloRank")
            season_result = user.get("seasonResult") or {}
            highest = season_result.get("highest")
            lowest = season_result.get("lowest")
        else:
            quoted = urllib.parse.quote(str(ident).strip(), safe="")
            seasons_data = await self._api(f"/users/{quoted}/seasons")
            season_result = (seasons_data.get("seasonResults") or {}).get(
                str(season)
            ) or {}
            last = season_result.get("last") or {}
            elo = last.get("eloRate")
            rank = last.get("eloRank")
            highest = season_result.get("highest")
            lowest = season_result.get("lowest")
            if elo is None:
                return f"{nickname} 没有 S{season} 的赛季数据"

        elo_text = f"{elo}" if elo is not None else "未定级"
        rank_text = f"{rank}" if rank is not None else "未定级"
        high_text = f"{highest}" if highest is not None else "暂无"
        low_text = f"{lowest}" if lowest is not None else "暂无"
        season_text = f"S{season}" if season is not None else "当前"
        return (
            f"{nickname}，{season_text} 赛季，当前elo：{elo_text}，"
            f"当前排名：{rank_text}，最高/最低：{high_text}/{low_text}"
        )

    async def _elo_all_text(self, ident: str) -> str:
        user = await self._user(ident)
        if not user:
            return f"找不到玩家：{ident}"
        nickname = str(user.get("nickname") or ident)
        quoted = urllib.parse.quote(str(ident).strip(), safe="")
        data = await self._api(f"/users/{quoted}/seasons")
        season_results = (data or {}).get("seasonResults") or {}
        lines = []
        for key in sorted(
            season_results,
            key=lambda x: int(x) if str(x).isdigit() else 0,
        ):
            item = season_results.get(key) or {}
            final_elo = (item.get("last") or {}).get("eloRate")
            if final_elo is None:
                continue
            lines.append(f"s{key}:{final_elo}")
        if not lines:
            return f"{nickname} 没有历史赛季结算分"
        return f"{nickname}的历史赛季结算分:\n" + "\n".join(lines)

    async def _match_text(self, ident: str) -> str:
        user = await self._user(ident)
        if not user:
            return f"找不到玩家：{ident}"
        nickname = str(user.get("nickname") or ident)
        my_uuid = user.get("uuid")
        quoted = urllib.parse.quote(str(ident).strip(), safe="")
        matches = await self._api(
            f"/users/{quoted}/matches",
            {"count": 1, "type": 2, "excludedecay": "true"},
        )
        if not isinstance(matches, list) or not matches:
            return f"{nickname} 没有排位对局记录"
        match = matches[0] or {}

        opponent_name = "未知"
        for p in match.get("players") or []:
            if p.get("uuid") != my_uuid:
                opponent_name = str(p.get("nickname") or "未知")
                break

        winner = (match.get("result") or {}).get("uuid")
        if winner is None:
            outcome = "平局"
        elif winner == my_uuid:
            outcome = "胜利"
        else:
            outcome = "失败"

        date = match.get("date")
        if date:
            time_text = datetime.fromtimestamp(int(date), CST).strftime(
                "%Y-%m-%d %H:%M"
            )
        else:
            time_text = "未知"

        change_info = None
        for c in match.get("changes") or []:
            if c.get("uuid") == my_uuid:
                change_info = c
                break
        if change_info is None:
            elo_text = "无变动"
        else:
            before = change_info.get("eloRate")
            change = change_info.get("change")
            if before is None or change is None:
                elo_text = "定级赛"
            else:
                elo_text = f"{before}→{before + change}"

        return (
            f"{nickname}的最后对局记录：vs {opponent_name}，{outcome}，"
            f"结算时间：{time_text}，elo {elo_text}"
        )
