# TODO

- [x] プロジェクト初期化（dir / docs / uv）
- [x] 生成スクリプト実装（src/generate.py）
- [x] 実行して .glb / .obj 出力
- [x] プレビュー PNG 生成（pyrender + EGL）
- [x] 座標調整・パーツ可視化チューニング

## 任意の次の一手
- [ ] 体や頭にうっすらクリーム色のグラデーションテクスチャを焼く
- [ ] 翼を「収納時」と「広げた時」の2バージョン用意
- [ ] Blender で取り込んでマテリアルを SubSurface Scattering に差し替え
- [ ] 360度回転 GIF / mp4 を生成

## v2: AI 画像→3D 経路（2026-05-14 開始）
- [x] Blender 4.5 LTS を WSL に展開（~/.local/share/blender、sudo 不要）
- [x] Tripo SDK を試す → クレジット未付与で断念、TRELLIS.2 に切替
- [x] gradio_client で microsoft/TRELLIS.2 のAPI確認、`src/trellis_generate.py` 実装
- [x] GitHub リポジトリ作成（public、Secret Scanning 有効、Pixarスクショは .gitignore）
- [ ] TRELLIS.2 で実生成（2画像比較）→ `out_v2/<label>/model.glb`
- [ ] 生成された .glb を Blender でプレビューレンダリング、`preview_*.png` を `out_v2/` に
- [ ] 良い方を `out/` に正規昇格、旧 `out/` は `out_v1_procedural/` に退避
- [ ] README.md にプロシージャル版と AI 版の使い分けを記述
