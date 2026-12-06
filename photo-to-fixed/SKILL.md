---
name: photo-to-fixed
description: 把手机拍的文档/试卷/作业/合同照片变成可直接打印的标准尺寸扫描件（透视扶正、纸张映射、背景除法去灰底、阴影压平）。支持 A4/A3/A5 等尺寸，自动自适应横竖向。触发词：照片转A4、试卷扶正、文档扫描化、去灰底、拍照件转打印件、doc scan、photo to A4。
---

# photo-to-fixed — 拍照文档 → 扶正 + 去灰底 + 标准打印尺寸

采用纯 **OpenCV + NumPy + Pillow** 原生图像流水线（零外部软件依赖、纯内存毫秒级计算），将手机拍摄的文档/试卷处理成白底、端正、标准纸张尺寸的高清打印扫描件，并自动注入 300 DPI 物理打印元数据。

## 运行方式

使用 Python（依赖 `opencv-python`, `numpy`, `pillow`）运行主脚本：

```bash
C:/Users/tiffin/.workbuddy/binaries/python/envs/default/Scripts/python.exe <skill-dir>/scripts/photo_to_fixed.py "C:/path/照片.jpg"
```

默认行为：自动高精度检测纸面四角 → 自动识别横竖向 → 透视扶正映射为标准尺寸 → 背景除法去灰底 → 自适应 Levels → 输出带 300 DPI 打印元数据的 `<照片名>_<尺寸>.jpg`（如 `_A4.jpg` 或 `_A4_LANDSCAPE.jpg`）。默认不产生冗余中间文件，保持目录干净。

## 参数说明

| 参数 | 说明 |
|---|---|
| `--size` | 纸张预设 `a4`(默认) / `a3` / `a5` / `b5` / `letter`；或毫米 `210x297`；或像素 `2480x3508px` |
| `--orientation` | 纸张方向：`auto`(默认自适应) / `portrait`(竖向) / `landscape`(横向) |
| `--dpi` | 打印分辨率，默认 300（写入图像物理 EXIF/JFIF 元数据，保证打印机 1:1 输出） |
| `--corners` | 手工指定四角 `"x1,y1 x2,y2 x3,y3 x4,y4"`（顺序：TL TR BR BL，原图像素坐标） |
| `--preview` | 生成角点连线预览图 `*_corners_preview.png`（默认不生成以保持目录整洁） |
| `--grid` | 导出 4 角 3 倍放大带坐标网格的定位图 `*_corners_grid.png`（辅助快速目视读取坐标） |
| `--in-black` / `--in-white` | Levels 黑/白场（黑场默认自适应 25..90，白场默认 245） |
| `--blur-radius` | 背景除法的高斯半径（默认随输出短边自适应 ≈ 短边/41） |
| `--png` | 输出无损 PNG（默认 JPG q95） |

## 执行流程（Agent 必须遵守）

1. **运行脚本**：首选用默认参数执行。若报错自动检测失败，脚本已自动生成 `*_debug_failed.png`，请查看该图确认纸张所在位置。
2. **验证成品**：查看最终成品图，确认底色纯白平整、笔画边缘自然无截断残缺、四角无背景桌影残留。若文字发粗发黑，调低 `--in-black`。
3. **角点微调（若复杂背景导致角点偏移）**：
   - 追加 `--grid`（或 `--preview`）参数重新运行脚本，查看生成的 `*_corners_grid.png`（已将 4 个纸角分别放大并标注绝对像素网格与标尺）；
   - 直接从网格图中目视读取准确像素坐标，传入 `--corners "x1,y1 x2,y2 x3,y3 x4,y4"` 重跑，无需手动编写裁切脚本。

## 技术原理（纯内存原生实现）

```
1. 边缘检测：Canny 梯度拟合凸多边形（免疫桌面木纹、弱阴影反光，直接提取纸张物理边界）
2. 透视映射：cv2.warpPerspective(img, matrix, (width, height), flags=cv2.INTER_LANCZOS4)
3. 背景除法：cv2.divide(warped, np.maximum(bg_blur, 1), scale=255.0) 纯内存压平光照、去除灰底与阴影
4. 色阶校正：动态 p1 分位数计算黑场 + cv2.LUT 查表优化，使纸面纯白、字迹还原
5. 元数据注入：Pillow.Image.save(..., dpi=(300, 300)) 精确注入物理打印分辨率
```

## 注意事项

- 纸面四角应完整入镜，以便精准透视矫正。
- 纸张严重反光/过曝区域信息丢失无法恢复，拍摄时建议漫反射光线。
- 依赖纯净：仅需 `opencv-python`、`numpy`、`pillow`。
