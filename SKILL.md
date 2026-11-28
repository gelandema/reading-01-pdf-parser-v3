---
name: weekly-skill
description: 面向“阅读01｜文献文档解析”的可执行 PDF 解析 Skill：从真实 case.json、task.md 和 PDF 提取带逐块来源的 Markdown、版面解析图及满足 output_contract 的 result.json，并校验阅读顺序、文本覆盖与失败状态。
---

# 阅读01｜文献文档解析

## 目标与边界

处理运行时的 `/input/case.json`、`/input/task.md` 和 `/input/` 中实际提供的 PDF，在 `/app/output` 生成：

- `paper.md`：保留观察到的块级原文；每个纳入块带 HTML-comment provenance；重复页眉页脚不进入正文。
- `parse-map.json`：含 `document/metadata/blocks/sections/tables/formulas/figures/references/boundary/run_status`。
- `result.json`：含正确的 `case_id`、`output_contract` 声明的全部字段、真实运行状态和产物路径。

只报告 PDF 中观察到的内容。不得从文件名、常识或示例补写标题、作者、章节、参考文献、表格单元格或公式。示例夹具不是正式案例答案。

## 执行流程

1. 阅读 `case.json` 和 `task.md`，确认 `case_id` 与 `output_contract`；定位实际 PDF，不能假定固定文件名。
2. 以本 Skill 目录为 `SKILL_DIR` 执行：

   ```bash
   python "$SKILL_DIR/resources/pdf_parse.py" \
     --pdf "/input/实际文件.pdf" \
     --case /input/case.json \
     --task /input/task.md \
     --outdir /app/output
   ```

   Windows 下使用对应的 Python 与路径语法。解析器优先使用可选 PyMuPDF；不可导入时调用 `pdftotext -bbox-layout`。不得为了解析访问网络或安装依赖。

3. 读取 `parse-map.json` 的 `run_status`、`document.ocr`、`boundary` 和 `result.json` 的 `unresolved_contract_fields`。`partial` 不是成功；必须保留未决页和字段。
4. 执行独立校验：

   ```bash
   python "$SKILL_DIR/resources/verify_parse.py" \
     --outdir /app/output --case /input/case.json
   ```

   只有输出 `VERIFY PASS` 才可交付。失败时修复实际产物或保留诚实的 `partial/failed`，不得删除校验规则或伪造成功。
5. 对照任务检查输出契约和未决项。不要用手工编写的内容覆盖可复现解析结果。

## 内容规则

- **原文**：块文本不做大小写、Unicode、标点或术语规范化。fitz 后端从字符重建块；bbox 回退仅重建词间空格和换行，并在 warnings 明示。
- **版面**：检测文本层、页尺寸、单双栏、跨栏块、阅读顺序及跨页重复页眉页脚。被排除的页眉页脚仍完整留在 `blocks`。
- **表格**：仅用 `fitz.find_tables`，或旧版 fitz 下可选 pdfplumber；保留原始行和 `null` 单元格，不猜格子。
- **公式**：候选公式保存原文字符串；没有直接支持时 `latex` 必须为 `null`。
- **元数据/章节/参考文献**：只能来自观察到的页面文本。标题是候选，参考文献保留观察块粒度。
- **OCR**：本脚本不执行 OCR。无文本层页列入 `document.ocr.pages`，状态至多为 `partial`。
- **契约**：已知字段绑定到解析数据；声明了 `source`/`source_path`/`json_pointer` 的字段只从指定解析路径取值。未知或不可解析字段为 `null`，并触发 `partial`。

详细约束见 `resources/rules/extraction-rules.md`。结构定义见 `resources/schemas/`。
