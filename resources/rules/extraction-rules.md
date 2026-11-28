# 提取与诚实性规则

## 1. 观察值与推断值分离

- 块文本、原生表格单元格、页尺寸和图像清单是后端观察值。
- 栏、阅读顺序、页眉页脚、标题候选、章节和公式候选是确定性启发式推断，必须保留来源块。
- 不从文件名、任务措辞、示例输出或常识生成文献事实。
- `metadata.title_block_id`、章节 `block_id`、参考文献 `block_id` 和公式 `block_id` 必须能回指原文。

## 2. 原文与覆盖

- 不以清洗后的字符串覆盖块文本；空白折叠指纹仅用于重复页眉页脚比较。
- 纳入 `paper.md` 的每个块恰好出现一次，顺序与 `order` 一致，文本逐字符一致。
- provenance 是 `<!-- provenance: {单行JSON} -->`，至少含 `block_id/page/bbox/kind/column/order/source`。
- 重复页眉页脚可从 Markdown 正文省略，但必须在 `blocks` 保留原文、位置与 `exclusion_reason`。
- 校验器拒绝额外正文、改字、重复、遗漏、未知来源 ID 和来源字段不一致。

## 3. 表格、公式和图

- 表格 `rows` 直接保存 `fitz.find_tables().extract()` 或 `pdfplumber.find_tables().extract()` 的结果。
- 不把 `null` 单元格替换为空字符串，不根据列数补单元格，不跨页拼接猜测。
- 公式候选保存观察行，`latex` 默认为 `null`。只有未来存在直接、可审计的来源时才可填 LaTeX，并设置 `latex_source="direct"`。
- 图像是后端观察到的图像清单；没有观察图题时 `caption=null`。空列表不证明文献没有相应对象。

## 4. 状态与 OCR

- `success`：有正文块、无运行错误、无 OCR 未决页、无未决契约字段，并通过校验。
- `partial`：部分页/字段可交付，但存在 OCR 需求、提取错误或契约未决项。
- `failed`：没有可纳入正文且存在致命错误；仍需尽量写出三份产物。
- `document.ocr.pages` 列出无观察文本层页；不得把“没有文字”自动解释为“空白页”。
- `partial` 的进程可以在产物成功写入后退出 0，但交付时必须显式报告部分完成。

## 5. 结果契约

- `result.json` 必须含 `case_id` 和案例 `output_contract` 的每个字段，即使未决值为 `null`。
- 显式来源路径只允许在解析上下文内解析，不执行表达式、不读取任意路径。
- 未知名称不以任务文本或示例值填充；加入 `unresolved_contract_fields` 并降为 `partial`。
- `result.status` 必须与 `parse-map.run_status.status` 一致。
- 示例只能针对合成夹具，并明确标记“示例/示意”；不得作为正式案例的预制答案。
