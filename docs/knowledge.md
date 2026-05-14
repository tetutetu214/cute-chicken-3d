# 知見

## なぜ trimesh か
- `pip install trimesh` だけで完結し、Blender や GPU 不要
- `trimesh.creation.icosphere/uv_sphere/cone/cylinder` がプリミティブを返す
- `mesh.visual.face_colors = [r,g,b,a]` で頂点カラー的に着色可能
- `trimesh.Scene([mesh1, mesh2, ...]).export("out.glb")` で glb 出力

## アニメ調「かわいい」のコツ（暫定）
- 顔の主張＝アニメ調の核。**目を大きく**＋**白目で覆って黒目を後ろに置く**と「ぱっちり」に見える
- 体は短足・丸胴で重心低く
- マットな単色（影なし）でも、頭/体/くちばしの**色対比**で立体感は出る

## ハマりポイント
1. **trimesh.visual の差し替え順序**: `mesh.visual.face_colors = ...` の後に `mesh.visual = TextureVisuals(...)` すると面カラーが消える。`ColorVisuals` と `TextureVisuals` は別物なので、glb 用と obj 用で別々のメッシュコピーを作ってそれぞれ visual を構築する。
2. **scipy が必要**: `trimesh.util.concatenate` は内部で scipy.sparse を使う。`uv add scipy` 必須。
3. **matplotlib の 3D は painter algorithm**: 重なる面が多いと描画順がデタラメになる。きちんとレンダしたいなら pyrender + EGL（`PYOPENGL_PLATFORM=egl`）が WSL ヘッドレスでも動く。
4. **パーツが頭に埋まる罠**: 目（球）を頭サーフェスに乗せるには、頭中心からの距離が頭半径と一致する点に置く必要がある。今回は `z_surface = head_cz + √(R² - dx² - dy²)` で算出。
5. **PBR の roughness で色が変わる**: roughness=0.85（マット）+ 強めライティングだと、赤やオレンジが彩度を失って肌色に見える。色付きパーツだけ roughness=0.65 に落として彩度を残した。
6. **トサカが見えない**: 頭頂は y≈2.2、当初コームを y=2.13 に置いていたら頭の中だった。y=2.32〜2.45 に上げてはっきり突き出すように。
7. **プレビューのフレームアウト**: 注視点を低めに置くと頭頂が切れる。`look_at` の target を y=1.30、カメラ位置も少し遠めにして全身＋トサカが収まるように。

## 学習済み概念
- 2026-05-13: PBR マテリアル（baseColorFactor / metallicFactor / roughnessFactor）の感覚、glTF / .glb のシーングラフ、Y-up vs Z-up の座標系変換、pyrender の EGL バックエンド
- 2026-05-14: 表面に毛羽立ちを出すには sin の合成だと縞模様になる。Perlin/Simplex（opensimplex）の 3D ノイズを FBM 重ねで vertex 法線方向に変位させると自然な羽毛感が出る。amplitude × frequency が「タフトの密度と高さ」を決める

## Piper 風キャラデザインの分解
- 大きな瞳: 「白目→琥珀リング→大きい黒瞳→白ハイライト」の4層。リングを薄く、黒瞳を主役に
- 全身ふわふわ: ノイズ変位を全面にかけ、顔面とお腹だけ mask で滑らかに残すと「赤ちゃん感」のコントラストが出る
- 種固有要素（Piper の黒い風切羽など）は鶏には流用しない。Piper は「鳥のカワイイの作り方」の手本としてだけ使う

