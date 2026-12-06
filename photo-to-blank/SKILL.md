---
name: photo-to-blank
description: 把拍了手写笔迹的试卷/作业/练习卷照片变成空白卷打印件（透视扶正、背景除法去灰底、手写笔迹检测与智能白底修复擦除）。支持 A3 横向(默认)及 A4/A5/B5 等尺寸，支持彩色笔迹自动识别与铅笔区域框选擦除。触发词：去手写、生成空白卷、清除笔迹、空白试卷、擦掉答案、清除作业笔迹、remove handwriting、blank worksheet。
---

# photo-to-blank — 拍照试卷 → 空白卷（扶正 + 去灰底 + 擦除笔迹）

将拍了手写笔迹的试卷/练习照片处理成端正、白底、无笔迹的标准可打印空白卷。底层调用 `photo-to-fixed`（透视扶正 + 背景除法压平光照）并在白底上叠加笔迹提取与 Inpaint 智能修复。

## 运行方式

使用托管 Python（已安装 opencv-python / numpy）运行主脚本：

```bash
C:/Users/tiffin/.workbuddy/binaries/python/envs/default/Scripts/python.exe <skill-dir>/scripts/photo_to_blank.py "C:/path/试卷.jpg"
```

默认行为：自动检测四角 → 扶正并去灰底为 **A3 横向**（420×297mm @300dpi = 4961×3508px，常规试卷规格）→ 自动提取彩色手写笔迹 → 生成荧光红高亮标注的 `*_mask_preview.png` → Inpaint 修复输出 `<原名>_blank.jpg`。

## 参数说明

| 参数 | 说明 |
|---|---|
| `--size` | 纸张预设：`a3`(默认,横向) / `a4` / `a5` / `b5` / `letter`；或毫米 `420x297`；或像素 `4961x3508px` |
| `--orientation` | 方向覆盖：`landscape`(横向) / `portrait`(竖向)（a3 默认横向，其余纸张默认纵向） |
| `--dpi` | 打印分辨率，默认 300 |
| `--color` | 笔迹色彩：`auto`(所有彩色笔迹,默认) / `blue` / `red` / `green` / `none`(关闭色彩仅框选) |
| `--s-thresh` | auto 模式饱和度阈值，默认 50（字迹浅检不出时调低至 30~40；误删彩色插图时调高） |
| `--erase-box` | 手工框选清除区域 `"x1,y1,x2,y2 [x3,y3,x4,y4]"`（专治铅笔灰字、黑中性笔或局部擦除） |
| `--corners` | 手工四角 `"x1,y1 x2,y2 x3,y3 x4,y4"`（透传 photo_to_fixed，自动检测不准时使用） |
| `--grid` | 透传 `--grid`，生成 4 角 3 倍放大带坐标网格的定位图 `*_corners_grid.png` |
| `--mask` | 外部全幅掩膜文件（白=清除，黑=保留，尺寸与扶正图一致） |
| `--keep-fixed` | 保留中间扶正去灰图 `<输出名>_fixed.png` |

## 执行流程（Agent 必须遵守）

1. **执行处理**：运行主脚本。若提示未检测到笔迹（占比 < 0.01%），先查看自动生成的 `*_mask_preview.png`。若原试卷本来就没有手写，直接使用 `photo-to-fixed` 的扶正图即可。
2. **核对掩膜预览图**：使用 Read 工具查看 `*_mask_preview.png`（图中**荧光红高亮区域**代表将被涂白擦除的笔迹）：
   - **手写笔迹有残留未标红**：调低 `--s-thresh`（如 `--s-thresh 35`）重新运行；
   - **彩色插图/标题被误标红**：调高 `--s-thresh`（如 `--s-thresh 65`）或用 `--color blue/red` 限定色相；
   - **铅笔字或黑笔字未标红**：使用 `--erase-box "x1,y1,x2,y2"` 框选对应区域一键清除；
   - **纸面四角不准**：追加 `--grid` 运行，查看 `*_corners_grid.png` 目视读取四角坐标后传 `--corners` 重跑。
3. **查验成品打印件**：查看最终成品图，确认笔迹清除干净、原有印刷黑字清晰完好、纸面洁白平整。

## 能力边界

- **彩色笔迹**（蓝黑墨水、圆珠笔、红笔批改、荧光划线）：`auto` 模式效果最佳。
- **灰色铅笔笔迹**：与黑色印刷字体色相一致，纯色彩阈值无法区分，请使用 `--erase-box` 指定填空框清除。
- **与印刷字严重重叠的笔迹**：修复时重叠处的印刷墨迹也会被涂白覆盖，无法透视还原被压在下方的文字。

## 技术原理

```
第 1 步  调用 photo-to-fixed/scripts/photo_to_fixed.py
         透视扶正 + 背景除法压平光照 + 自适应 Levels 定纯白底
第 2 步  HSV 色彩分割: S > s_thresh & V > v_min；合并 --erase-box 局部选区
         椭圆核形态学膨胀（确保盖住字迹边缘抗锯齿与毛边）
第 3 步  cv2.inpaint(INPAINT_TELEA, r=4) 智能修复还原纯净白底
```
