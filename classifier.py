#!/usr/bin/env python3
"""
Improved customer FAQ classifier.

The script supports two modes:
- mock: deterministic local classification for repeatable evaluation.
- llm: OpenAI-compatible chat completion, configured by environment variables.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


CATEGORIES = ["退款退货", "物流查询", "账号问题", "商品咨询", "投诉建议", "其他"]


SYSTEM_PROMPT = """你是电商客服工单分类助手。你的任务是把用户的一句话问题分到唯一客服组。

可选分类只能是：
- 退款退货：退款、退货、换货、取消退货、退货邮费、退款到账或退款进度。
- 物流查询：包裹位置、配送状态、签收异常、快递柜、修改派送地址、寄错地址。
- 账号问题：登录、密码、账号安全、账号冻结、绑定手机号、异地登录。
- 商品咨询：商品规格、材质、库存、尺码、价格、功能、是否可携带。
- 投诉建议：明确表达投诉、举报、服务不满、质量不满、建议功能或服务改进。
- 其他：寒暄、感谢、无意义符号、无法判断的问题。

判定规则：
1. 只能输出一个分类名称，不要解释。
2. 多个诉求同时出现时，按用户主要诉求分类；退款/退货相关诉求优先于物流查询。
3. “退款进度查询”属于“退款退货”，不是“物流查询”。
4. 具体质量不满或投诉诉求属于“投诉建议”；纯辱骂且没有具体诉求时属于“其他”。
5. 寒暄、感谢、问号等无业务内容属于“其他”。
"""


@dataclass(frozen=True)
class ClassificationResult:
    id: Any
    question: str
    predicted_category: str
    mode: str


def normalize_category(raw: str) -> str:
    """Return a valid category or fallback to other."""
    text = (raw or "").strip()
    text = re.sub(r"[。！？!?\s`'\"]+", "", text)
    for category in CATEGORIES:
        if text == category or category in text:
            return category
    return "其他"


def mock_classify(question: str) -> str:
    """Rule-based classifier used for offline evaluation and CI."""
    text = (question or "").strip()
    if not text:
        return "其他"

    no_business_patterns = ["你好", "谢谢", "好的", "嗯嗯", "？？？", "???"]
    if text in no_business_patterns or all(ch in "?？!！。." for ch in text):
        return "其他"

    refund_terms = ["退货", "退款", "换货", "退掉", "退款到账", "取消退货", "退的", "邮费谁出"]
    logistics_terms = [
        "快递",
        "物流",
        "包裹",
        "签收",
        "配送",
        "派送",
        "快递柜",
        "寄错",
        "地址",
    ]
    account_terms = ["密码", "账号", "登录", "手机号", "冻结", "绑定", "异地登录", "安全"]
    product_terms = [
        "支持",
        "尺码",
        "码",
        "材质",
        "真皮",
        "硅胶",
        "塑料",
        "有",
        "库存",
        "降噪",
        "飞机",
        "充电宝",
    ]
    complaint_terms = ["投诉", "举报", "态度太差", "质量有问题", "破质量", "建议", "太麻烦"]

    # Refund intent comes first because the category guide explicitly says
    # refund progress and mixed refund/logistics questions belong to refund.
    if any(term in text for term in refund_terms):
        if "太麻烦" in text and "流程" in text:
            return "投诉建议"
        return "退款退货"
    if any(term in text for term in complaint_terms):
        return "投诉建议"
    if any(term in text for term in logistics_terms):
        return "物流查询"
    if any(term in text for term in account_terms):
        return "账号问题"
    if any(term in text for term in product_terms):
        return "商品咨询"
    return "其他"


def llm_classify(question: str, model: str, max_retries: int = 2) -> str:
    """Classify with OpenAI-compatible API and defensive retries."""
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("openai package is not installed; use --mode mock") from exc

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is required in llm mode")

    client = OpenAI(api_key=api_key, base_url=os.getenv("OPENAI_BASE_URL") or None)
    last_error: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": f"用户问题：{question}"},
                ],
                temperature=0,
            )
            raw = response.choices[0].message.content or ""
            return normalize_category(raw)
        except Exception as exc:  # API clients raise several provider-specific errors.
            last_error = exc
            if attempt < max_retries:
                time.sleep(0.5 * (attempt + 1))

    raise RuntimeError(f"LLM classification failed after retries: {last_error}")


def classify_question(question: str, mode: str = "mock", model: str = "gpt-4o-mini") -> str:
    if mode == "mock":
        return mock_classify(question)
    if mode == "llm":
        return llm_classify(question, model=model)
    raise ValueError(f"unsupported mode: {mode}")


def load_items(input_file: Path) -> list[dict[str, Any]]:
    with input_file.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError("input file must contain a JSON array")
    return data


def batch_classify(items: Iterable[dict[str, Any]], mode: str, model: str) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for index, item in enumerate(items, start=1):
        question = str(item.get("question", ""))
        predicted = classify_question(question, mode=mode, model=model)
        results.append(
            ClassificationResult(
                id=item.get("id", index),
                question=question,
                predicted_category=predicted,
                mode=mode,
            ).__dict__
        )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Classify customer FAQ questions.")
    parser.add_argument("input_file", type=Path)
    parser.add_argument("output_file", type=Path)
    parser.add_argument("--mode", choices=["mock", "llm"], default="mock")
    parser.add_argument("--model", default=os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    args = parser.parse_args()

    items = load_items(args.input_file)
    results = batch_classify(items, mode=args.mode, model=args.model)
    args.output_file.parent.mkdir(parents=True, exist_ok=True)
    args.output_file.write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"分类完成，共处理 {len(results)} 条问题，模式：{args.mode}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
