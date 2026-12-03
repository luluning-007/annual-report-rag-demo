# 评测说明与复现

## 固定设置

- 数据：澜起科技 2022、2023、2024 年年报，合计 715 个 PDF 页；公开来源见 [`data/sources.csv`](../data/sources.csv)。
- 问题：[`eval/questions.json`](../eval/questions.json) 共十道。前九道可回答，涵盖数值、符号、报表口径、跨年计算、文字解释和 DDR5 进展；第十道是仅凭三份年报无法回答的拒答题。
- 检索：每组截取 Top 1、Top 3、Top 5；同一题目、同一批必要事实、同一个事实命中判定口径。
- 金标：前九题拆成 15 个必要事实。只有片段实际包含指定年份、指标和对应内容才计命中；只命中页码不算。等价年报出处可接受。
- 指标：Micro Recall@K = Top K 中已命中必要事实数 / 15；Macro Recall@K = 九道题各自事实召回率的平均；完整证据率@K = 全部必要事实均在 Top K 的题数 / 9。
- 生成回答的正确率和引用支持率**不包含在上述数字内**；A 组无检索，不计算 Recall@K；第十题拒答单列。

## 结果与原始排名

[`eval/fact_ranks.csv`](../eval/fact_ranks.csv)逐行保留 15 个事实在 B/C1/C2/C3 中首次命中的排名，`0` 表示未在前五命中。运行 `python eval/score.py` 可重新计算 [`eval/metrics.csv`](../eval/metrics.csv)。这会验证公开表格与逐事实记录一致，不会重新跑 PDF 解析或模型。

| 方法 | Micro Recall@5 | Macro Recall@5 | 完整证据题数 |
| --- | ---: | ---: | ---: |
| B | 10/15 = 66.7% | 66.7% | 5/9 |
| C1 | 13/15 = 86.7% | 88.9% | 7/9 |
| C2 | 14/15 = 93.3% | 94.4% | 8/9 |
| C3 | 13/15 = 86.7% | 83.3% | 7/9 |

如需从年报原文重跑检索：下载三份 PDF 到 `data/raw/{year}.pdf`；安装 `requirements.txt`，额外运行 C3 时安装 `requirements-embedding.txt`；依次运行 `python src/extract_pages.py`、`python src/my_compare_batch.py`、`python src/my_embedding.py`。部分本地旧脚本依赖原始 Word 题单，公开版优先使用 `eval/questions.json`。向量模型首次下载和编码会较慢。

## 计算资源与限制

C3 本地运行使用预训练 BGE-small-zh-v1.5，512 维、2,337 条正文与表格记录、Windows CPU。记录中的首次语料向量构建约 100 秒，单题向量检索平均约 0.014 秒；不包含模型下载、模型加载或 DeepSeek 答案生成。模型没有训练，故无适用的训练随机种子。传统 BM25 与规则重排同样无训练阶段。

这是一组开发题，不是独立留出测试；样本量小、题目集中在一家公司。对其他行业、公司和 PDF 版式的效果仍需验证。
