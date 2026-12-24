# ![小说文风蒸馏器 · Writer Novel Style Distiller](docs/header.svg)

<p align="center">
  <strong>技巧可以蒸馏，天赋却不可以，创作仍然需要人的努力。</strong>
</p>

<p align="center">
  <a href="#已有篇目">已有篇目</a>　·　<a href="#快速开始">快速开始</a>　·　<a href="#本地工具">本地工具</a>　·　<a href="skills/writer-novel-style-distiller/SKILL.md">使用说明</a>　·　<a href="CHANGELOG.md">版本记录</a>
</p>

一句玩笑，为什么隔了几章再读，忽然有些难过？两个人做了同一个动作，怎么就看出了各自的处境？

这套 Skill 帮你细读中文小说，从叙述口吻、人物对白和前后照应里提炼写法，再用原创例段演示。也可以单独研究人物魅力、场景节奏和长篇收束。

> **请支持正版。** 如果这里的一段分析让你对某部作品起了兴趣，欢迎通过正规渠道购买或订阅原作，支持写下这些故事的人。

## 已有篇目

收录文学名作与经典网文的文风研究。按书名或编号选读，完整资料见[档案目录](skills/writer-novel-style-distiller/profiles/CATALOG.md)。

| 编号 | 作品 | 从这里读起 | 速用卡 |
| :---: | --- | --- | :---: |
| 001 | [**《故事新编》**](skills/writer-novel-style-distiller/profiles/001-gushixinbian-luxun/README.md) · 鲁迅 | [从容的白话里，笑意从何而来](skills/writer-novel-style-distiller/profiles/001-gushixinbian-luxun/style-profile.md#幽默写法) | [打开](skills/writer-novel-style-distiller/profiles/001-gushixinbian-luxun/application-card.md) |
| 002 | [**《龙族》**](skills/writer-novel-style-distiller/profiles/002-longzu-jiangnan/README.md) · 江南 | [第一至四卷里的玩笑与离别](skills/writer-novel-style-distiller/profiles/002-longzu-jiangnan/style-profile.md#节奏情绪与幽默) | [打开](skills/writer-novel-style-distiller/profiles/002-longzu-jiangnan/application-card.md) |

### 一段试读

下面是《故事新编》档案中[「各打了两个大呵欠」](skills/writer-novel-style-distiller/profiles/001-gushixinbian-luxun/style-profile.md#各打了两个大呵欠)一节的原创示例。

> “唉，站了大半天了。”老汉捶了两下腰。前面的人一走，他赶紧挨到窗口去。
>
> 窗口里面的先生也捶了两下腰。
>
> “坐了大半天了，”他说，“明天再来罢。”

## 快速开始

1. 将 [`writer-novel-style-distiller`](skills/writer-novel-style-distiller/) 文件夹复制到客户端的技能目录。打开这个文件夹，应能直接看见 `SKILL.md`。
2. 在客户端启用它。使用 Operit 时，技能目录为 `/sdcard/Download/Operit/skills/`。
3. 选一份已有档案，或提供自己有权使用的文本，告诉它你想细读哪一处。

**想研究一部新作品**

> 独立提取这部小说的文风，先别看已有档案。把人物平日说话的样子和出事时的变化写清楚，各配一段原创示范。

**想回头看看自己的稿子**

> 参考 001，看看我这段旁白在哪里把笑话解释得太早了。先给意见，保留原文。

独立蒸馏时先读指定作品，保存独立稿后再按需对读。具体方法见[精读与修订](skills/writer-novel-style-distiller/references/reading-and-revision.md)。

## 本地工具

支持 **TXT、Markdown、HTML、DOCX 和 EPUB**。以下命令从仓库根目录运行。

<details>
<summary><strong>处理文本、定位段落与统计文风</strong></summary>

把输入文件和工作目录放在仓库外。每次处理使用新的工作目录。

```bash
python3 -B skills/writer-novel-style-distiller/scripts/ingest_novel.py ../novel.txt --output ../job/work
python3 -B skills/writer-novel-style-distiller/scripts/trace_passages.py --workdir ../job/work --find 门闩
python3 -B skills/writer-novel-style-distiller/scripts/measure_style.py --workdir ../job/work
```

清洗文本、复核重文与区分番外的方法见[来源处理](skills/writer-novel-style-distiller/references/source-handling.md)。要把档案做成独立的写作 Skill，可继续阅读[构建与安装说明](skills/writer-novel-style-distiller/SKILL.md#保存构建与安装)。

</details>

<details>
<summary><strong>收录档案与运行自检</strong></summary>

档案保留原创分析、示例、汇总统计和必要的来源定位。请勿提交原书、清洗语料、逐章摘录、个人档案或本地工作路径。

新增档案时，在目录表登记编号与作品，同步档案首页、来源清单和第三方说明。以下检查使用仓库内的测试样本和档案元数据，无需下载原书。

```bash
python3 -B scripts/validate_standard_skill_layout.py
python3 -B -m unittest discover -s tests
python3 -B skills/writer-novel-style-distiller/scripts/self_check.py
```

</details>

## 免责声明

文风档案和示例供文学研读与写作参考。分析与评价仅代表编写者的理解，不代表原作者、出版方或平台的立场。

项目的 [MIT 许可](skills/writer-novel-style-distiller/LICENSE) 适用于本项目的原创工具和分析，不授予复制、改编或传播原作的权利。所涉作品及第三方材料见[来源说明](skills/writer-novel-style-distiller/THIRD_PARTY_NOTICES.md)。

工具按现状提供，不保证分析结果准确，也不保证生成内容具有原创性或适合直接发表。请仅使用有权处理的材料，发布前自行核对事实、引文与授权范围，并对所发布的内容负责。
