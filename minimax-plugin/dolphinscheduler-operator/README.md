# 海豚 Python 算子（MiniMax Code 插件）

把海豚调度（DolphinScheduler 3.2.2）Python 算子的实战经验做成一个 **MiniMax Code 本地插件**：
写脚本、填【入参/出参】、把 SQL 结果和产出文件交给下游、从平台「数据视图」与 MinIO 取数、
把 `fileUpload` 控件 / 流程全局启动参数的裸文件 token 从平台文件服务下载、只给数据源 id 就连库——
都能直接问、直接出可粘贴的结果。

## 装到 MiniMax Code

本地插件（Local Plugin）就是 `<数据目录>/plugins/` 下的一个目录，**MiniMax Code 会自动扫描**，
不需要命令、不用重启（识别不到时再重启一次）。

```powershell
# 数据目录默认为 %USERPROFILE%\.minimax（以你机器上的实际路径为准）
$dst = Join-Path $HOME '.minimax\plugins\dolphinscheduler-operator'
New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
Copy-Item -Recurse -Force .\dolphinscheduler-operator $dst
```

装完在 MiniMax Code 的插件页应能看到「海豚 Python 算子」，状态为已启用；
也可用深链直达插件详情页：`minimax://plugin/details?name=dolphinscheduler-operator`。

> 插件目录名必须与 `.minimax-plugin/plugin.json` 里的 `name` 一致
> （`dolphinscheduler-operator`），否则运行时会报清单与目录不匹配。

## 触发方式

直接描述任务即可，例如：

- 「写一段海豚 Python 算子脚本，扫 `/data` 下昨天的 tar.gz，结果用出参传给下游」
- 「这个算子的入参表怎么填？类型下拉选什么？」
- 「出参 print 了但下游取不到值，为什么？」
- 「SQL 算子的查询结果怎么传给下一个算子？」
- 「产出文件怎么让用户在【查看结果】里下载？」
- 「从平台数据视图取数怎么调？viewId 从哪来？」
- 「只传数据源 id 怎么连库？密码是 AES 密文怎么处理？」
- 「`fileUpload` 或流程全局启动参数传进来的只有一个文件名，怎么在算子里下载 zip/xlsx？」

## 里面有什么

```
.minimax-plugin/plugin.json               # MiniMax 插件清单（V1）
icon.png / icon-dark.png                  # 默认 / 深色图标
skills/dolphinscheduler-python-operator/
  SKILL.md                                # 入口：任务分流 + 速查 + 硬约束 + 交付清单
  references/
    operator-script.md                    # 脚本侧：符号写法、模板、入参/出参、SQL 算子、原生文件上传取数、导出文件、踩坑
    params-and-delivery.md                # 界面侧参数表、报错排查、仓库名/描述/commit、最终回复结构
    data-view.md                          # 平台数据视图取数接口、三处视图参数、内网地址边界
    environment.example.md                # 集群环境事实模板（17 个方面）
  scripts/
    render_placeholders.py                # 交付前自检：渲染占位符 + 编译 + 扫 > < &
```

入口 `SKILL.md` 刻意保持精简：先判断你要做的事，再让模型去读对应的 reference。这样触发快、细节也不丢。

## 交付前自检（可选，本机有 Python）

```powershell
python skills/dolphinscheduler-python-operator/scripts/render_placeholders.py 算子脚本.py --params 参数.json --check
python skills/dolphinscheduler-python-operator/scripts/render_placeholders.py --self-test
```

退出码 `0` 通过 / `1` 有结构性问题 / `2` 参数或文件错误。

## 环境事实

`references/environment.md` **不在插件里**（通常含内网地址、主机名、库名等内部信息）。
需要集群细节时，按 `references/environment.example.md` 的 17 个方面自己实测一份，
放回 `references/environment.md` 即可；skill 会自动优先读它。

## 网络边界

本插件里的所有 IP 和主机名（如 `23.36.2.60`、`23.26.x.x`，以及 `10.x`、`192.168.x`、
`172.16–31.x`、`100.64.x` 等私有网段）**都是内网地址**，只能在算子的内网执行容器 / 平台侧访问。
在互联网环境里**不要请求、探测或做连通性测试**；要验证接口，把脚本交给算子在平台上跑。

## 图标

默认 / 深色图标取自 MiniMax Code 内置 `plugin-creator` 的 Code 分类图标池（`code-2.png` 一对）。
想换成海豚徽标：把 SVG 导出成同尺寸 PNG，替换 `icon.png`（深色版替换 `icon-dark.png`）即可，
扩展名与字节类型必须一致（PNG/JPEG/WebP）。

## 来源

规则来自真实算子交付与实测，与 DSH 版、Qoder 版同源：
<https://github.com/kkomia/dsh-dolphinscheduler-operator>（本插件位于该仓库 `minimax-plugin/` 子目录）。

## 维护

- 改脚本侧规则 → `references/operator-script.md`
- 改参数表 / 交付规范 → `references/params-and-delivery.md`
- 改数据视图接口或参数 → `references/data-view.md`
- 改完同步 `.minimax-plugin/plugin.json` 的 `version`，再跑
  `python minimax-plugin/validate-plugin.py` 与 `python minimax-plugin/build-zip.py`
