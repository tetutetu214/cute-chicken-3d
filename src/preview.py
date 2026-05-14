"""生成したGLBを pyrender(EGL) でオフスクリーンレンダしてPNGを出力する。

EGL バックエンドを使うことで、ヘッドレスWSLでもGPU/CPUレンダができる。
"""

from __future__ import annotations

import os
from pathlib import Path

# pyrender を import する前にバックエンドを指定する
os.environ.setdefault("PYOPENGL_PLATFORM", "egl")

import numpy as np
import pyrender
import trimesh
from PIL import Image

OUT_DIR = Path(__file__).resolve().parent.parent / "out"

BG = np.array([245 / 255, 241 / 255, 230 / 255, 1.0])  # クリーム背景


def look_at(eye: np.ndarray, target: np.ndarray, up: np.ndarray) -> np.ndarray:
    """カメラの 4x4 ポーズ行列を作る。"""
    f = target - eye
    f = f / np.linalg.norm(f)
    s = np.cross(f, up)
    s = s / np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.eye(4)
    m[:3, 0] = s
    m[:3, 1] = u
    m[:3, 2] = -f
    m[:3, 3] = eye
    return m


def render(eye: tuple[float, float, float], out_path: Path,
           size: tuple[int, int] = (768, 768)) -> None:
    scene_tm = trimesh.load(OUT_DIR / "cute_chicken.glb")
    scene = pyrender.Scene(
        bg_color=BG,
        ambient_light=np.array([0.45, 0.45, 0.45]),
    )

    # trimesh.Scene の各ジオメトリを pyrender Mesh として追加
    for name, geom in scene_tm.geometry.items():
        mesh = pyrender.Mesh.from_trimesh(geom, smooth=True)
        scene.add(mesh, name=name)

    # カメラ
    cam = pyrender.PerspectiveCamera(yfov=np.deg2rad(35.0), aspectRatio=1.0)
    cam_pose = look_at(
        np.array(eye, dtype=float),
        np.array([0.0, 1.30, 0.0]),  # トサカも入るよう少し上目を注視
        np.array([0.0, 1.0, 0.0]),
    )
    scene.add(cam, pose=cam_pose)

    # ライト（メイン、フィル、リム）
    key = pyrender.DirectionalLight(color=np.ones(3), intensity=4.0)
    fill = pyrender.DirectionalLight(color=np.ones(3), intensity=1.7)
    rim = pyrender.DirectionalLight(color=np.array([1.0, 0.95, 0.90]), intensity=2.0)
    scene.add(key, pose=look_at(np.array([1.5, 3.0, 2.0]),
                                np.array([0, 1, 0]),
                                np.array([0, 1, 0])))
    scene.add(fill, pose=look_at(np.array([-1.5, 1.5, 1.5]),
                                 np.array([0, 1, 0]),
                                 np.array([0, 1, 0])))
    scene.add(rim, pose=look_at(np.array([0.0, 1.5, -2.5]),
                                np.array([0, 1, 0]),
                                np.array([0, 1, 0])))

    r = pyrender.OffscreenRenderer(viewport_width=size[0], viewport_height=size[1])
    color, _ = r.render(scene)
    r.delete()

    Image.fromarray(color).save(out_path)
    print(f"[ok] wrote {out_path}")


def main() -> None:
    # 全身が収まるよう、カメラをやや遠くに引いて見上げ気味を抑える
    # 3/4 ビュー
    render((2.0, 2.0, 3.8), OUT_DIR / "preview_3q.png")
    # 真正面
    render((0.0, 1.8, 4.5), OUT_DIR / "preview_front.png")
    # 真横（右側面）
    render((4.5, 1.7, 0.0), OUT_DIR / "preview_side.png")


if __name__ == "__main__":
    main()
