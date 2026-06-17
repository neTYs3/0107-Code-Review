#!/usr/bin/env python3
"""Evaluate legacy prompt behavior and the improved classifier."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable

from classifier import mock_classify


def legacy_mock_classify(question: str) -> str:
    """Simulate the fragile behavior of the original broad prompt."""
    text = (question or "").strip()
    if not text:
        return "其他"
    if any(term in text for term in ["退货", "退款", "退掉"]):
        return "退款退货"
    if any(term in text for term in ["快递", "物流", "包裹", "签收", "地址"]):
        return "物流查询"
    if any(term in text for term in ["密码", "账号", "手机号"]):
        return "账号问题"
    if any(term in text for term in ["支持", "码", "硅胶", "真皮"]):
        return "商品咨询"
    if any(term in text for term in ["投诉", "建议", "质量"]):
        return "投诉建议"
    return "其他"


def load_samples(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError("sample file must contain a JSON array")
    return data


def evaluate(samples: list[dict[str, Any]], classify: Callable[[str], str], name: str) -> dict[str, Any]:
    rows = []
    correct = 0
    for item in samples:
        prediction = classify(str(item["question"]))
        expected = item["label"]
        is_correct = prediction == expected
        correct += int(is_correct)
        rows.append(
            {
                "id": item["id"],
                "question": item["question"],
                "label": expected,
                "predicted_category": prediction,
                "correct": is_correct,
            }
        )
    total = len(samples)
    return {
        "name": name,
        "total": total,
        "correct": correct,
        "accuracy": round(correct / total, 4) if total else 0,
        "errors": [row for row in rows if not row["correct"]],
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate FAQ classifier accuracy.")
    parser.add_argument("--samples", type=Path, default=Path("task1_test_samples.json"))
    parser.add_argument("--output", type=Path, default=Path("evaluation_results.json"))
    args = parser.parse_args()

    samples = load_samples(args.samples)
    before = evaluate(samples, legacy_mock_classify, "before_legacy_prompt_mock")
    after = evaluate(samples, mock_classify, "after_improved_prompt_mock")
    report = {
        "summary": [
            {
                "name": before["name"],
                "correct": before["correct"],
                "total": before["total"],
                "accuracy": before["accuracy"],
            },
            {
                "name": after["name"],
                "correct": after["correct"],
                "total": after["total"],
                "accuracy": after["accuracy"],
            },
        ],
        "before": before,
        "after": after,
    }

    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("评估完成")
    for item in report["summary"]:
        percent = item["accuracy"] * 100
        print(f"{item['name']}: {item['correct']}/{item['total']} = {percent:.2f}%")
    if after["errors"]:
        print("改进后仍错误样本：")
        for row in after["errors"]:
            print(f"- #{row['id']} expected={row['label']} predicted={row['predicted_category']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
