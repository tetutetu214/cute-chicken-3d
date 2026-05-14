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
ORANGE = np.array([1.00, 0.62, 0.18, 1.0])  # 強めのオレンジ（くちばし・足）
RED = np.array([0.85, 0.14, 0.20, 1.0])     # 強めの赤（トサカ・肉垂）
EYE_WHITE = np.array([1.00, 1.00, 1.00, 1.0])
EYE_BLACK = np.array([0.04, 0.03, 0.03, 1.0])
HIGHLIGHT = np.array([1.00, 1.00, 1.00, 1.0])
AMBER = np.array([0.86, 0.48, 0.10, 1.0])   # Piper 風の琥珀色の虹彩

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
    """PIXAR寄り、白い羽根のニワトリ。
    座標系: 右手系、Y-up、Z+ が前面（顔の向き）、原点は両足の真ん中・地面 y=0
    """
    parts: list[Part] = []

    # 足（オレンジの円柱、左右）→ y=0 〜 0.30
    for x in (-0.18, 0.18):
        parts.append((cylinder_vertical(0.07, 0.30, (x, 0.15, 0.0)), ORANGE))

    # 体（白の卵型）→ 中心 y=0.85, 高さ範囲 0.30 〜 1.40
    # Simplex 3D ノイズで Piper のような自然な毛羽立ち
    body = ellipsoid((0.85, 0.55, 0.70), (0, 0.85, 0), subdivisions=6)
    body = displace_with_noise(
        body, amplitude=0.05, frequency=8.0, octaves=4, bump_bias=0.35, seed=7,
        # お腹（前面下半分）は滑らかに残す（赤ちゃん感のコントラスト）
        mask_fn=lambda v: not (v[2] > 0.25 and v[1] < 0.80),
    )
    parts.append((body, WHITE))

    # 翼（楕円体、左右）— 全面ふわふわ
    for x in (-0.80, 0.80):
        wing = ellipsoid((0.20, 0.40, 0.50), (x, 0.95, 0.05), subdivisions=5)
        wing = displace_with_noise(
            wing, amplitude=0.040, frequency=10.0, octaves=4, bump_bias=0.35,
            seed=int(13 + abs(x) * 10),
        )
        parts.append((wing, WHITE))

    # 頭（白の球）→ 中心 y=1.65, 半径 0.55
    # 額・後頭部・頬はふわふわ、目・くちばし周辺だけ滑らかに残す
    head = sphere_at(0.55, (0, 1.65, 0.10), subdivisions=6)
    head = displace_with_noise(
        head, amplitude=0.040, frequency=9.0, octaves=4, bump_bias=0.35, seed=3,
        # 顔面（目とくちばしのある帯）のみスムーズに残す
        mask_fn=lambda v: not (v[2] > 0.30 and 1.62 < v[1] < 1.95),
    )
    parts.append((head, WHITE))

    # 尾羽（白の球を3つ扇状に、体の後ろ）
    for x, y, z, r in (
        (-0.18, 1.05, -0.65, 0.20),
        (0.0, 1.20, -0.70, 0.24),
        (0.18, 1.05, -0.65, 0.20),
    ):
        parts.append((sphere_at(r, (x, y, z)), WHITE))

    # 目（4層: 白目 → 琥珀リング → 大きな黒瞳 → 白ハイライト）Pixar『Piper』寄り
    # Piper の特徴: 「瞳が大きく、虹彩はリングのみ」。瞳をでかくしてリングを薄くする
    for x_sign in (-1, 1):
        x = x_sign * 0.20
        # 白目 sclera
        parts.append((sphere_at(0.155, (x, 1.78, 0.49)), EYE_WHITE))
        # 琥珀虹彩（少し前。瞳との差を 0.02 にして「リング」だけ見える）
        parts.append((sphere_at(0.118, (x, 1.78, 0.55)), AMBER))
        # 黒瞳 — Piper らしく主役級にデカく
        parts.append((sphere_at(0.098, (x, 1.78, 0.59)), EYE_BLACK))
        # 白ハイライト
        parts.append((sphere_at(0.028, (x + 0.025 * x_sign, 1.81, 0.65),
                                subdivisions=2), HIGHLIGHT))

    # くちばし（上下2分割、頭の前方に突き出す）
    # 頭の前 surface @ (0, 1.55, 0.10+√(0.55²-0.10²)) = (0, 1.55, 0.64)
    parts.append((cone_forward(0.12, 0.22, (0, 1.55, 0.78)), ORANGE))
    parts.append((cone_forward(0.10, 0.12, (0, 1.46, 0.72)), ORANGE))

    # トサカ：「左右に並べる」と団子三兄弟（サザエさん）になるので
    # 鶏冠らしく「前後方向に走る波状の crest」にする。
    # 頭頂 y≈2.20。x=0 を基準に4つの球を前後配置、中央2個を高く。
    for z, y, r in (
        (0.32, 2.20, 0.10),   # 前
        (0.10, 2.34, 0.14),   # 前寄り中央（最高峰その1）
        (-0.10, 2.32, 0.13),  # 後寄り中央（最高峰その2）
        (-0.32, 2.18, 0.10),  # 後
    ):
        parts.append((sphere_at(r, (0.0, y, z)), RED))

    # 肉垂（くちばしの下）
    parts.append((sphere_at(0.09, (0, 1.32, 0.58)), RED))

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
