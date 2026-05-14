"""Tripo AI で「もふもふニワトリ」3Dモデルを生成する。

- image_to_model: Pixar『Piper』参考スクショから（雛のシルエット重視）
- text_to_model:  プロンプトから（ニワトリ要素確実版）
を並列実行し、out_v2/ 配下に保存して比較できるようにする。

実行: uv run python -m src.tripo_generate
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from tripo3d import TripoClient
from tripo3d.models import TaskStatus

# シークレットは ~/.secrets/ から読み込む（リポジトリ外）
load_dotenv(Path.home() / ".secrets" / "cute-chicken-3d.env")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REFERENCE_IMAGE = PROJECT_ROOT / "docs" / "スクリーンショット 2026-05-14 000041.png"
OUTPUT_DIR = PROJECT_ROOT / "out_v2"
MODEL_VERSION = "v3.1-20260211"  # 2026/02 リリースの最新モデル


async def run_image_pipeline(client: TripoClient) -> tuple[str, "object"]:
    """参考画像をそのまま image-to-3D に投げる。"""
    task_id = await client.image_to_model(
        image=str(REFERENCE_IMAGE),
        model_version=MODEL_VERSION,
        geometry_quality="detailed",
        texture_quality="detailed",
        texture_alignment="original_image",
        pbr=True,
        auto_size=True,
        enable_image_autofix=True,  # 背景除去等の自動補正
    )
    print(f"[image] task_id={task_id}")
    task = await client.wait_for_task(task_id, verbose=True)
    return task_id, task


async def run_text_pipeline(client: TripoClient) -> tuple[str, "object"]:
    """テキストプロンプトで「ニワトリ要素入り」を確実に出す。"""
    prompt = (
        "Cute chibi baby chicken character, Pixar style, "
        "plump round fluffy body covered in soft white feathers with subtle gray shading, "
        "very large shiny black eyes with orange iris ring, "
        "small red comb on head, small red wattle under chin, "
        "tiny yellow beak, short yellow legs, "
        "kawaii 3D character, smooth toy-like surface, big head small body, "
        "soft studio lighting"
    )
    negative = "realistic photo, scary, ugly, sharp edges, weapon, dark, gore"
    task_id = await client.text_to_model(
        prompt=prompt,
        negative_prompt=negative,
        model_version=MODEL_VERSION,
        geometry_quality="detailed",
        texture_quality="detailed",
        pbr=True,
        auto_size=True,
    )
    print(f"[text]  task_id={task_id}")
    task = await client.wait_for_task(task_id, verbose=True)
    return task_id, task


async def main() -> None:
    if not os.getenv("TRIPO_API_KEY"):
        raise RuntimeError("TRIPO_API_KEY が読み込まれていません")
    if not REFERENCE_IMAGE.exists():
        raise FileNotFoundError(REFERENCE_IMAGE)
    OUTPUT_DIR.mkdir(exist_ok=True)

    async with TripoClient() as client:
        balance_before = await client.get_balance()
        print(f"残高(開始): {balance_before}")

        # 並列実行
        (image_id, image_task), (text_id, text_task) = await asyncio.gather(
            run_image_pipeline(client),
            run_text_pipeline(client),
        )

        for label, task in [("from_image", image_task), ("from_text", text_task)]:
            out_subdir = OUTPUT_DIR / label
            out_subdir.mkdir(exist_ok=True)
            if task.status == TaskStatus.SUCCESS:
                files = await client.download_task_models(task, str(out_subdir))
                print(f"[{label}] OK -> {files}")
            else:
                print(f"[{label}] FAILED status={task.status}")

        balance_after = await client.get_balance()
        print(f"残高(終了): {balance_after}")
        print(f"消費: {balance_before} - {balance_after}")


if __name__ == "__main__":
    asyncio.run(main())
