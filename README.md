# cute-chicken-3d

Pixar『Piper（ハジメテノウミ）』のシギ雛のような **「もふもふ・ぱっちり・ぽってり」** をニワトリ3Dキャラクターに移植するプロジェクト。

## 2つの実装

### v1: 手続き的生成（`src/generate.py`）
- `trimesh` で球/楕円体プリミティブを合成
- OpenSimplex ノイズで頂点を法線方向に変位させて羽毛感を出す
- GPU 不要、`uv run python -m src.generate` で 1 秒以内に `.glb` 出力
- ✅ 軽量・即時・パラメータ調整可能
- ❌ 繊細な造形は原理的に限界

### v2: AI 画像→3D（`src/trellis_generate.py`）
- Hugging Face Spaces の **VAST-AI/TripoSG**（MIT、無料、Zero-GPU）に gradio_client で投入
- 参考画像 1 枚から `.glb` を生成
- ✅ 高品質な造形が得られる
- ❌ HF Zero-GPU の匿名利用は 120 秒上限（`num_inference_steps=20` 程度で運用）

## ディレクトリ

```
cute-chicken-3d/
├── src/
│   ├── generate.py          # v1: trimeshベースの手続き生成
│   ├── preview.py           # pyrender(EGL)で .glb を PNG プレビュー
│   └── trellis_generate.py  # v2: HF Spaces で画像→3D
├── out/                     # v1 の出力
├── out_v2/                  # v2 の出力（labelごとに分割）
└── docs/
    ├── plan.md              # 計画・スタイルガイド
    ├── spec.md              # 仕様
    ├── todo.md              # 進捗
    └── knowledge.md         # 知見・ハマりポイント
```

## セットアップ

```bash
# Python 環境
uv sync
```

`.env` は `~/.secrets/cute-chicken-3d.env` を参照（Git にはあげない）。

## 実行

### v1（手続き生成）
```bash
uv run python -m src.generate          # .glb / .obj を out/ に出力
uv run python -m src.preview            # preview_3q/front/side.png を out/ に出力
```

### v2（AI 画像→3D）
```bash
uv run python -m src.trellis_generate   # out_v2/<label>/model.glb を生成
```

入力画像は `src/trellis_generate.py` の `INPUTS` を編集して指定。

## ライセンス

- リポジトリ全体: 検討中
- v2 のモデル: VAST-AI/TripoSG（MIT）

## 版権について

Pixar『Piper』の参考スクリーンショットは版権保護のため `.gitignore` で Git から除外しています（ローカル `docs/` 配下にのみ存在）。
