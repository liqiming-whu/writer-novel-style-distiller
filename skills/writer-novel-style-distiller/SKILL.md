---
name: writer-novel-style-distiller
description: 从指定小说正文独立蒸馏文风，提取鲜明主调、场景变化与原创例句。支持复用、对读、整合已有档案，分析人物魅力和完结收束，按需审计或生成独立写作 Skill。适用于小说文本、TXT、Markdown、HTML、DOCX、EPUB。普通续写和泛泛的写作咨询不自动启用。
metadata:
  hermes:
    tags: [novel, style, distillation, protagonist, charm, skill-builder]
    requires_toolsets: [terminal, file]
    related_skills: [writer-task-dispatcher, writer-writing-style-extractor, writer-novel-writing-protocol, writer-persistence-write-gate]
---

# 小说文风蒸馏器

写给下一位执笔的人。让他听见叙述者怎样说话，知道到了另一场戏，声音怎样随人随事改变。把能写出来的发现和原创示例放在前面。来源、判断限度和评分各自另存。

## 先看用户允许读什么

先遵守当前工作区规范，确认作品、输入范围、输出位置。用户只要印象就简答，只收集材料时登记范围和校验值，等用户发完。信息足够就开始。

| 用户要做的事 | 读取范围与交付 |
|---|---|
| 从正文提取，尤其是“独立蒸馏”“别看旧档” | 只读指定来源、通用方法和脚本。新建独立工作目录。先完成并保存独立结果，用户允许对读后再打开旧档。 |
| 复用、挑选现有档案 | 此时才按书名或编号查[档案目录](profiles/CATALOG.md)。普通写作只取所选档案的 `style-profile.md` 和 `application-card.md`，人物、结局和审计专题按需读。 |
| 对读、增量更新或整合 | 见[对读与修订](references/reading-and-revision.md)。只问优劣时保留两版原样。授权整合后选择骨架、保留好例、回查分歧，维护一份现行写作入口。 |
| 人物、结局、审计、构建或安装 | 按下文相关部分执行。只问专项就直接给专项，不顺带续写、打分、发布或安装。 |

**独立提取时**，点出书名只用于定位输入。不要打开 `profiles/`（含目录）、仓库说明、旧输出、历史对话或对照基准来补全本书信息。检索限定在指定文本和通用方法内。已在上下文里见过相关结论就如实说明影响，不能声称严格盲测。只做独立蒸馏时，校验本次产物即可，不运行会遍历内置档案的全库自检。

## 从原文到写作档案

### 1. 核对样本

只用授权材料，保留原件。每部作品分开处理。原始正文、提取文本、分章和检索结果留在私有工作区。交付只保留必要的定位、释义和最小短引，不带绝对路径、原始语料或可复原全书的逐章摘录。

文件输入先看[摄取与清洗](references/source-handling.md)。下列命令以本 Skill 目录为起点，路径换成实际位置。

```bash
python3 -B scripts/ingest_novel.py INPUT --output JOB/work
```

- 只凭用户明示或可靠的出版、目录信息确认完结。用户明示时加 `--completion-status complete --completion-basis user_explicit`。连载中用 `ongoing`，其余为 `unknown`。分别判断作品完结、底本齐全和实际读到哪里。
- 检查警告，回看头、中、尾与异常处。区别正文、文学副文本、作者说明及外来材料。处理重文、缺章、错文后重做取样。无可靠章号时用窗口，不拿窗口边缘推断章法。
- `sample-plan.json` 只是候选。全文统计按需运行 `python3 -B scripts/measure_style.py --workdir JOB/work`。摄取、统计、选读、通读分别记录，不从引号比例直接推断场景速度或人物声音。

### 2. 读完一场戏，再追一件小事

按[精读与修订方法](references/reading-and-revision.md)操作。局部任务选有代表性的阶段或场景。需要全书结论时，按[提取框架](references/extraction-framework.md)分层覆盖，补查相反的材料和缺口。

- 遇到误解、表白、揭密或决定，向前找缘起，向后读到相关人物作出反应。必要时跨章，若作者有意搁下，记住搁在哪里。
- 精彩段落之外，看看人物只顾做事、闲聊、走路时，叙述怎样延续。留意平常段落允许什么话说一半，允许哪些细节只出现一次。
- 有意思的习惯、说法或物件，顺着别称、有关动作和人物分头查找。重读相隔较远的几处，也看原本照例要发生、这一回却没有发生的事。`scripts/trace_passages.py` 可定位和扩读。
- 区分叙述者的口气、人物自己的理解、题材惯例与某类场景的写法。多主角分别看各自的目标、误判、选择及与对方无关的生活。

### 3. 写给执笔者

按[档案分工与模板](references/reusable-profile-schema.md)写作。选一条听得出区别的主调，展开值得保留的场景变化、视角距离、叙述者、句法与对白。阶段差异可以并存。直接心理、抒情、解释和闲话都看原文怎样用。

每个写法紧跟原创示例。语气和句法可用无姓名的短例。关系与情绪要让人读到对方的反应。跨场照应可用同一组新人物分几处演示。长短、条数和组合随材料决定。不要把每段都收成妙答或伏笔。例句只示范，不作来源证据。

速用卡让人按场景找到声音。人物身份、设定、标志句和原作情节留在原作里。复用时当前指令、项目事实和连续性优先，不把样本文风设为全局偏好，不按统计配额写小说。

### 4. 按需深入

- **主角魅力**按[人物框架](references/protagonist-charm-framework.md)结合文本、读者反应、可迁移写法与过量风险。分清角色自己做了什么、旁白偏爱什么、别人替她说了什么。
- **确认完结的作品**必须另读终局前的因果链、最后选择、主线结局、尾声和全部已提供番外，不受抽样上限影响。按[提取框架的结局部分](references/extraction-framework.md)及[结局模板](templates/ending-design.md)整理承诺、代价、余波、停止点与删除测试。作者后记单列。缺失时写明缺口，必要时请求补充或降级交付，不编造分析。未确认完结时只登记现有结尾材料与边界。
- **评价与量化**按提取框架第 17、18 维单写 `audit-report.md`。只核查来源无需评分。幽默审计须有充分的跨场证据，未触发就省略。创作可以单独提取幽默写法。沿用的分数标明来源，不充作重新审计或生成保真度。
- **证据和保真**按[证据规则](references/evidence-confidence.md)记录位置、例外和实际覆盖。少于约八千有效中文字或不足两个完整场景不称高保真。按[验证协议](references/fidelity-protocol.md)试读，要求效果验证时再做新场景试写、反漫画化和可行的独立盲评。未做的检查如实登记，静态通过只证明结构。

## 保存、构建与安装

用户指定路径优先。个人档案保存在仓库外的工作目录。内置档案只收录文学名作和经典网文的原创分析，明确收录时再将对应档案加入 `profiles/` 并登记目录和来源。写入前重读最新内容，保留可恢复版本，回读核对结果。证据与写作分开，审计仅按需增加。只要档案时不必创建独立 Skill。

要生成独立 Skill 时先初始化新目录，按任务传入 `--completion-status`，需要审计才加 `--with-audit`。补齐模板、核对清单并移除未用提示后，再校验与按需打包。

```bash
python3 -B scripts/init_profile.py --output JOB/deliverable --skill-name writer-sample-style-demo --profile-name 示例 --protagonist 主角名
python3 -B scripts/validate_profile.py JOB/deliverable/writer-sample-style-demo
python3 -B scripts/package_skill.py JOB/deliverable/writer-sample-style-demo --output JOB/dist
```

仅在用户要求时，校验通过后执行 `python3 -B scripts/install_skill.py SKILL_DIR --skills-root DEST`。同名目录只有明确允许覆盖时才加 `--replace` 并核对备份。回读安装结果，宿主实际加载成功后才称已启用。

完成时先展示主调、场景变化与代表性原创例句，再简述保存位置、阅读范围与影响使用的缺口。只要求正文时遵循目标项目的输出约定。
