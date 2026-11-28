# 阅读01｜文献文档解析 Skill

这是一个可执行、标准库优先的 Harbor Skill。它把**实际 PDF** 转成带逐块来源的 `paper.md`、结构化 `parse-map.json` 和满足动态字段契约的 `result.json`，并提供独立校验器。仓库不包含正式案例答案，也不声明任何 benchmark 分数。

## 文件

```text
SKILL.md
README.md
resources/
  pdf_parse.py                 # 实际 PDF 解析 CLI
  verify_parse.py              # 结构、来源、覆盖与诚实状态校验
  selftest.py                  # 纯标准库合成夹具测试
  examples/
    synthetic_fixture.txt      # 示例/示意文本块，不是 PDF 答案
    example_case.json          # 示例/示意契约
    example_task.md            # 示例/示意任务
    example_result.json        # 示例/示意输出，不是正式案例结果
  rules/extraction-rules.md
  schemas/parse-map.schema.json
  schemas/result.schema.json
```

全部源文件为 UTF-8 文本；无需网络、凭据、GitHub 或提交操作。

## 运行要求

- Python 3.8+；核心分析、输出、校验和自测只用标准库。
- 实际 PDF 解析需要以下至少一种后端：
  - 可选 **PyMuPDF (`fitz`)**：字符级文本、字体、图像及可用时的原生表格；
  - 或系统可执行的 **`pdftotext`**：以 `-bbox-layout -enc UTF-8` 解析 XHTML。
- 旧版 fitz 没有 `find_tables` 时，如果已安装 **pdfplumber**，使用其原生表格结果。
- 脚本不集成 OCR，不把图片文字当成已观察文本。

## 实际案例命令

```bash
python resources/pdf_parse.py \
  --pdf /input/实际提供的文件.pdf \
  --case /input/case.json \
  --task /input/task.md \
  --outdir /app/output

python resources/verify_parse.py \
  --outdir /app/output \
  --case /input/case.json
```

`pdf_parse.py` 在成功写入产物（包括 `partial`）时退出 0，在无法完成后端解析时尽量写出 `failed` 产物并退出 1。退出码不能代替状态检查；应同时读取 `result.json` 并运行校验器。

### 输出契约

`case_id` 始终写入。`output_contract` 支持：

- 直接对象：`{"title": {"type": "string"}, "tables": {"type": "array"}}`；
- JSON Schema 风格：`{"properties": {...}}`；
- `{"fields": {...}}` 或字段列表（字符串，或带 `name`/`field`/`key` 的对象）。

内置字段名可绑定标题、作者、摘要、页数、块、章节、表格、公式、图、参考文献、产物路径和状态等。字段规格可用 `source`、`source_path` 或 `json_pointer` 显式指向解析数据，例如：

```json
{
  "_notice": "示例/示意：仅展示字段绑定，不是正式案例结果",
  "output_contract": {
    "article_title": {"source": "metadata.title"},
    "native_tables": {"source": "tables"}
  }
}
```

未知名称或缺失来源的字段写为 `null`，列入 `unresolved_contract_fields`，状态降为 `partial`；脚本不根据字段名编造值。

## 解析行为

1. **文本层与页**：记录页数、页尺寸、有文本页和无文本页。无文本层页进入 OCR 未决列表，不能标记完全成功。
2. **逐块文本**：fitz 使用 `rawdict` 的字符；fallback 保留每个 word 的文本，仅重建词间空格和行间换行。后者不声称保留原始物理空白。
3. **页眉页脚**：页面上/下 12% 区域内、跨页重复的比较指纹用于分类。指纹只用于比较，原文不改动；排除块仍在 `parse-map.json`。
4. **双栏与顺序**：根据水平间隔识别左右栏，跨栏块切断分栏带；带内先左栏后右栏，栏内按纵坐标。单栏按纵、横坐标。
5. **章节/元数据/参考文献**：章节来自编号或常见标题的观察文本；标题来自首页显著文本候选；参考文献从观察到的 References/参考文献标题之后按块保留。未观察字段为空，不猜测。
6. **表格与图**：表格行直接来自原生检测器，单元格 `null` 不补齐；fitz 图像清单不含编造图题。fallback 的图表能力限制写入 warnings/boundary。
7. **公式**：只用保守字符启发式生成候选，保留原文，`latex=null`；没有隐式公式转换。
8. **来源与覆盖**：`paper.md` 的每个正文块有单行 JSON provenance 注释，包含块 ID、页、bbox、类型、栏、顺序和后端。校验器按顺序精确比较块文本，而非只检查非空。

## 自测

在本目录运行：

```powershell
python resources/selftest.py
```

跨平台命令相同。

测试在 `resources/` 内创建并自动删除临时目录，读取两页双栏的合成**文本块**夹具，实际调用生产输出函数与独立校验器。它覆盖：两页栏序、重复页眉页脚移除与原文留存、provenance 数量、观察标题、公式 `latex=null`、契约完整性、成功状态、校验通过，以及“清空单字段却伪报成功”必须被拒绝。它不需要 fitz、pdftotext、pdfplumber 或真实 PDF。

## 已知限制

- 复杂跨栏布局、浮动图注、脚注、纵向文本和多栏超过两栏时，几何启发式可能需要人工复核。
- 页码逐页变化时不属于“完全重复指纹”，不会仅靠此规则自动删除。
- bbox fallback 的空白是重建值；它不能提供可靠的字体、原生表格或图像清单。
- 标题、公式和章节均可能漏检或误检，因此保留来源及 `boundary.inferred`；参考文献不擅自拆成单条。
- 无 OCR 集成，扫描页会保留为明确的 `partial`，而不是空文本成功。
- 动态契约无法用一个静态 JSON Schema 穷举；`verify_parse.py --case` 会逐字段检查实际案例。
