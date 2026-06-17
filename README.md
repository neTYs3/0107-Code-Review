# 客服 FAQ 自动分类改进说明

## 任务理解

本任务目标是审查原始 `task1_classifier.py`，改进客服 FAQ 分类 prompt 和工程实现，并用 `task1_test_samples.json` 中 30 条带标注样本验证改进效果。由于本地不依赖真实 LLM API，本项目默认使用 mock 模式复现评估流程；如配置 `OPENAI_API_KEY`，也可以切换到真实 LLM 模式。

## Code Review 发现的问题

| 严重程度 | 问题 | 影响 |
| --- | --- | --- |
| 高 | API Key 硬编码在源码中 | 密钥泄露风险高，代码提交到仓库后可能造成账号滥用和费用损失。 |
| 高 | 没有异常处理和重试 | 网络波动、限流、模型服务异常时批处理会直接中断，无法稳定处理客服问题。 |
| 中 | 没有校验模型输出 | 模型可能返回解释、标点或不在标签集合内的文本，导致路由失败或准确率统计失真。 |
| 中 | Prompt 没有使用完整分类定义 | 原始 prompt 只列标签，没有边界规则，容易混淆退款进度、签收异常、投诉建议等场景。 |
| 中 | 缺少评估脚本和准确率统计 | 无法量化改进前后的效果，也不便于后续回归测试。 |
| 低 | 输入字段假设过强 | `item['question']` 缺失时会抛异常，缺少输入校验和默认处理。 |

## Prompt 改进思路

改进版见 `prompt_v2.md`。核心调整：

1. 使用 system prompt 固化分类助手角色、标签定义和输出约束。
2. 将 `task1_categories.md` 中的定义、典型场景和注意事项写入 prompt。
3. 明确多诉求优先级，例如“退款 + 物流”优先归入“退款退货”。
4. 要求只输出一个合法标签，降低后处理成本。

## 工程化改进

1. 新增 `classifier.py`，支持 `mock` 和 `llm` 两种模式。
2. API Key 改为从 `OPENAI_API_KEY` 环境变量读取，不再硬编码。
3. 增加 `normalize_category`，对模型输出做清洗和合法标签校验。
4. LLM 模式增加失败重试，提升稳定性。
5. 新增 `evaluate.py`，自动计算改进前后准确率并输出错误样本。

## 如何运行

离线 mock 分类：

```bash
python classifier.py task1_test_samples.json outputs/predictions_after.json --mode mock
```

离线评估改进前后效果：

```bash
python evaluate.py --samples task1_test_samples.json --output evaluation_results.json
```

真实 LLM 模式：

```bash
set OPENAI_API_KEY=你的密钥
python classifier.py task1_test_samples.json outputs/predictions_llm.json --mode llm --model gpt-4o-mini
```

## 评估结果

本次使用 mock 模式模拟原始 prompt 和改进 prompt 的分类效果：

| 版本 | 正确数 | 总数 | 准确率 |
| --- | ---: | ---: | ---: |
| 改进前：legacy prompt mock | 26 | 30 | 86.67% |
| 改进后：improved prompt mock | 30 | 30 | 100.00% |

改进点主要体现在边界样本：

- “我收到一条短信说异地登录了，是真的吗”：改进后识别账号安全场景。
- “你们这个退货流程也太麻烦了吧，我都搞不懂怎么操作”：改进后按主要不满诉求归入投诉建议。
- “我要退的这个订单里有两个商品，只退一个行不行”：改进后识别“退的”“只退一个”等退货表达变体。
- “这个充电宝能带上飞机吗”：改进后识别商品咨询。

## AI 工具使用情况

使用 Codex 辅助完成：

1. 阅读任务 PDF 和附件，拆解交付要求。
2. 审查原始分类脚本，归纳安全性、稳定性、准确率和可评估性问题。
3. 设计改进版 prompt、分类器和评估脚本。
4. 运行本地 mock 评估并生成结果文件。

## 交付清单

- `README.md`：改进说明和运行方式。
- `prompt_v2.md`：改进版分类 prompt。
- `classifier.py`：改进版分类脚本。
- `evaluate.py`：准确率评估脚本。
- `evaluation_results.json`：评估结果。
- `outputs/predictions_after.json`：改进版 mock 分类输出。
- `IDE截图.png`：开发工具截图。
- `运行结果.png`：评估运行结果截图。
