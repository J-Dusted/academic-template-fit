# 学术汇报模板适配 1.0

## 好任务

研究人员将已有汇报迁入会议模板时，标题、图注和图片各自占用的区域都会改变。若把整页转成图片，后续无法改数字。若只看编辑窗口，也可能错过导出时的缺字。这里选择一个可独立复核的问题：如何让同一份页计划同时约束真实模板继承、图文对应和导出检查。

## 好作品

把本目录放到 /skills/weekly-skill，指示 Agent “用 academic-template-fit 读取本案论文、起始稿及目标模板，按任务书完成迁移、讲稿、来源映射和导出复核”。执行入口是 SKILL.md。Agent 负责科学判断、特殊对象迁移和最终合同，两个本地脚本负责可重复的机械操作。也可在自己的工作目录单独调用。

### 环境和准备

脚本为本作品源码。使用 Python 3.10+、lxml 4.9+、Pillow 9+。渲染使用 LibreOffice Impress 7+ 或可用 Office，检查优先 PyMuPDF 1.23+，也可用 Poppler 的 pdfinfo、pdftoppm 和 pdftotext，缺 pdftotext 时可用 pdfplumber。自行部署可从 PyPI 安装：

    python -m pip install "lxml>=4.9" "Pillow>=9" "PyMuPDF>=1.23"

Linux 可从系统软件源安装 libreoffice-impress、poppler-utils、fontconfig 和有授权的模板字体。评测时先探测已装组件，缺失按 SKILL.md 降级。无需服务账号。仅处理有权使用的普通非加密 PPTX。先将 POTX 或旧格式另存为 PPTX 并核对母版。模板宜有命名版式、真实标题和内容槽、主题字体和页脚。新建模式用干净模板，避免示例稿残留未引用的媒体、批注或元数据。外发前检查压缩包内容。

### 最小调用示例（仅示意）

当前工作目录提供 base.pptx、paper.pdf、裁出的 fig.png。运行 inspect 核实布局。以下假设 1 为封面、4 为双栏，槽位 0 为标题、1 为左栏、2 为右栏。实际编号以 XML 文件名和 idx 为准。示例 plan.json 的内容完全虚构，仅演示接口：

```json
{
  "template":"base.pptx",
  "inputs":["paper.pdf"],
  "pages":[
    {"layout":1,"text":{"0":"两种测量方法的一致性","1":"配对样本研究"},
     "claim":"研究问题","notes":"说明为何要在同一样本上比较。","sources":["paper.pdf p.1 题名"],"seconds":15},
    {"layout":4,"text":{"0":"两种方法在高值区的差异增大","1":"图 1 中高值区的散点偏离一致线。"},
     "figures":[{"slot":2,"file":"fig.png","ref":"图 1","alt":"配对测量散点图"}],
     "claim":"高值区差异增大","sources":["paper.pdf p.3 图 1 及图注"],
     "notes":"先指明两轴和一致线，再说明图中没有给出统计检验。",
     "seconds":45,"changes":["把图移入右栏"],"uncertainty":"仅为图形观察"}
  ]
}
```

在同一工作目录执行。每次改稿换新的 R。Windows 可将 soffice 换成 soffice.com 的绝对路径。

```sh
S=/skills/weekly-skill
R=$(mktemp -d "$PWD/run.XXXXXX")
python "$S/adapt.py" inspect base.pptx > "$R/layouts.txt"
# 依照 layouts.txt 核实并保存 plan.json
python "$S/adapt.py" build plan.json "$R/talk.pptx"
soffice "-env:UserInstallation=file://$R/profile" --headless --convert-to pdf --outdir "$R" "$R/talk.pptx"
python "$S/check.py" plan.json "$R/talk.pptx" "$R/talk.pdf" "$R/review"
```

示意输出为 talk.pptx、talk.pdf、review/page-1.png、review/page-2.png 和 review/audit.json，其中 counts 为 [2,2,2] 时仅说明页数一致。将确认过的文件按案例名称放入输出目录，另由 Agent 生成实际 result.json。plan.json 是工作表，不能替代正式结果。

### 参数与核验

- 路径相对当前目录。layout 是版式文件数字后缀。text 以字符串 idx 映射到文本，换行创建段落。默认继承，必要时用 pt 对象按同一键给出磅值。figures 接受 PNG/JPEG，slot 指定空槽，或用 box 给出左、上、宽、高，单位 EMU，每英寸 914400。ref 要出现在正文。notes 与 sources 写入原生备注。inputs 列待哈希的实际文件。其他页级字段供 Agent 记录及复核。
- edit 为顶层布尔值，默认 false。true 时按原顺序处理所有页，普通文本框键为 # 加对象 ID。未列出的文字对象不改。只对可整体替换的纯文本段使用，修改富文本会合并行内样式。备注按计划覆盖。重复 idx、组合内部对象、动画、跨母版合并、原生图表重构需要单独处理。
- audit.json 按页给出母版链、坐标、证据、图像有效分辨率、可用字体和异常。越界容差 1 pt，矩形交叠超过小框面积 5% 或未裁图比例偏差超过 1% 触发复核。合法叠放、跨栏 PDF 读序或连字可能误报。检查返回 1 时查阅 issues，区别真实错误与可解释偏差。异常中断时先确认路径、依赖、输入关系和 idx，再从原件重建。不要通过清空报告消除问题。
- 脚本检查文字存在性、图片字节和结构，不判断论文结论、不保证文字在框内，也不能单凭 PDF 图片数量确认每个像素。人工或多模态复核记录应附页码、对象、预期、实际、处置和复查结论。更新模板时重跑 inspect，保持证据 ID，重选布局后重新导出。

## 好效果

本地用一份 4:3 空白模板、两页合成排版样例和独立测试图片做功能验证。新建后再修改第 2 页标题，分别通过 LibreOffice 导出，两轮计划、PPTX、PDF 均为 2 页。将修改稿故意与旧 PDF 配对时检查器报告导出件过期和第 2 页标题差异。换新目录重新导出后两项告警消失。该试验只覆盖结构与导出回归。三组正式案例的正确性、耗时和相对基础 Agent 的增益由平台在相同条件下测定，暂无对照分数。


## 第二版复核

加入独立的成稿与渲染核验。用两页合成稿和 PowerPoint 导出的 PDF 检查原生表格、数字、讲者提示与主题关系。交换预期行标签后，即使两个数字仍在同一页，核验仍会指出对应关系需要复查。测试只覆盖核验模块，不代表正式案例增益。


## 第三版功能与对照

用两页合成汇报和真实 LibreOffice 导出件测试。正确稿两页通过，定位一处标题对象修改。负对照同时改动时间上限、模板版式名、原文引句、保护范围与旧文案名单，五类问题均被提示。另用三页合成稿写入图表、表格和 PDF 裁图，定点换数后图表从 4.2 更新为 4.8，独立表格仍为 4.2。这个测试只验证编辑隔离，实际改动须按要求同步关联对象。详见 VISUAL.md。以上均为本地合成验证，不能推算平台正式案例的得分或相对增益。
