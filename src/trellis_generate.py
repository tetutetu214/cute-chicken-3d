"""VAST-AI/TripoSG (Hugging Face Spaces) で画像→3D生成。

完全無料・MITライセンス・ローカルGPU不要。
匿名Zero-GPUの120秒制限内で動かすため num_inference_steps=20 に絞る。

実行: uv run python -m src.trellis_generate
"""

from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

from gradio_client import Client, handle_file

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "out_v2"
SPACE = "VAST-AI/TripoSG"  # MIT、Tripo 研究版、軽量

# 投入する2枚: Pixar参考画像（もふもふ感重視）と既存ニワトリ（形状重視）
INPUTS: list[tuple[str, Path]] = [
    (
        "from_pixar_piper",
        PROJECT_ROOT / "docs" / "スクリーンショット 2026-05-14 000041.png",
    ),
    (
        "from_existing_chicken",
        PROJECT_ROOT / "out" / "preview_3q.png",
    ),
]


def generate_one(client: Client, label: str, image_path: Path) -> Path | None:
    """1画像を3Dに変換し .glb を out_v2/<label>/ に保存して返す。"""
    print(f"\n=== {label}: {image_path.name} ===")

    # ステップ1: セッション初期化
    print("  [1/3] start_session...")
    client.predict(api_name="/start_session")

    # ステップ2: 背景除去（segmentation）
    print("  [2/3] run_segmentation...")
    seg = client.predict(
        image=handle_file(str(image_path)),
        api_name="/run_segmentation",
    )
    # 結果はFileDataだがpathが返るので Image dictとして渡すには path 指定で再アップロード
    seg_path = seg["path"] if isinstance(seg, dict) and "path" in seg else seg

    # ステップ3: image_to_3d（最重要・最重い）
    print("  [3/3] image_to_3d (steps=20 で軽量化)")
    t0 = time.time()
    glb_path = client.predict(
        image=handle_file(str(seg_path)),
        seed=0,
        num_inference_steps=20,  # 高速化（既定50→20）
        guidance_scale=7.0,
        simplify=True,
        target_face_num=100000,
        api_name="/image_to_3d",
    )
    elapsed = time.time() - t0
    print(f"      生成完了({elapsed:.1f}秒)")

    glb_src = Path(glb_path["path"] if isinstance(glb_path, dict) else glb_path)
    if not glb_src.exists():
        print(f"  !! 生成された.glbが見つからない: {glb_src}")
        return None

    out_dir = OUTPUT_DIR / label
    out_dir.mkdir(parents=True, exist_ok=True)
    glb_dst = out_dir / "model.glb"
    shutil.copy2(glb_src, glb_dst)
    print(f"  -> {glb_dst} ({glb_dst.stat().st_size / 1024:.1f} KB)")
    return glb_dst


def main() -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    print(f"Space: {SPACE}")
    print("Connecting...")
    client = Client(SPACE)
    print("Connected.")

    results: dict[str, Path | None] = {}
    for label, image_path in INPUTS:
        if not image_path.exists():
            print(f"!! 入力画像が見つからない: {image_path}", file=sys.stderr)
            results[label] = None
            continue
        try:
            results[label] = generate_one(client, label, image_path)
        except Exception as exc:  # noqa: BLE001
            print(f"!! {label} 失敗: {type(exc).__name__}: {exc}", file=sys.stderr)
            results[label] = None

    print("\n=== 結果 ===")
    for label, path in results.items():
        status = f"OK {path}" if path else "FAILED"
        print(f"  {label}: {status}")


if __name__ == "__main__":
    main()
