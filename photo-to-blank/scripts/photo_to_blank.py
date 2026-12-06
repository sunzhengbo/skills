#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
photo_to_blank.py — 拍照试卷/作业/练习卷一键转空白卷（扶正 + 去灰底 + 自动清除手写笔迹）。

流水线:
  1. 调用 photo-to-fixed 流水线（透视扶正 + 背景除法压平光照 + 自适应 Levels 定白底）
     默认 A3 横向（420×297mm @300dpi = 4961×3508px，最常见的试卷规格）
  2. 笔迹检测与掩膜提取:
     - 自动模式: HSV 饱和度/亮度分割（彩色字迹: 蓝/红/黑中性笔/荧光笔）
     - 色系预设: --color blue/red/green
     - 手工补强: --erase-box 局部框选（针对铅笔、灰色笔迹）或 --mask 全局遮罩
  3. 掩膜膨胀抗锯齿边缘 + cv2.inpaint 修复还原纯净白底
  4. 自动生成红荧光半透明标注的 *_mask_preview.png，一眼看清清除范围

用法示例:
  python photo_to_blank.py "C:/pics/试卷.jpg"
  python photo_to_blank.py "C:/pics/试卷.jpg" --size a4 --orientation portrait
  python photo_to_blank.py "C:/pics/试卷.jpg" --color blue --s-thresh 45
  python photo_to_blank.py "C:/pics/试卷.jpg" --erase-box "300,500,800,650"
  python photo_to_blank.py "C:/pics/试卷.jpg" --grid
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import uuid

import cv2
import numpy as np
from PIL import Image

# 终端输出 UTF-8 编码适配（防止 Windows 控制台乱码）
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def find_photo_to_fixed():
    """动态定位 photo_to_fixed.py 路径，支持环境变量、同级目录与用户主目录自愈回退。"""
    if "PHOTO_TO_FIXED_SCRIPT" in os.environ and os.path.isfile(os.environ["PHOTO_TO_FIXED_SCRIPT"]):
        return os.environ["PHOTO_TO_FIXED_SCRIPT"]

    my_dir = os.path.dirname(os.path.abspath(__file__))
    parent_skills = os.path.abspath(os.path.join(my_dir, "..", ".."))
    for script_name in ["photo_to_fixed.py"]:
        c = os.path.join(parent_skills, "photo-to-fixed", "scripts", script_name)
        if os.path.isfile(c):
            return c

    home = os.path.expanduser("~")
    for root in [".agents/skills", ".gemini/config/skills", ".workbuddy/skills"]:
        for script_name in ["photo_to_fixed.py"]:
            c = os.path.join(home, root.replace("/", os.sep), "photo-to-fixed", "scripts", script_name)
            if os.path.isfile(c):
                return c

    return r"C:/Users/tiffin/.agents/skills/photo-to-fixed/scripts/photo_to_fixed.py"


PHOTO_TO_FIXED = find_photo_to_fixed()

# 命名纸张: 名称 -> (宽mm, 高mm, 默认方向)。试卷通常默认 A3 横向
SIZES_MM = {
    "a3": ((420.0, 297.0), "landscape"),
    "a4": ((210.0, 297.0), "portrait"),
    "a5": ((148.0, 210.0), "portrait"),
    "b5": ((176.0, 250.0), "portrait"),
    "letter": ((215.9, 279.4), "portrait"),
}

# 笔迹颜色预设 -> OpenCV H(0..180) 色相区间
HUE_RANGES = {
    "blue": [(88, 135)],
    "red": [(0, 10), (170, 180)],
    "green": [(55, 95)],
}


def imread(path):
    """兼容中文路径的图片读取。"""
    data = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR)



def save_output_with_dpi(path, img_bgr, dpi):
    rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(rgb)
    dpi_tuple = (int(round(dpi)), int(round(dpi)))
    ext = os.path.splitext(path)[1].lower()
    if ext == ".png":
        pil_img.save(path, format="PNG", dpi=dpi_tuple)
    else:
        pil_img.save(path, format="JPEG", quality=95, subsampling=0, dpi=dpi_tuple)

def imwrite(path, img, quality=95):
    """兼容中文路径的图片写出。"""
    ext = os.path.splitext(path)[1].lower()
    params = [cv2.IMWRITE_JPEG_QUALITY, quality] if ext in (".jpg", ".jpeg") else []
    ok, buf = cv2.imencode(ext, img, params)
    if not ok:
        raise SystemExit(f"写出图片失败: {path}")
    buf.tofile(path)


def resolve_size(size_str, orientation, dpi):
    """根据纸张规格和方向计算最终输出像素尺寸 (宽px, 高px)。"""
    s = size_str.strip().lower()
    if s.endswith("px"):
        w, h = map(int, s[:-2].split("x"))
        return w, h
    if s in SIZES_MM:
        (mm_w, mm_h), def_orient = SIZES_MM[s]
        orient = orientation or def_orient
        if orient == "landscape":
            mm_w, mm_h = max(mm_w, mm_h), min(mm_w, mm_h)
        else:
            mm_w, mm_h = min(mm_w, mm_h), max(mm_w, mm_h)
        return round(mm_w / 25.4 * dpi), round(mm_h / 25.4 * dpi)
    if "x" in s:
        w, h = map(float, s.split("x"))
        if w < 400 or h < 400:  # 毫米
            if orientation == "landscape":
                w, h = max(w, h), min(w, h)
            elif orientation == "portrait":
                w, h = min(w, h), max(w, h)
            return round(w / 25.4 * dpi), round(h / 25.4 * dpi)
        return int(w), int(h)
    raise SystemExit(f"无法识别的纸张尺寸: {size_str}")


def build_mask(img_bgr, color, s_thresh, v_min):
    """提取彩色手写笔迹掩膜。"""
    if color == "none":
        return np.zeros(img_bgr.shape[:2], dtype=np.uint8)

    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    H, S, V = cv2.split(hsv)

    if color == "auto":
        mask = ((S > s_thresh) & (V > v_min)).astype(np.uint8) * 255
    elif color in HUE_RANGES:
        m = np.zeros(H.shape, np.uint8)
        for lo, hi in HUE_RANGES[color]:
            m[(H >= lo) & (H <= hi) & (S > max(30, s_thresh // 2))] = 255
        mask = m
    else:
        raise SystemExit(f"未知颜色预设: {color}（可选 auto/blue/red/green/none）")

    # 结构元膨胀 1 次，盖住字迹抗锯齿边缘
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    return cv2.dilate(mask, k, iterations=1)


def parse_erase_boxes(box_text, img_w, img_h):
    """
    解析手工框选清除区域字符串 'x1,y1,x2,y2 x3,y3,x4,y4'。
    返回可以在 mask 上直接涂白的多边形/矩形列表。
    """
    if not box_text:
        return []
    boxes = []
    tokens = box_text.replace(";", " ").split()
    for tok in tokens:
        parts = list(map(int, tok.split(",")))
        if len(parts) != 4:
            raise ValueError(f"erase-box 格式错误: '{tok}'，应为 'x1,y1,x2,y2'")
        x1, y1, x2, y2 = parts
        x1 = max(0, min(img_w, min(x1, x2)))
        y1 = max(0, min(img_h, min(y1, y2)))
        x2 = max(0, min(img_w, max(x1, x2)))
        y2 = max(0, min(img_h, max(y1, y2)))
        if x2 > x1 and y2 > y1:
            boxes.append((x1, y1, x2, y2))
    return boxes


def save_mask_overlay_preview(fixed_bgr, mask, path):
    """
    保存掩膜叠加预览图：在扶正图上将所有待清除的笔迹用荧光红半透明高亮展示。
    Agent 或用户能直观验证：红区是否只覆盖了手写字，是否误伤了彩色插图或标题。
    """
    fh, fw = fixed_bgr.shape[:2]
    scale = 1400.0 / max(fh, fw)
    if scale < 1.0:
        vis_base = cv2.resize(fixed_bgr, (int(fw * scale), int(fh * scale)))
        vis_mask = cv2.resize(mask, (int(fw * scale), int(fh * scale)),
                              interpolation=cv2.INTER_NEAREST)
    else:
        vis_base = fixed_bgr.copy()
        vis_mask = mask.copy()

    overlay = vis_base.copy()
    red_layer = np.zeros_like(vis_base)
    red_layer[:, :] = [0, 0, 255]  # 亮红 BGR

    m_bool = vis_mask > 0
    if np.any(m_bool):
        overlay[m_bool] = cv2.addWeighted(vis_base[m_bool], 0.35, red_layer[m_bool], 0.65, 0)

    # 顶栏提示信息
    cv2.rectangle(overlay, (0, 0), (overlay.shape[1], 36), (30, 30, 30), -1)
    cv2.putText(overlay, "Mask Preview: Red areas will be inpainted to blank paper",
                (15, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 255), 2, cv2.LINE_AA)

    imwrite(path, overlay)


def main():
    ap = argparse.ArgumentParser(description="拍照试卷 -> 空白卷（扶正 + 去灰底 + 去手写笔迹）")
    ap.add_argument("input", help="输入试卷照片路径")
    ap.add_argument("--out", help="输出路径（默认: <原图名>_blank.jpg）")
    ap.add_argument("--size", default="a3",
                    help="纸张预设: a3(默认,横向)/a4/a5/b5/letter 或 '420x297'(mm) 或 '4961x3508px'")
    ap.add_argument("--orientation", choices=["landscape", "portrait"], default=None,
                    help="覆盖默认方向（a3 默认横向，其余纸张默认纵向）")
    ap.add_argument("--dpi", type=float, default=300, help="打印分辨率，默认 300")
    ap.add_argument("--corners", help="手工指定四角 'x1,y1 x2,y2 x3,y3 x4,y4'（透传 photo_to_fixed.py）")
    ap.add_argument("--grid", action="store_true", help="透传 --grid，生成 4 角放大网格定位图")
    ap.add_argument("--color", default="auto", choices=["auto", "blue", "red", "green", "none"],
                    help="笔迹颜色: auto(所有彩色,默认)/blue/red/green/none(仅框选清除)")
    ap.add_argument("--s-thresh", type=int, default=50, help="auto 模式饱和度阈值，默认 50（字迹检测不到就调低）")
    ap.add_argument("--v-min", type=int, default=60, help="auto 模式亮度下限，默认 60")
    ap.add_argument("--erase-box", help="手动框选消除区域 'x1,y1,x2,y2 x3,y3,x4,y4'（适用铅笔、灰色笔迹）")
    ap.add_argument("--mask", help="外部手工掩膜图（白=消除，黑=保留，尺寸与扶正图一致）")
    ap.add_argument("--keep-fixed", action="store_true", help="保留中间扶正去灰图（<out>_fixed.png）")
    args = ap.parse_args()

    if not os.path.isfile(args.input):
        raise SystemExit(f"找不到输入文件: {args.input}")

    out = args.out or os.path.splitext(args.input)[0] + "_blank.jpg"
    out_w, out_h = resolve_size(args.size, args.orientation, args.dpi)

    # ---- 第 1 步: 透视扶正 + 背景除法去灰底（复用 photo_to_fixed）----
    tmp_png = os.path.join(tempfile.gettempdir(), f"blank_fixed_{os.getpid()}_{uuid.uuid4().hex[:8]}.png")
    fixed_out = (os.path.splitext(out)[0] + "_fixed.png") if args.keep_fixed else tmp_png

    cmd = [
        sys.executable, PHOTO_TO_FIXED, args.input,
        "--out", fixed_out,
        "--png",
        "--size", f"{out_w}x{out_h}px",
        "--dpi", str(args.dpi),
    ]
    if args.corners:
        cmd += ["--corners", args.corners]
    if args.grid:
        cmd += ["--grid"]

    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.stdout:
        sys.stdout.write(r.stdout)
    if r.returncode != 0:
        if r.stderr:
            sys.stderr.write(r.stderr)
        raise SystemExit(f"前置扶正步骤失败（退出码 {r.returncode}）")

    try:
        fixed = imread(fixed_out)
        if fixed is None:
            raise SystemExit("扶正中间图读取失败")
        fh, fw = fixed.shape[:2]

        # ---- 第 2 步: 笔迹掩膜构建 ----
        if args.mask:
            custom_mask = imread(args.mask)
            if custom_mask is None:
                raise SystemExit("指定的外部掩膜图读取失败")
            if custom_mask.shape[:2] != (fh, fw):
                custom_mask = cv2.resize(custom_mask, (fw, fh))
            custom_mask = cv2.cvtColor(custom_mask, cv2.COLOR_BGR2GRAY) if custom_mask.ndim == 3 else custom_mask
            _, mask = cv2.threshold(custom_mask, 127, 255, cv2.THRESH_BINARY)
        else:
            mask = build_mask(fixed, args.color, args.s_thresh, args.v_min)

        # 叠加手工框选区域（铅笔、灰度中性笔或指定题目清除）
        if args.erase_box:
            boxes = parse_erase_boxes(args.erase_box, fw, fh)
            for (bx1, by1, bx2, by2) in boxes:
                mask[by1:by2, bx1:bx2] = 255

        # 保存带红荧光叠加高亮的预览图（解决旧代码在 mask 小于阈值时直接崩溃导致预览图缺失的死锁 Bug）
        mask_preview_path = os.path.splitext(out)[0] + "_mask_preview.png"
        save_mask_overlay_preview(fixed, mask, mask_preview_path)
        print("mask_preview:", mask_preview_path)

        frac = float(np.count_nonzero(mask)) / mask.size
        print(json.dumps({
            "mask_pixels": int(np.count_nonzero(mask)),
            "mask_ratio": round(frac, 5)
        }, ensure_ascii=False))

        if frac < 0.0001:
            raise SystemExit(
                f"几乎未检测到手写笔迹（占比 < 0.01%）。已生成预览图: {mask_preview_path}\n"
                f"- 若该试卷本无手写，请直接使用 photo-to-fixed 的扶正图；\n"
                f"- 若笔迹漏检，请调低 --s-thresh（如 --s-thresh 30）或检查 --color；\n"
                f"- 若为铅笔/灰色笔迹，可使用 --erase-box \"x1,y1,x2,y2\" 手工框选清除。"
            )

        # ---- 第 3 步: 智能白底修复 (Inpaint) ----
        blank = cv2.inpaint(fixed, mask, 4, cv2.INPAINT_TELEA)

        save_output_with_dpi(out, blank, args.dpi)

        print(json.dumps({
            "out": out,
            "width": fw,
            "height": fh,
            "color": args.color,
            "mask_preview": mask_preview_path
        }, ensure_ascii=False))

    finally:
        # 始终清理临时固定图
        if not args.keep_fixed and os.path.isfile(tmp_png):
            try:
                os.remove(tmp_png)
            except OSError:
                pass


if __name__ == "__main__":
    main()


