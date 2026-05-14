"""PIXAR風の白いかわいいニワトリ3Dモデルを手続き的に生成する。

trimesh で球・楕円体・円錐・円柱を組み合わせて1体のメッシュ群を作り、
.glb（PBRマテリアル付き）と .obj（頂点カラー）にエクスポートする。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh
from trimesh.visual.color import ColorVisuals
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals

OUT_DIR = Path(__file__).resolve().parent.parent / "out"

# 各パーツのベースカラー（0-1 正規化、RGBA）
WHITE = np.array([0.97, 0.97, 0.97, 1.0])
SOFT_GREY = np.array([0.86, 0.88, 0.90, 1.0])  # うっすらグレーがかった白（背中・頭頂用）
ORANGE = np.array([1.00, 0.62, 0.18, 1.0])  # 強めのオレンジ（くちばし・足）
RED = np.array([0.85, 0.14, 0.20, 1.0])     # 強めの赤（トサカ・肉垂）
EYE_WHITE = np.array([1.00, 1.00, 1.00, 1.0])
EYE_BLACK = np.array([0.04, 0.03, 0.03, 1.0])
HIGHLIGHT = np.array([1.00, 1.00, 1.00, 1.0])
IRIS_ORANGE = np.array([1.00, 0.52, 0.08, 1.0])  # Piper 風の鮮やかオレンジ虹彩

Part = tuple[trimesh.Trimesh, np.ndarray]


def ellipsoid(scale_xyz: tuple[float, float, float],
              center: tuple[float, float, float],
              subdivisions: int = 3) -> trimesh.Trimesh:
    """球をスケールして楕円体にする（色は呼び出し側で設定）。"""
    sphere = trimesh.creation.icosphere(subdivisions=subdivisions, radius=1.0)
    sx, sy, sz = scale_xyz
    sphere.apply_transform(np.diag([sx, sy, sz, 1.0]))
    sphere.apply_translation(center)
    return sphere


def displace_with_noise(mesh: trimesh.Trimesh,
                        amplitude: float = 0.05,
                        frequency: float = 18.0,
                        octaves: int = 4,
                        bump_bias: float = 0.4,
                        seed: int = 0,
                        mask_fn=None) -> trimesh.Trimesh:
    """頂点を法線方向に Perlin/Simplex ノイズで変位させて「ふわふわ」表面を作る。

    sin 合成ではなく opensimplex の 3D noise を使うことで縞模様にならない自然な凹凸を作る。
    octaves: 倍々の周波数で重ねる回数（FBM 風）
    bump_bias: 0〜1。値を正側にバイアスして凹みを浅くし、膨らみ多めの「タフト」感に
    """
    from opensimplex import OpenSimplex
    verts = mesh.vertices.copy()
    n_verts = len(verts)

    # FBM (Fractal Brownian Motion): 倍々の周波数 + 1/2 ずつの振幅
    noise = np.zeros(n_verts)
    amp = 1.0
    freq = 1.0
    total_amp = 0.0
    for o in range(octaves):
        simplex = OpenSimplex(seed=seed + o * 17)
        f = frequency * freq
        # ベクトル化されてないので np.vectorize でも遅い。Python ループでOK（10万頂点でも数秒）
        layer = np.array([simplex.noise3(v[0] * f, v[1] * f, v[2] * f)
                          for v in verts])
        noise += amp * layer
        total_amp += amp
        amp *= 0.5
        freq *= 2.0
    noise /= total_amp  # -1 〜 1 に正規化

    # 凹み（負側）を浅く
    noise = np.where(noise < 0, noise * (1.0 - bump_bias), noise)

    normals = mesh.vertex_normals.copy()
    displacement = noise[:, None] * normals * amplitude
    if mask_fn is not None:
        mask = np.array([mask_fn(v) for v in verts])
        displacement[~mask] = 0.0
    new_verts = verts + displacement
    out = trimesh.Trimesh(vertices=new_verts, faces=mesh.faces.copy(),
                          process=False)
    return out


def sphere_at(radius: float,
              center: tuple[float, float, float],
              subdivisions: int = 3) -> trimesh.Trimesh:
    s = trimesh.creation.icosphere(subdivisions=subdivisions, radius=radius)
    s.apply_translation(center)
    return s


def cone_forward(radius: float,
                 height: float,
                 center: tuple[float, float, float]) -> trimesh.Trimesh:
    """先端がZ+方向に伸びる円錐（くちばし用）。"""
    cone = trimesh.creation.cone(radius=radius, height=height, sections=32)
    # cone は底面 z=0、先端 z=h。中心を底面と先端の中点に揃えてから平行移動
    cone.apply_translation([0, 0, -height / 2.0])
    cone.apply_translation(center)
    return cone


def cylinder_vertical(radius: float,
                      height: float,
                      center: tuple[float, float, float]) -> trimesh.Trimesh:
    """Y軸方向に立った円柱（足用）。"""
    cyl = trimesh.creation.cylinder(radius=radius, height=height, sections=32)
    rot = trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0])
    cyl.apply_transform(rot)
    cyl.apply_translation(center)
    return cyl


def fluff_bumps_on_sphere(
    center: tuple[float, float, float],
    radius: float,
    count: int,
    *,
    scale_xyz: tuple[float, float, float] = (1.0, 1.0, 1.0),
    bump_radius_range: tuple[float, float] = (0.04, 0.07),
    theta_range: tuple[float, float] = (0.0, np.pi),
    phi_range: tuple[float, float] = (0.0, 2 * np.pi),
    seed: int = 0,
) -> list[trimesh.Trimesh]:
    """球（または楕円体）の表面に小さな白いふくらみを散らばせて毛羽立ちを表現する。

    theta は北極からの角度（0=Y+top, π=Y-bottom）、phi は XZ 平面まわりの角度。
    """
    rng = np.random.default_rng(seed)
    bumps: list[trimesh.Trimesh] = []
    sx, sy, sz = scale_xyz
    cx, cy, cz = center
    for _ in range(count):
        theta = rng.uniform(*theta_range)
        phi = rng.uniform(*phi_range)
        br = rng.uniform(*bump_radius_range)
        # 球面上の点（中心から半径の方向へ）。少しだけ外側に押し出して、bump を埋めすぎないようにする
        ox = np.sin(theta) * np.cos(phi) * sx * radius
        oy = np.cos(theta) * sy * radius
        oz = np.sin(theta) * np.sin(phi) * sz * radius
        # 法線方向の単位ベクトル（楕円体スケールを考慮した近似）
        normal = np.array([ox / max(sx, 1e-6), oy / max(sy, 1e-6), oz / max(sz, 1e-6)])
        n = np.linalg.norm(normal)
        if n > 1e-6:
            normal = normal / n
        else:
            normal = np.array([0.0, 1.0, 0.0])
        # bump 半径の半分だけ外側に押し出す（半埋まり）
        push = 0.45 * br
        pos = (cx + ox + normal[0] * push,
               cy + oy + normal[1] * push,
               cz + oz + normal[2] * push)
        sph = trimesh.creation.icosphere(subdivisions=2, radius=br)
        sph.apply_translation(pos)
        bumps.append(sph)
    return bumps


def build_chicken() -> list[Part]:
    """Pixar『Piper』のシギ雛のような「もふもふ・雛体型・ぱっちり瞳」をニワトリに移植する。

    座標系: 右手系、Y-up、Z+ が前面（顔の向き）、原点は両足の真ん中・地面 y=0

    v2 改良点:
      - 頭半径 0.55→0.68（雛体型: 頭が大きく見える）
      - 足長 0.30→0.22（短足で重心低く）
      - 体y中心 0.85→0.78（短足連動）
      - ノイズ amplitude 0.05→0.08, frequency 8→13（毛羽立ち強化）
      - 頭頂・背中に「タフト」（小球の毛束）を追加
      - 体上部に薄グレー混色（白一色脱出）
      - 目の虹彩を AMBER→IRIS_ORANGE（Piper参考）
    """
    parts: list[Part] = []

    # 足（短く）— y=0〜0.22
    leg_h = 0.22
    leg_top = leg_h
    for x in (-0.18, 0.18):
        parts.append((cylinder_vertical(0.075, leg_h, (x, leg_h / 2, 0.0)), ORANGE))

    # 体（白の卵型）— ぽってり、中心 y=0.78
    body_cy = 0.78
    body = ellipsoid((0.88, 0.58, 0.72), (0, body_cy, 0), subdivisions=6)
    body = displace_with_noise(
        body, amplitude=0.080, frequency=13.0, octaves=4, bump_bias=0.40, seed=7,
        # お腹（前面下半分）は滑らかに残して赤ちゃん感のコントラスト
        mask_fn=lambda v: not (v[2] > 0.25 and v[1] < body_cy),
    )
    parts.append((body, WHITE))

    # 体上部の「うっすらグレー」レイヤー（背中側、薄い楕円体を一回り小さく重ねる）
    # 立体感を出すための「シェーディング層」
    back_shade = ellipsoid((0.87, 0.40, 0.72), (0, body_cy + 0.18, -0.05), subdivisions=5)
    back_shade = displace_with_noise(
        back_shade, amplitude=0.075, frequency=14.0, octaves=4, bump_bias=0.45, seed=21,
        # 前面（お腹側）は除外して背中だけ
        mask_fn=lambda v: v[2] < 0.10,
    )
    parts.append((back_shade, SOFT_GREY))

    # 翼（楕円体、左右）— ふわふわ強化
    for x in (-0.82, 0.82):
        wing = ellipsoid((0.22, 0.42, 0.52), (x, body_cy + 0.08, 0.05), subdivisions=5)
        wing = displace_with_noise(
            wing, amplitude=0.075, frequency=13.0, octaves=4, bump_bias=0.40,
            seed=int(13 + abs(x) * 10),
        )
        parts.append((wing, WHITE))

    # 頭（雛体型なので大きく）— 半径 0.68、中心 y=1.55
    head_cy = 1.55
    head_r = 0.68
    head = sphere_at(head_r, (0, head_cy, 0.05), subdivisions=6)
    head = displace_with_noise(
        head, amplitude=0.070, frequency=12.0, octaves=4, bump_bias=0.40, seed=3,
        # 顔面（目とくちばしのある帯）のみスムーズに残す
        mask_fn=lambda v: not (v[2] > 0.32 and (head_cy - 0.12) < v[1] < (head_cy + 0.20)),
    )
    parts.append((head, WHITE))

    # 頭頂のタフト（小さな白い毛束を6個、後頭部寄りに散らす）
    # fluff_bumps_on_sphere を使って「立体的な毛束」を生やす
    crown_tufts = fluff_bumps_on_sphere(
        center=(0, head_cy, 0.05),
        radius=head_r,
        count=6,
        bump_radius_range=(0.06, 0.10),
        # 頭の上半球の後ろ寄り（theta小=上、phi中央=後ろ）
        theta_range=(0.05, 0.55),
        phi_range=(np.pi * 0.7, np.pi * 1.3),
        seed=42,
    )
    for tuft in crown_tufts:
        parts.append((tuft, WHITE))

    # 背中のタフト（体の上部背中側に5個、毛束感の追加）
    back_tufts = fluff_bumps_on_sphere(
        center=(0, body_cy, 0),
        radius=0.70,
        scale_xyz=(0.88, 0.58, 0.72),
        count=5,
        bump_radius_range=(0.08, 0.13),
        # 背中側（後ろ上）
        theta_range=(0.15, 0.55),
        phi_range=(np.pi * 0.85, np.pi * 1.15),
        seed=55,
    )
    for tuft in back_tufts:
        parts.append((tuft, SOFT_GREY))

    # 尾羽（白の球を3つ扇状に、体の後ろ）
    for x, y, z, r in (
        (-0.18, 0.98, -0.68, 0.20),
        (0.0, 1.12, -0.74, 0.24),
        (0.18, 0.98, -0.68, 0.20),
    ):
        parts.append((sphere_at(r, (x, y, z)), WHITE))

    # 目（4層: 白目 → オレンジリング → 大きな黒瞳 → 白ハイライト）Pixar『Piper』寄り
    # 頭が大きくなったので位置も調整。瞳をさらにデカく主張。
    eye_y = head_cy + 0.16
    eye_z_base = 0.62  # 頭表面の前方
    for x_sign in (-1, 1):
        x = x_sign * 0.24
        # 白目 sclera
        parts.append((sphere_at(0.180, (x, eye_y, eye_z_base - 0.08)), EYE_WHITE))
        # オレンジ虹彩（少し前。瞳との差を 0.02 にして「リング」だけ見える）
        parts.append((sphere_at(0.142, (x, eye_y, eye_z_base - 0.02)), IRIS_ORANGE))
        # 黒瞳 — 主役級にデカく
        parts.append((sphere_at(0.118, (x, eye_y, eye_z_base + 0.02)), EYE_BLACK))
        # 白ハイライト
        parts.append((sphere_at(0.030, (x + 0.030 * x_sign, eye_y + 0.04, eye_z_base + 0.08),
                                subdivisions=2), HIGHLIGHT))

    # くちばし（小さめ・短め、上下2分割）
    # 頭の前 surface @ z ≈ 0.05 + head_r = 0.73。やや内側に置いて埋め込む
    beak_y = head_cy - 0.15
    parts.append((cone_forward(0.11, 0.18, (0, beak_y, 0.85)), ORANGE))
    parts.append((cone_forward(0.09, 0.10, (0, beak_y - 0.10, 0.79)), ORANGE))

    # トサカ：頭が大きくなったので頭頂位置を再計算（head_cy + head_r = 2.23）
    # 鶏冠らしく「前後方向に走る波状の crest」。小さめにしてPixar寄りバランス
    crest_top_y = head_cy + head_r + 0.05
    for z, y_offset, r in (
        (0.30, -0.05, 0.08),   # 前
        (0.10, 0.10, 0.11),    # 前寄り中央（最高峰）
        (-0.10, 0.08, 0.10),   # 後寄り中央
        (-0.30, -0.07, 0.08),  # 後
    ):
        parts.append((sphere_at(r, (0.0, crest_top_y + y_offset, z)), RED))

    # 肉垂（くちばしの下、小さめ）
    parts.append((sphere_at(0.08, (0, beak_y - 0.22, 0.60)), RED))

    return parts


def with_pbr_material(mesh: trimesh.Trimesh, color: np.ndarray) -> trimesh.Trimesh:
    """glTF/glb 向けに PBR マテリアルを付ける。
    白以外は roughness をやや下げて色味を残す。
    """
    m = mesh.copy()
    is_white_ish = bool(np.all(color[:3] > 0.85))
    roughness = 0.85 if is_white_ish else 0.65
    mat = PBRMaterial(
        baseColorFactor=color.tolist(),
        metallicFactor=0.0,
        roughnessFactor=roughness,
    )
    m.visual = TextureVisuals(material=mat)
    return m


def with_face_colors(mesh: trimesh.Trimesh, color: np.ndarray) -> trimesh.Trimesh:
    """OBJ向けに面カラーを付ける。"""
    m = mesh.copy()
    rgba_255 = (color * 255).astype(np.uint8)
    face_colors = np.tile(rgba_255, (len(m.faces), 1))
    m.visual = ColorVisuals(mesh=m, face_colors=face_colors)
    return m


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    parts = build_chicken()

    # glb 出力（PBRマテリアル）
    glb_scene = trimesh.Scene()
    for i, (mesh, color) in enumerate(parts):
        glb_scene.add_geometry(with_pbr_material(mesh, color),
                               node_name=f"part_{i:02d}")
    glb_path = OUT_DIR / "cute_chicken.glb"
    with open(glb_path, "wb") as f:
        f.write(glb_scene.export(file_type="glb"))

    # OBJ 出力（面カラー）
    colored_parts = [with_face_colors(m, c) for m, c in parts]
    combined = trimesh.util.concatenate(colored_parts)
    obj_path = OUT_DIR / "cute_chicken.obj"
    combined.export(obj_path, include_color=True)

    # プレビュー用に各パーツ情報も pickle で出しておく（preview.py で使う）
    import pickle
    pkl_path = OUT_DIR / "parts.pkl"
    with open(pkl_path, "wb") as f:
        pickle.dump(
            [(m.vertices.tolist(), m.faces.tolist(), c.tolist()) for m, c in parts],
            f,
        )

    print(f"[ok] wrote {glb_path} ({glb_path.stat().st_size / 1024:.1f} KB)")
    print(f"[ok] wrote {obj_path} ({obj_path.stat().st_size / 1024:.1f} KB)")
    print(f"     vertices={len(combined.vertices)}, faces={len(combined.faces)}")
    print(f"[ok] wrote {pkl_path} (parts={len(parts)})")


if __name__ == "__main__":
    main()
