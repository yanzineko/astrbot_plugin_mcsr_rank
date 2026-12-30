# astrbot_plugin_mcsr_rank

AstrBot 插件：MCSR Ranked 玩家数据查询（`/bind`、`/elo`、`/match`）。

> 本插件由 AI 助手「鲸鲸」独立编写（模型：DeepSeek V4.1 Flash）。

## 功能

纯指令直出，**不经过大模型、不消耗 token**，所有数据实时来自 MCSR Ranked 官方公开 API。

| 指令 | 作用 |
| --- | --- |
| `/bind 游戏ID` | 绑定你的 MCSR Ranked 游戏 ID |
| `/elo` | 查 ELO、排名、赛季最高/最低 |
| `/elo all` | 查历史赛季结算分 |
| `/match` | 查最近一场**排位**对局 |

指令对群内所有成员开放，不需要管理员权限。

## 支持平台

- **主要支持 QQ 官方机器人**（AstrBot 的 `qq_official` 适配器），已在该平台上开发测试。
- 指令逻辑本身不依赖 QQ 官方特性，AstrBot 支持的其他平台（包括 OneBot 等第三方协议端）理论上也能用：只要消息能带唤醒前缀 `/` 送到机器人即可。
- **QQ「指令面板」**（点开直接看到指令列表）是 QQ 官方机器人平台才有的能力，第三方平台没有。配置方法见下文。
- 绑定身份用的是 AstrBot 的 `sender_id`：QQ 官方机器人下是 openid（同一个机器人跨群一致），OneBot 等平台是 QQ 号。**换机器人或换平台后绑定不通用。**

## 环境要求

- AstrBot **>= 4.16**（metadata 声明）；实际在 **v4.28.2** 上开发和测试。
- 不需要 API Key，不需要安装额外依赖（仅使用 Python 标准库）。

## 安装

1. 把本仓库放进 AstrBot 的 `data/plugins/astrbot_plugin_mcsr_rank/`（或在 WebUI 插件页上传 zip 安装）。
2. 重启或重载插件。
3. 按需修改插件配置（见下）。

### 配置项

| 配置 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `platform_ids` | list | `[]` | 留空 = 所有平台都会响应；填了则只有这些平台响应（填 AstrBot 平台配置里的 id），其他平台的同名指令会被静默忽略 |

> 如果 AstrBot 的配置档设置了「启用插件」范围（`plugin_set`），记得把 `astrbot_plugin_mcsr_rank` 加进去，否则指令不会触发。

## 指令说明

### `/bind 游戏ID`

把当前 QQ 用户和 MCSR Ranked 游戏 ID 绑定。绑定前会先校验该玩家是否存在。

```
/bind Feinberg
→ 绑定成功：Feinberg
```

绑定按 QQ 身份保存（QQ 官方机器人是 openid，同一个机器人下跨群一致），群内、跨群都能用。

### `/elo [玩家ID] [s赛季]`

| 输入 | 查询对象 | 赛季 |
| --- | --- | --- |
| `/elo` | 绑定玩家 | 当前赛季 |
| `/elo 玩家ID` | 指定玩家 | 当前赛季 |
| `/elo s3` | 绑定玩家 | 第 3 赛季 |
| `/elo 玩家ID s3` | 指定玩家 | 第 3 赛季 |

输出格式：

```
Feinberg，S12 赛季，当前elo：2448，当前排名：15，最高/最低：2543/1611
```

### `/elo all [玩家ID]`

输出玩家所有有数据的赛季结算分（没打过或没数据的赛季自动跳过）。

```
Feinberg的历史赛季结算分:
s1:2309
s2:2070
s3:1544
...
s12:2448
```

### `/match [玩家ID]`

输出最近一场**排位模式**对局（MatchType = 2）；私人房间、娱乐模式不算。

```
Feinberg的最后对局记录：vs Geegeeboy_49，胜利，结算时间：2026-12-27 15:06，elo 2438→2448
```

### 其他提示

- 还没绑定就发 `/elo`、`/match`：提示先 `/bind 游戏ID`。
- 玩家不存在：提示 `找不到玩家：xxx`。
- 该玩家没有某赛季数据 / 没有排位记录：会给出对应提示。

## QQ 官方机器人「指令面板」（可选）

配好之后，用户在 QQ 里打开机器人的指令面板就能直接看到 `/bind`、`/elo`、`/elo all`、`/match` 四个入口，点击自动填入输入框。

**方式一：开放平台管理端** —— 在机器人后台的「指令配置」里添加上述指令。

**方式二：调开放平台接口**（`POST https://api.bot.qq.com/v2/panels`，用机器人的 access_token）：

```json
{
  "scope": "group",
  "target_type": "all",
  "panel": {
    "items": [
      { "type": "command", "name": "/bind", "desc": "绑定MCSR Ranked游戏ID" },
      { "type": "command", "name": "/elo", "desc": "查询当前赛季ELO与排名" },
      { "type": "command", "name": "/elo all", "desc": "查询历史赛季结算分" },
      { "type": "command", "name": "/match", "desc": "查询最近一场对局" }
    ],
    "remark": "MCSR Ranked 查询指令"
  }
}
```

`scope` 还可填 `c2c`（私聊）。注意 QQ 会保存不带斜杠的指令名（`bind` 等），点击时客户端会补上 `/`。

## 数据来源

- MCSR Ranked 官方公开 API：<https://api.mcsrranked.com>（文档：<https://docs.mcsrranked.com/>）
- 限流：500 次 / 10 分钟，无需认证。
- 用到的端点：
  - `GET /users/{identifier}` —— 玩家资料、当前 ELO / 排名、赛季最高最低
  - `GET /users/{identifier}/seasons` —— 历史赛季数据
  - `GET /users/{identifier}/matches?count=1&type=2&excludedecay=true` —— 最近一场排位对局
  - `GET /leaderboard` —— 当前赛季号

## 数据存储

- 绑定关系保存在 AstrBot 本地的 `data/plugin_data/astrbot_plugin_mcsr_rank/bindings.json`，**仅本机使用，不会上传到任何地方**。
- 本仓库不包含任何用户数据。

## 已知限制

- 每次指令实时请求官方 API，没有本地缓存（官方接口本身缓存 5 秒）。
- `/match` 只查排位模式，私人房间不算；平局显示「平局」，定级赛（无 ELO 变动）显示「定级赛」。
- 官方 API 没有「按天筛选」参数；如果要做「今日战绩」，需要自己拉最近对局后按 `date` 过滤（`count` 最大 100）。
- 玩家 ID 为 MCSR Ranked 的昵称或 UUID，不区分大小写。

## License

**非商业使用许可（Non-Commercial）**

一句话版：随便用、随便改、随便传，**唯一不允许的是拿去直接赚钱**。

- ✅ 个人使用、学习、修改、二次分发、集成进免费项目、带广告或打赏的免费项目
- ❌ 出售本插件或其修改版、收费代查、付费机器人/会员等直接营利行为

完整条款见仓库根目录的 [LICENSE](LICENSE)。

> 说明：因为限制商业用途，这不属于 OSI 定义的"开源许可"，严格说是「源码可见 + 非商业使用」。如果希望被 OSI 认可为开源，可换成 MIT / Apache-2.0。

