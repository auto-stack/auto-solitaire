# 主题接入（theme-adoption）— 037-klondike / auto-solitaire

> 来源：auto-os/PLAN-060（桌面游戏三产品正式主题接入，主合同）。
> 消费形态与宿主策略定义见 OS `docs/specs/shell/host-theme-policy-and-delivery.md`；
> 批次登记见 OS `docs/specs/apps/product-theme-batch-060.md`。本页只记本产品
> 的实际表面与合法固定值，不重复宿主机制。

## 接入形态（2026-11-05，PLAN-060 T-02）

- `vendor/themes`：UI 管理渠道固定版本快照（themes 0.2.0，内容 digest
  `9fa07742dc68aa5377ae06cb2d966386002063f184c515b6c5dddf8a6bef838e`，per-file
  sha256 与源包逐文件校验同律；不可二次编辑、非第二权威源）。
- pac.at：原显式 `theme: "dark"` 键退役 = **follow 宿主**；`accent: "indigo"`
  保留（品牌豁免）；`dep themes { path: "vendor/themes" }`。
- app.at：`use themes.themes: Auto` + `design { theme: "Auto",
  mode: if .dark_mode … }`；App 级 `dark_mode` 位（Plan 458 契约变量名），
  种子链 AUTO_UI_THEME > os-config > 系统主题。
- 不声明 `dep stylekit`（本产品无既有依赖；rust 轨不解析该导入——weather r8 先例）。

## 公共 role 映射（zinc/slate/indigo 硬编码 → token）

| 原 legacy 值 | 现映射 | 面 |
|---|---|---|
| `bg-slate-950 text-slate-100`（根） | `bg-background text-foreground` | 根面 |
| `bg-slate-900 border-slate-800`（顶栏） | `bg-card border-border` | 面板 |
| `bg-slate-950/80 -950/60`（状态芯片底） | `bg-background/80`、`/60` | 面板 |
| `bg-indigo-600 text-white`（主按钮/皮肤激活） | `bg-primary text-primary-foreground` | 按钮 |
| `bg-emerald-700/amber-600/slate-800`（次按钮） | `bg-secondary text-secondary-foreground` | 按钮 |
| `border-slate-300/200/700`（牌框/禁用描边） | `border-border` | 边框 |
| `ring-indigo-400/60 border-indigo-600/700`（选中） | `ring-primary/60 border-2 border-primary` | 焦点/选中 |
| `bg-emerald-950/80 border-emerald-800/80`（牌桌毡面） | `bg-muted/60 border-border` | 面板 |
| `border-emerald-600/…-500/40 bg-emerald-950/…`（空槽虚线） | `border-border bg-background/40` | 空槽 |
| `text-slate-400/-100/…-300`（状态文字/横幅） | `text-foreground`/`text-muted-foreground` | 文字 |

## 合法固定值（内容身份/品牌豁免，不随主题）

- **牌面白底渐变** `from-white via-white to-slate-50` + 牌面文字
  `text-slate-900`：纸牌内容身份（牌面恒白，明暗两族下读法一致）。
- **红黑花色** `text-red-600`（红桃/方块）/`text-slate-900`（黑桃/梅花）：
  规则身份，`rules_golden.cjs`/`rust_golden.py` 色差守恒门守护。
- **牌背 indigo 渐变** `from-indigo-700 via-indigo-800 to-indigo-950`：
  品牌面（卡背设计），类比 calc 运算符色/music 封面渐变豁免。
- **状态图标三色** `text-emerald-500`（计时）/`text-indigo-500`（步数）/
  `text-amber-500`（最佳）：仪表编码；数值文字用 token。
- **SVG 皮肤槽位**：素材包身份原样（皮肤包内容不属主题链）。

## 验证入口

- 本批定向反控：`tests/test_060_theme.py`（leg A 显式暗 `#09090b` /
  leg B 显式亮 `#ffffff` / leg C Solarized-dark 跟随 `#002b36` /
  leg D 活跃局中换肤业务守恒 / leg E 重开追最新 `#fdf6e3`；
  `AUTO_BIN=<auto>` python tests/test_060_theme.py，证据在
  `D:/autostack/plan-artifacts/plan-060/auto-os/solitaire`）。
- 原门分母（不动）：`node tests/rules_golden.cjs`、
  `python tests/desktop_mcp.py`（VM 轨真窗口）、`python tests/rust_golden.py`
  （`auto build -r rust` 后）、`python tests/test_vm_klondike.py`；
  `test_klondike*.cjs` 绑 17600 legacy 演示口（非本批入口，原样保留）。
