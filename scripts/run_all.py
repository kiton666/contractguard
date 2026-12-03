"""一键复现 ContractGuard 全部评测。

默认只跑零依赖链路：数据生成 → 解析 → hash/BM25 索引 → 检索与路由评测 → pytest。
加 --with-model 追加 BGE / Cross-Encoder 链路（需要 sentence-transformers，首次会下载模型）。

用法：
    python scripts/run_all.py
    python scripts/run_all.py --with-model
    python scripts/run_all.py --list
"""

from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"

FAST_STAGES = (
    ("生成合成数据", ["build_dataset.py"]),
    ("解析与切分校验", ["parse_contracts.py"]),
    ("构建 hash 向量索引", ["build_index.py"]),
    ("构建 BM25 索引", ["build_bm25.py"]),
    ("纯向量检索 baseline", ["evaluate_retrieval.py"]),
    ("向量 / BM25 / 混合对比", ["compare_retrieval.py"]),
    ("同义词扩展与 rerank", ["compare_rerank.py"]),
    ("生成改写问题集", ["build_paraphrase_set.py"]),
    ("合同范围与题型路由", ["evaluate_routing.py"]),
    ("真实 PDF 页码评测（hash，含门禁）", ["evaluate_pdf_qa.py", "--mode", "hash", "--gate"]),
)

MODEL_STAGES = (
    ("构建 BGE 索引", ["build_bge_index.py"]),
    ("hash vs BGE 检索", ["evaluate_bge.py"]),
    ("多跳 query decomposition", ["evaluate_decomposition.py"]),
    ("Cross-Encoder rerank", ["evaluate_cross_encoder.py"]),
    ("改写题检索对比", ["evaluate_paraphrase.py"]),
    ("原题回答评测（hash + CE）", ["evaluate_answers.py"]),
    ("原题回答评测（BGE）", ["evaluate_answers_bge.py"]),
    ("改写题回答评测", ["evaluate_answers_paraphrase.py"]),
    ("拒答阈值校准", ["evaluate_refusal_calibration.py"]),
    ("真实 PDF 页码评测（BGE，含门禁）", ["evaluate_pdf_qa.py", "--mode", "bge", "--gate"]),
)


def stage_argv(parts: list[str]) -> list[str]:
    return [sys.executable, str(SCRIPTS / parts[0]), *parts[1:]]


def run_stage(name: str, command: list[str]) -> float:
    print(f"\n== {name}", flush=True)
    started = time.perf_counter()
    code = subprocess.call(command, cwd=ROOT)
    elapsed = time.perf_counter() - started
    if code != 0:
        raise SystemExit(f"\n失败：{name}（退出码 {code}）")
    print(f"-- 用时 {elapsed:.1f} 秒", flush=True)
    return elapsed


def run_tests() -> float | None:
    if importlib.util.find_spec("pytest") is None:
        print("\n== 回归测试：未安装 pytest，跳过（pip install -r requirements.txt）", flush=True)
        return None
    return run_stage("回归测试", [sys.executable, "-m", "pytest", "-q", "tests"])


def main() -> None:
    parser = argparse.ArgumentParser(description="一键复现 ContractGuard 评测")
    parser.add_argument(
        "--with-model",
        action="store_true",
        help="追加 BGE / Cross-Encoder 链路（需要 sentence-transformers）",
    )
    parser.add_argument("--list", action="store_true", help="只列出将要运行的阶段")
    args = parser.parse_args()

    stages = FAST_STAGES + (MODEL_STAGES if args.with_model else ())
    if args.list:
        for number, (name, parts) in enumerate(stages, 1):
            print(f"{number:2d}. {name}  (python {' '.join(parts)})")
        return

    if args.with_model and importlib.util.find_spec("sentence_transformers") is None:
        raise SystemExit(
            "未安装 sentence-transformers。请先运行：\n"
            "  pip install -r requirements-bge.txt"
        )

    print(f"项目根目录：{ROOT}", flush=True)
    print(
        f"运行模式：{'完整（含 BGE / CE）' if args.with_model else '零依赖'}",
        flush=True,
    )
    if args.with_model:
        print("首次运行会下载 BGE 与 Cross-Encoder 模型，CPU 上耗时较长。", flush=True)

    timings: list[tuple[str, float | None]] = []
    for number, (name, parts) in enumerate(stages, 1):
        print(f"\n[{number}/{len(stages)}] {name}", flush=True)
        timings.append((name, run_stage(name, stage_argv(parts))))

    tests_elapsed = run_tests()
    timings.append(("回归测试", tests_elapsed))

    print("\n== 汇总", flush=True)
    for name, elapsed in timings:
        print(f"- {name}: {'跳过' if elapsed is None else f'{elapsed:.1f} 秒'}")
    total = sum(item for _, item in timings if item is not None)
    print(f"总耗时：{total:.1f} 秒", flush=True)


if __name__ == "__main__":
    main()
