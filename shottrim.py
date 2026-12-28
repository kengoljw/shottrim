#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
shottrim.py - 精准边缘截图工具
使用方式：
  按 Alt+Q -> 全屏蒙层出现 -> 鼠标选中窗口 -> 自动检测边缘 -> 生成选框
  框内单击确认 -> 结果写入剪贴板（可选落盘）
"""

import argparse
import ctypes
import json
import os
import struct
import subprocess
import sys
import time
import winreg
from ctypes import wintypes

# ---- 依赖自检：启动时一次性给出安装命令，避免运行到一半才报错 ----
try:
    import numpy as np
except ImportError:
    sys.exit("缺少依赖 numpy，请先运行: python -m pip install numpy")
try:
    from PIL import Image, ImageTk
except ImportError:
    sys.exit("缺少依赖 Pillow，请先运行: python -m pip install pillow")
try:
    import mss
except ImportError:
    sys.exit("缺少依赖 mss，请先运行: python -m pip install mss")
try:
    from scipy import ndimage
except ImportError:
    sys.exit("缺少依赖 scipy，请先运行: python -m pip install scipy")

# DPI 感知
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

# Win32 DLL：use_last_error=True 使 GetLastError 返回真实错误码（修复恒为 0）
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)

# Win32 函数原型
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = ctypes.c_void_p
user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
user32.GetAncestor.restype = ctypes.c_void_p
user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = ctypes.c_int
user32.GetForegroundWindow.restype = ctypes.c_void_p
user32.GetShellWindow.restype = ctypes.c_void_p
user32.GetClientRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.RECT)]
user32.GetClientRect.restype = ctypes.c_int
user32.ClientToScreen.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.POINT)]
user32.ClientToScreen.restype = ctypes.c_int
dwmapi.DwmGetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long
user32.RegisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
user32.RegisterHotKey.restype = ctypes.c_int
user32.UnregisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int]
user32.CreateWindowExW.argtypes = [ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
user32.CreateWindowExW.restype = ctypes.c_void_p
user32.LoadIconW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.LoadIconW.restype = ctypes.c_void_p
user32.DestroyWindow.argtypes = [ctypes.c_void_p]
user32.DestroyWindow.restype = ctypes.c_int
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
shell32.Shell_NotifyIconW.argtypes = [ctypes.c_uint, ctypes.c_void_p]
shell32.Shell_NotifyIconW.restype = ctypes.c_int
kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
kernel32.GlobalFree.restype = ctypes.c_void_p
user32.OpenClipboard.argtypes = [ctypes.c_void_p]
user32.OpenClipboard.restype = ctypes.c_int
user32.EmptyClipboard.restype = ctypes.c_int
user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
user32.SetClipboardData.restype = ctypes.c_void_p
user32.RegisterClipboardFormatW.argtypes = [ctypes.c_wchar_p]
user32.RegisterClipboardFormatW.restype = ctypes.c_uint
user32.GetClipboardData.restype = ctypes.c_void_p
user32.GetClipboardData.argtypes = [ctypes.c_uint]
user32.CloseClipboard.restype = ctypes.c_int
# 单实例锁 + 托盘右键菜单
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
kernel32.CreateMutexW.restype = ctypes.c_void_p
user32.CreatePopupMenu.restype = ctypes.c_void_p
user32.AppendMenuW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_wchar_p]
user32.AppendMenuW.restype = ctypes.c_int
user32.TrackPopupMenu.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
user32.TrackPopupMenu.restype = ctypes.c_uint
user32.DestroyMenu.argtypes = [ctypes.c_void_p]
user32.DestroyMenu.restype = ctypes.c_int
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
user32.SetForegroundWindow.restype = ctypes.c_int
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = ctypes.c_int

WM_HOTKEY = 0x0312
HOTKEY_ID = 1

MODS = {"ctrl": 0x0002, "control": 0x0002, "alt": 0x0001, "shift": 0x0004,
        "win": 0x0008, "windows": 0x0008}
MOD_NAMES = [(0x0008, "Win"), (0x0004, "Shift"), (0x0002, "Ctrl"), (0x0001, "Alt")]
VK = {"printscreen": 0x2C, "prtsc": 0x2C, "space": 0x20, "enter": 0x0D,
      "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B}


def parse_hotkey(s):
    parts = [p.strip().lower() for p in s.replace("++", "+").split("+") if p.strip()]
    if len(parts) < 2:
        raise ValueError("快捷键至少需要修饰键+主键")
    mods = 0
    for p in parts[:-1]:
        if p in MODS:
            mods |= MODS[p]
        else:
            raise ValueError(f"未知修饰键: {p}")
    k = parts[-1]
    if k in MODS:
        raise ValueError("缺少主键")
    if k in VK:
        vk = VK[k]
    elif k.startswith("f") and k[1:].isdigit() and 1 <= int(k[1:]) <= 24:
        vk = 0x70 + int(k[1:]) - 1
    elif len(k) == 1 and k.isalnum():
        vk = ord(k.upper())
    else:
        raise ValueError(f"未知按键: {k}")
    return mods, vk


def format_hotkey(mods, vk):
    parts = [n for bit, n in MOD_NAMES if mods & bit]
    parts.append(vk_name(vk))
    return "+".join(parts)


def vk_name(vk):
    if 0x41 <= vk <= 0x5A:
        return chr(vk)
    if 0x30 <= vk <= 0x39:
        return chr(vk)
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x70 + 1}"
    return f"VK_{vk}"


def cursor_pos():
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def monitor_containing(x, y):
    for mon in mss.MSS().monitors[1:]:
        l, t = mon["left"], mon["top"]
        if l <= x < l + mon["width"] and t <= y < t + mon["height"]:
            return mon
    return mss.MSS().monitors[1]


def get_foreground_window_rect():
    """取当前最前（前台）窗口的矩形（虚拟屏幕坐标）。

    优先用 DWM 的扩展边界（不含系统阴影），失败则退回 GetWindowRect。
    如果取到的是桌面/全屏窗口，返回 None。
    """
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    rect = wintypes.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect),
                                  ctypes.sizeof(rect)) != 0:
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    if w < 60 or h < 60:
        return None
    # 排除桌面窗口本身（GetShellWindow 返回的就是桌面）
    shell = user32.GetShellWindow()
    if shell and hwnd == shell:
        return None
    return (rect.left, rect.top, rect.right, rect.bottom)


def enum_visible_windows():
    """枚举所有可见顶层窗口，返回虚拟屏幕坐标矩形列表。

    在蒙层创建前调用（否则会抢焦点），供鼠标移动时实时高亮最小窗口。
    """
    rects = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    user32.EnumWindows.argtypes = [WNDENUMPROC, ctypes.c_void_p]
    user32.EnumWindows.restype = ctypes.c_bool
    user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    user32.IsWindowVisible.restype = ctypes.c_bool

    def _cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        rect = wintypes.RECT()
        if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)) != 0:
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
        w, h = rect.right - rect.left, rect.bottom - rect.top
        if w < 40 or h < 40:
            return True
        rects.append((rect.left, rect.top, rect.right, rect.bottom))
        return True

    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    return rects


def trim_window_frame(arr, max_trim=12, col_thresh=25, row_thresh=12):
    """去掉窗口截图四边的边框/阴影，返回 (x0, y0, x1, y1)。

    逐边扫描：比较相邻行/列的平均色，找到内容真正开始的位置。
    边框通常只有几像素，且颜色与内容差异明显。
    """
    h, w = arr.shape[:2]
    if h < 20 or w < 20:
        return (0, 0, w, h)

    # 只对边缘条带转 float64，避免整图转换（4K 下整图转换约 180ms）
    m = max_trim + 1  # 多取一列/行，供相邻列/行比较使用
    left = arr[:, :m].astype(np.float64)
    right = arr[:, w - m:].astype(np.float64)
    top = arr[:m, :].astype(np.float64)
    bottom = arr[h - m:, :].astype(np.float64)

    # ---- 左边界 ----
    x0 = 0
    col0 = left[:, 0].mean(axis=0)
    for x in range(1, min(max_trim, w - 1)):
        col = left[:, x].mean(axis=0)
        if np.abs(col - col0).sum() > col_thresh:
            # 再确认后续列保持稳定（避免停在渐变中）
            if x + 1 < w - 1:
                col_next = left[:, x + 1].mean(axis=0)
                if np.abs(col_next - col).sum() < col_thresh * 2:
                    x0 = x
                    break
            else:
                x0 = x
                break

    # ---- 右边界 ----
    x1 = w
    col_last = right[:, -1].mean(axis=0)
    for d in range(1, min(max_trim, w - 1)):
        idx = m - 1 - d
        col = right[:, idx].mean(axis=0)
        if np.abs(col - col_last).sum() > col_thresh:
            col_prev = right[:, idx - 1].mean(axis=0)
            if np.abs(col_prev - col).sum() < col_thresh * 2:
                x1 = w - d
                break

    # ---- 上边界 ----
    y0 = 0
    row0 = top[0].mean(axis=0)
    for y in range(1, min(max_trim, h - 1)):
        row = top[y].mean(axis=0)
        if np.abs(row - row0).sum() > row_thresh:
            y0 = y
            break

    # ---- 下边界 ----
    y1 = h
    row_last = bottom[-1].mean(axis=0)
    for d in range(1, min(max_trim, h - 1)):
        idx = m - 1 - d
        row = bottom[idx].mean(axis=0)
        if np.abs(row - row_last).sum() > row_thresh:
            y1 = h - d
            break

    if x1 - x0 < 20 or y1 - y0 < 20:
        return (0, 0, w, h)
    return (int(x0), int(y0), int(x1), int(y1))


def find_toolbar_bottom(img_np, max_scan=150, mode_thresh=12,
                        content_ratio=0.35, stable_rows=8):
    """用颜色识别窗口顶部栏的下边界（不用固定高度）。

    原理：
    1. 逐行求众数色，找"众数色发生变化"的行 → 这些是候选边界
       （顶部栏是均匀色带，内容区众数色不同）
    2. 对每个候选，检查下方内容区：
       - 内容占比：与背景色明显不同的像素比例
       - 稳定性：连续 stable_rows 行的占比都够高
    3. 选第一个满足条件的候选

    返回内容区起始的 y 坐标，识别失败返回 0。
    """
    h, w = img_np.shape[:2]
    if h < stable_rows + 20:
        return 0
    arr = img_np.astype(np.int32)
    limit = min(max_scan, h)

    # 逐行众数色
    modes = np.zeros((limit, 3), dtype=np.float32)
    for y in range(limit):
        row = arr[y]
        q = row // 8
        keys = (q[:, 0].astype(np.int64) * 4096
                + q[:, 1].astype(np.int64) * 64
                + q[:, 2].astype(np.int64))
        # np.bincount 比 np.unique 快（O(n)，无排序开销）
        counts = np.bincount(keys)
        mode_key = int(np.argmax(counts))
        modes[y] = np.median(row[keys == mode_key], axis=0)

    # 候选：众数色相对基准发生变化的行
    base = modes[0]
    candidates = []
    for y in range(1, limit):
        if np.abs(modes[y] - base).sum() > mode_thresh:
            candidates.append(y)

    if not candidates:
        return 0

    # 背景色（用于算内容占比）：取基准行的众数色
    bg = base.astype(np.float32)

    # 每行与背景色不同的像素占比
    ratios = np.zeros(limit, dtype=np.float64)
    for y in range(limit):
        d = np.abs(arr[y].astype(np.float32) - bg).sum(axis=1)
        ratios[y] = np.count_nonzero(d > 25) / w

    # 选第一个"下方内容占比高且稳定"的候选
    for y in candidates:
        if y + stable_rows >= limit:
            continue
        window = ratios[y:y + stable_rows]
        if np.count_nonzero(window > content_ratio) >= stable_rows - 1:
            return int(y)

    # 都没满足，返回第一个候选（宁可多切也不要留工具栏）
    return int(candidates[0])



def find_content_by_variance(img_np, threshold=30):
    """用局部方差 + 形态学 + 连通区域分析找照片边界。

    为提速，先降采样到 1/4 分辨率（宽高各 1/4）做边界识别，再把坐标映射回原图：
    - 用 uniform_filter 计算局部方差（比通用卷积快一个量级）
    - threshold 越大越激进（更多内容被判为背景）

    原理：
    1. 计算局部方差（5x5 邻域）
       —— 照片内部：颜色变化大，方差高
       —— 按钮/文字内部：颜色均匀，方差低
    2. 用 threshold 调节的阈值只保留方差高的区域（照片主体）
    3. 形态学闭运算填充照片内部空隙
    4. 连通区域分析只保留最大块
    """
    h, w = img_np.shape[:2]
    if h < 20 or w < 20:
        return (0, 0, w, h)

    # 降采样到 1/4 分辨率（4x4 box 平均，避免最近邻混叠），面积降为 1/16
    ds = 4
    H, W = h - h % ds, w - w % ds
    small = np.ascontiguousarray(img_np[:H, :W]).reshape(
        H // ds, ds, W // ds, ds, 3).mean(axis=(1, 3)).astype(np.float32)
    sh, sw = small.shape[:2]
    if sh < 20 or sw < 20:
        return (0, 0, w, h)

    gray = np.mean(small, axis=2)

    # 局部方差：uniform_filter 比 convolve 快很多（缩小图上 3x3 窗口 ≈ 原图 12x12）
    local_mean = ndimage.uniform_filter(gray, size=3, mode="nearest")
    local_var = ndimage.uniform_filter(gray ** 2, size=3, mode="nearest") - local_mean ** 2
    local_std = np.sqrt(np.maximum(local_var, 0))

    # 阈值随 threshold 增大而升高 → 更激进去背景
    # threshold=30（默认）时保持约 median*1.5 的旧行为
    thr = np.median(local_std) * (0.5 + threshold / 30.0)
    mask = (local_std > thr).astype(np.uint8)

    # 形态学闭运算：填充照片内部空隙（缩小图上结构核相应缩小）
    mask = ndimage.binary_closing(mask, structure=np.ones((3, 3)))

    # 连通区域分析
    labeled, num = ndimage.label(mask)
    if num == 0:
        return (0, 0, w, h)

    sizes = ndimage.sum(mask, labeled, range(1, num + 1))
    largest = int(np.argmax(sizes)) + 1
    largest_mask = (labeled == largest)

    if sizes[largest - 1] < sh * sw * 0.1:
        return (0, 0, w, h)

    ys, xs = np.nonzero(largest_mask)
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1

    if x1 - x0 < 3 or y1 - y0 < 3:
        return (0, 0, w, h)

    # 映射回原图坐标
    return (x0 * ds, y0 * ds, x1 * ds, y1 * ds)



def background_color(rgb):
    h, w = rgb.shape[:2]
    # 从四角采样背景色（比四边更稳：避免工具栏/状态栏干扰）
    corners = []
    for cy, cx in [(0,0), (0,w-1), (h-1,0), (h-1,w-1)]:
        corners.append(rgb[cy, cx])
    return np.median(corners, axis=0)


def background_color_ring(img_np, box, band=16):
    """从内容框外一圈采样背景色（左右边带为主，避开顶部工具栏/标题栏）。

    四角采样可能取到深色标题栏导致背景色判断错误，这里改从内容框左右两侧
    的边带取中位色，更贴近真实窗口背景。边带为空（内容贴边）时回退四角。
    """
    h, w = img_np.shape[:2]
    x0, y0, x1, y1 = box
    left = img_np[:, max(0, x0 - band):x0].reshape(-1, 3)
    right = img_np[:, x1:min(w, x1 + band)].reshape(-1, 3)
    parts = [p for p in (left, right) if p.size]
    if not parts:
        return background_color(img_np)
    return np.median(np.concatenate(parts, axis=0), axis=0)


def transparent_background(img, bg, threshold):
    """把与图像边界连通的、颜色接近背景色的区域设为透明（alpha=0）。

    用 scipy 连通域分析替代 PIL floodfill：Pillow 13 的 floodfill 对
    fromarray 生成的图像不生效，会导致背景永远不透明（白边带残留）。
    """
    rgb = np.asarray(img.convert("RGB"))
    bg_mask = np.linalg.norm(rgb.astype(np.float32) - bg.astype(np.float32), axis=2) <= threshold
    labeled, _ = ndimage.label(bg_mask)
    if labeled.max() == 0:
        return img.convert("RGBA")
    border = np.concatenate([labeled[0, :], labeled[-1, :], labeled[:, 0], labeled[:, -1]])
    border_labels = set(int(x) for x in border if x != 0)
    border_bg = np.isin(labeled, list(border_labels))
    alpha = np.where(border_bg, 0, 255).astype(np.uint8)
    rgba = img.convert("RGBA")
    rgba.putalpha(Image.fromarray(alpha, mode="L"))
    return rgba


def crop_transparent_borders(rgba):
    """裁掉四周完全透明的边带，返回 PIL Image（无透明边带时原样返回）。"""
    a = np.asarray(rgba)
    alpha = a[:, :, 3]
    if alpha.min() >= 255:
        return rgba
    rows = np.where(alpha.any(axis=1))[0]
    cols = np.where(alpha.any(axis=0))[0]
    if rows.size == 0 or cols.size == 0:
        return rgba
    return rgba.crop((int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1))


def copy_to_clipboard(img):
    """把图像写入剪贴板。

    同时写入两种格式，保证到处都能粘贴：
    - PNG 注册格式：浏览器（Chrome/Edge/OpenWebUI/微信）粘贴图片用这个
    - CF_DIB：原生 Windows 应用（Office/画图/资源管理器）用这个

    PNG 格式保留 alpha 透明通道，浏览器粘贴时背景透明效果正确。
    """
    import io as _io
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    w, h = img.size

    # ---------- 1. PNG 字节（浏览器用） ----------
    png_buf = _io.BytesIO()
    img.save(png_buf, format="PNG")
    png_data = png_buf.getvalue()

    # ---------- 2. CF_DIB 字节（原生应用用） ----------
    src = np.asarray(img)
    bgra = np.empty_like(src)
    bgra[:, :, 0] = src[:, :, 2]   # B
    bgra[:, :, 1] = src[:, :, 1]   # G
    bgra[:, :, 2] = src[:, :, 0]   # R
    bgra[:, :, 3] = src[:, :, 3]   # A
    row_stride = ((w * 4 + 3) // 4) * 4
    buf = np.zeros((h, row_stride), dtype=np.uint8)
    buf[:, : w * 4] = bgra.reshape(h, -1)
    buf = np.ascontiguousarray(buf[::-1])   # DIB 自底向上
    dib_data = buf.tobytes()

    # BITMAPV4HEADER (108 bytes) + BI_BITFIELDS 四掩码
    hdr = struct.pack("<IiiHHIIiiII", 108, w, h, 1, 32, 3, len(dib_data), 0, 0, 0, 0)
    hdr += struct.pack("<IIII", 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000)
    hdr += struct.pack("<I", 0x57696E20)                      # LCS_WINDOWS_COLOR_SPACE
    hdr += struct.pack("<9i", 0, 0, 0, 0, 0, 0, 0, 0, 0)     # CIEXYZTRIPLE
    hdr += struct.pack("<III", 0, 0, 0)                        # Gamma
    assert len(hdr) == 108, len(hdr)

    GMEM_MOVEABLE = 0x0002
    CF_DIB = 8

    # 注册 PNG 剪贴板格式
    fmt_png = user32.RegisterClipboardFormatW("PNG")

    # 分配内存并写入
    def alloc_copy(data):
        hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not hmem:
            raise RuntimeError("GlobalAlloc failed")
        pmem = kernel32.GlobalLock(hmem)
        if not pmem:
            kernel32.GlobalFree(hmem)
            raise RuntimeError("GlobalLock failed")
        ctypes.memmove(pmem, data, len(data))
        kernel32.GlobalUnlock(hmem)
        return hmem

    hmem_dib = alloc_copy(hdr + dib_data)
    hmem_png = alloc_copy(png_data) if fmt_png else None

    def free_handles():
        if hmem_dib:
            kernel32.GlobalFree(hmem_dib)
        if hmem_png:
            kernel32.GlobalFree(hmem_png)

    # 剪贴板可能被其他程序短暂占用，重试打开
    opened = False
    for _ in range(5):
        if user32.OpenClipboard(0):
            opened = True
            break
        time.sleep(0.1)
    if not opened:
        free_handles()
        raise RuntimeError("OpenClipboard failed（剪贴板被占用，重试 5 次仍失败）")

    # SetClipboardData 成功后系统接管句柄；失败则手动释放避免泄漏
    try:
        user32.EmptyClipboard()
        if hmem_png and fmt_png:
            if not user32.SetClipboardData(fmt_png, hmem_png):
                kernel32.GlobalFree(hmem_png)
                hmem_png = None
                raise RuntimeError("SetClipboardData(PNG) failed")
        if not user32.SetClipboardData(CF_DIB, hmem_dib):
            kernel32.GlobalFree(hmem_dib)
            hmem_dib = None
            raise RuntimeError("SetClipboardData(CF_DIB) failed")
    finally:
        user32.CloseClipboard()

    print(f"已复制到剪贴板 ({w} x {h})  [PNG + DIB]")



def select_region(mon):
    """微信截图式：蒙层出现前枚举所有窗口，鼠标移动实时高亮最小窗口，单击确认。"""
    import tkinter as tk
    def log2(msg):
        log_write(msg)

    ml, mt = mon["left"], mon["top"]
    mw, mh = mon["width"], mon["height"]
    log2(f"select_region 开始: 显示器 {mw}x{mh}")

    # 关键步骤（必须在创建蒙层之前完成，否则会抢焦点）：
    # 1) 枚举所有可见窗口 + 取前台窗口矩形
    win_rects = enum_visible_windows()
    fg = get_foreground_window_rect()
    log2(f"前台窗口矩形: {fg}，枚举到 {len(win_rects)} 个窗口")

    # 2) 预先截取整屏快照 —— 保存网页下拉框/右键菜单/悬停提示等瞬时状态
    with mss.MSS() as sct:
        _full = sct.grab({"left": ml, "top": mt, "width": mw, "height": mh})
        snapshot = Image.frombytes("RGB", (mw, mh), _full.rgb)
    log2(f"已预先截屏 {mw}x{mh}")

    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg="black")
    root.geometry(f"{mw}x{mh}+{ml}+{mt}")

    canvas = tk.Canvas(root, cursor="cross", highlightthickness=0, bg="black")
    canvas.pack(fill="both", expand=True)

    # 把快照画到画布上（作为背景），再叠半透明遮罩
    _photo = ImageTk.PhotoImage(snapshot)
    canvas.create_image(0, 0, image=_photo, anchor="nw")
    canvas._photo = _photo   # 防止被 GC

    state = {"box": None, "win": None, "inset": 0, "hover": None,
             "dragging": False, "drag_start": None, "drag_cur": None}
    result = {"rect": None, "cancelled": False}
    last_cursor = {"x": mw // 2, "y": mh // 2}
    DRAG_THRESHOLD = 5   # 位移小于此值视为单击

    # 初始选框 = 前台窗口
    if fg:
        _c = (max(0, fg[0] - ml), max(0, fg[1] - mt),
              min(mw, fg[2] - ml), min(mh, fg[3] - mt))
        if _c[2] - _c[0] > 40 and _c[3] - _c[1] > 40:
            state["win"] = _c
            state["hover"] = _c
            state["box"] = _c

    def to_screen(cx, cy):
        return cx + ml, cy + mt

    def screen_rect_to_canvas(r):
        return (max(0, r[0] - ml), max(0, r[1] - mt),
                min(mw, r[2] - ml), min(mh, r[3] - mt))

    def window_at(cx, cy):
        """返回包含 (cx,cy) 的最小窗口（canvas 坐标），无则 None。"""
        sx, sy = to_screen(cx, cy)
        best = None
        best_area = None
        for r in win_rects:
            if r[0] <= sx < r[2] and r[1] <= sy < r[3]:
                area = (r[2] - r[0]) * (r[3] - r[1])
                if best_area is None or area < best_area:
                    best = r
                    best_area = area
        if best is None:
            return None
        return screen_rect_to_canvas(best)

    def redraw():
        # 保留快照背景，只清除其余元素
        canvas.delete("all")
        canvas.create_image(0, 0, image=_photo, anchor="nw")
        mx, my = last_cursor["x"], last_cursor["y"]

        # 选框外的压暗遮罩（先画，选框区域留亮）
        _sel = state["box"]
        if _sel:
            x0, y0, x1, y1 = _sel
            canvas.create_rectangle(0, 0, mw, y0, fill="#000000", stipple="gray50")
            canvas.create_rectangle(0, y1, mw, mh, fill="#000000", stipple="gray50")
            canvas.create_rectangle(0, y0, x0, y1, fill="#000000", stipple="gray50")
            canvas.create_rectangle(x1, y0, mw, y1, fill="#000000", stipple="gray50")
        else:
            canvas.create_rectangle(0, 0, mw, mh, fill="#000000", stipple="gray75")

        # 十字准星
        canvas.create_line(mx, 0, mx, mh, fill="#00e0ff", width=1, dash=(4, 4))
        canvas.create_line(0, my, mw, my, fill="#00e0ff", width=1, dash=(4, 4))
        if state["dragging"] and state["drag_start"] and state["drag_cur"]:
            # 拖拽中：绘制实时矩形
            sx, sy = state["drag_start"]
            cx, cy = state["drag_cur"]
            dx0, dy0 = min(sx, cx), min(sy, cy)
            dx1, dy1 = max(sx, cx), max(sy, cy)
            canvas.create_rectangle(dx0, dy0, dx1, dy1, outline="#00e0ff", width=2)
            canvas.create_rectangle(dx0, dy0, dx1, dy1, outline="#ffffff", width=1)
            canvas.create_text(dx0 + 6, max(dy0 - 14, 12), anchor="w", fill="#00e0ff",
                             font=("Consolas", 11), text=f"{dx1-dx0} x {dy1-dy0}")
            canvas.create_text(mw // 2, mh - 44,
                             text="松开鼠标以截取此区域  |  Esc取消",
                             fill="#aaa", font=("Microsoft YaHei", 10))
        elif state["box"]:
            x0, y0, x1, y1 = state["box"]
            canvas.create_rectangle(x0, y0, x1, y1, outline="#00e0ff", width=3)
            canvas.create_text(x0 + 6, max(y0 - 14, 12), anchor="w", fill="#00e0ff",
                             font=("Consolas", 11), text=f"{x1-x0} x {y1-y0}")
            canvas.create_text(mw // 2, mh - 44,
                             text=f"单击确认  |  按住拖拽可自选区域  |  ↑↓ 向内收缩({state['inset']}px)  |  Esc取消",
                             fill="#aaa", font=("Microsoft YaHei", 10))
        else:
            # 实时高亮鼠标下最小窗口（微信的悬停预览）
            if state["hover"]:
                x0, y0, x1, y1 = state["hover"]
                canvas.create_rectangle(x0, y0, x1, y1, outline="#00e0ff", width=2,
                                       dash=(6, 3))
                canvas.create_text(x0 + 6, max(y0 - 14, 12), anchor="w", fill="#00e0ff",
                                 font=("Consolas", 11), text=f"{x1-x0} x {y1-y0}")
            canvas.create_text(mw // 2, 30,
                             text="移动鼠标选择窗口  |  单击确认  |  ↑↓ 收缩  |  Esc取消",
                             fill="white", font=("Microsoft YaHei", 13))

    def on_motion(e):
        last_cursor["x"], last_cursor["y"] = e.x, e.y
        if state["dragging"]:
            state["drag_cur"] = (e.x, e.y)
        else:
            # 实时高亮鼠标下最小窗口（窗口变化时才重置收缩量）
            w = window_at(e.x, e.y)
            if w and w != state["win"]:
                state["win"] = w
                state["inset"] = 0
                state["hover"] = w
                state["box"] = w
        redraw()

    def on_press(e):
        """按下鼠标：开始拖拽，记录起点。"""
        last_cursor["x"], last_cursor["y"] = e.x, e.y
        state["dragging"] = True
        state["drag_start"] = (e.x, e.y)
        state["drag_cur"] = (e.x, e.y)
        redraw()

    def on_drag(e):
        """拖动中：实时更新矩形。"""
        last_cursor["x"], last_cursor["y"] = e.x, e.y
        if state["dragging"]:
            state["drag_cur"] = (e.x, e.y)
            redraw()

    def on_release(e):
        """松开鼠标：
        - 位移很小 → 视为单击，走原有窗口吸附逻辑
        - 位移较大 → 使用拖拽的矩形
        """
        cx, cy = e.x, e.y
        last_cursor["x"], last_cursor["y"] = cx, cy
        was_dragging = state["dragging"]
        start = state["drag_start"]
        state["dragging"] = False
        state["drag_start"] = None
        state["drag_cur"] = None

        if was_dragging and start:
            sx, sy = start
            moved = max(abs(cx - sx), abs(cy - sy))
            if moved >= DRAG_THRESHOLD:
                # 拖拽模式：用拖拽矩形
                dx0, dy0 = min(sx, cx), min(sy, cy)
                dx1, dy1 = max(sx, cx), max(sy, cy)
                if dx1 - dx0 >= 4 and dy1 - dy0 >= 4:
                    sl, st = to_screen(dx0, dy0)
                    er, eb = to_screen(dx1, dy1)
                    result["rect"] = (sl, st, er, eb)
                    result["mode"] = "drag"
                    log2(f"拖拽选区: ({dx0},{dy0})-({dx1},{dy1})")
                    root.destroy()
                else:
                    redraw()
                return

        # 单击模式：沿用原有逻辑（确认当前窗口框）
        log2(f"单击 at ({cx+ml},{cy+mt}) 当前box={state['box']}")
        if state["box"]:
            x0, y0, x1, y1 = state["box"]
            sl, st = to_screen(x0, y0)
            er, eb = to_screen(x1, y1)
            result["rect"] = (sl, st, er, eb)
            result["mode"] = "window"
            root.destroy()

    def apply_inset(delta):
        """↑↓ 向内收缩/扩展选框（锁定后微调）。"""
        if not state["win"]:
            return
        state["inset"] = max(0, state["inset"] + delta)
        x0, y0, x1, y1 = state["win"]
        i = state["inset"]
        nx0, ny0, nx1, ny1 = x0 + i, y0 + i, x1 - i, y1 - i
        if nx1 > nx0 + 20 and ny1 > ny0 + 20:
            state["box"] = (nx0, ny0, nx1, ny1)
        else:
            state["inset"] = max(0, state["inset"] - delta)
        redraw()
    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    canvas.bind("<Double-Button-1>", lambda e: None)
    canvas.bind("<Motion>", on_motion)
    root.bind("<Escape>", lambda e: (result.update(cancelled=True), root.destroy()))
    root.bind("<Up>", lambda e: apply_inset(4))
    root.bind("<Down>", lambda e: apply_inset(-4))

    redraw()
    root.mainloop()
    if result["cancelled"]:
        return None, 0, "none", None
    return result["rect"], 0, result.get("mode", "window"), snapshot


def do_capture(args):
    def _log(msg):
        log_write(msg)

    if getattr(args, "delay", 0) and args.delay > 0:
        time.sleep(args.delay)

    if getattr(args, "rect", None):
        x, y, w, h = args.rect
        rect = (x, y, x + w, y + h)
        margin = args.margin
        sel_mode = "window"
        snapshot = None
    elif getattr(args, "auto", False):
        mon = mss.MSS().monitors[0]
        rect = (mon["left"], mon["top"],
                mon["left"] + mon["width"], mon["top"] + mon["height"])
        margin = args.margin
        sel_mode = "window"
        snapshot = None
    else:
        # 直接在本进程内跑 tkinter 蒙层（pythonw 下可正常工作）
        # 不再启动子进程，避免启动开销导致慢
        mon = monitor_containing(*cursor_pos())
        rect, margin, sel_mode, snapshot = select_region(mon)
        if not rect:
            print("已取消。")
            return None

    l, t, r, b = rect
    if r - l < 4 or b - t < 4:
        print("选区太小，已取消。")
        return None

    # 快照的屏幕原点（用于把屏幕坐标转成快照内坐标）
    snapshot_origin = (mon["left"], mon["top"]) if snapshot is not None else (0, 0)

    if snapshot is not None:
        # 使用预先截取的快照：保留网页下拉框等瞬时 UI 状态
        _cl = l - snapshot_origin[0]
        _ct = t - snapshot_origin[1]
        _cr = r - snapshot_origin[0]
        _cb = b - snapshot_origin[1]
        _log("快照裁剪: 选区(%d,%d)-(%d,%d) 原点(%d,%d) 快照内(%d,%d)-(%d,%d) 快照尺寸=%s" % (
            l, t, r, b, snapshot_origin[0], snapshot_origin[1],
            _cl, _ct, _cr, _cb, snapshot.size))
        img = snapshot.crop((_cl, _ct, _cr, _cb))
    else:
        img = mss.MSS().grab({"left": l, "top": t, "width": r - l, "height": b - t})
        img = Image.frombytes("RGB", (r - l, b - t), img.rgb)

    rgb = np.asarray(img)

    if sel_mode == "drag":
        # 拖拽模式：用户已精确指定区域，直接用原图，不再做边缘识别
        x0, y0, x1, y1 = 0, 0, img.width, img.height
        content_box = (0, 0, img.width, img.height)
        _log("拖拽模式: 使用原始矩形 %sx%s" % (img.width, img.height))
    else:
        # 窗口模式：先去边框，再识别顶部栏 + 内容边缘
        fx0, fy0, fx1, fy1 = trim_window_frame(rgb)
        _log("去边框: (%s,%s)-(%s,%s) (原 %sx%s)" % (
            fx0, fy0, fx1, fy1, img.width, img.height))
        img = img.crop((fx0, fy0, fx1, fy1))
        rgb = np.asarray(img)

        # 用颜色识别窗口顶部栏的下边界（去掉标题栏/工具栏）
        top_cut = find_toolbar_bottom(rgb.astype(np.float32))
        _log("顶部栏下边界: y=%s (窗口高 %s)" % (top_cut, img.height))

        # 用方差法找内容边界（比颜色距离法更稳：照片里有白色衣服也不受影响）
        x0, y0, x1, y1 = find_content_by_variance(rgb, threshold=args.threshold)
        # 顶部栏下边界优先（top_cut 识别成功时强制用它）
        if top_cut > 0:
            y0 = top_cut
        _log("裁剪区域: (%s,%s)-(%s,%s)" % (x0, y0, x1, y1))
        # 向外扩大 margin，避免边缘像素被漏掉
        x0 = max(0, x0 - args.margin)
        y0 = max(0, y0 - args.margin)
        x1 = min(img.width, x1 + args.margin)
        y1 = min(img.height, y1 + args.margin)
        content_box = (x0, y0, x1, y1)

    rgb_out = img.crop((x0, y0, x1, y1))
    if sel_mode == "drag":
        # 拖拽模式：保留原始像素（不做透明化），用户已明确指定范围
        rgba_out = rgb_out.convert("RGBA")
    else:
        # 背景色取内容框外一圈（避开深色标题栏），透明化只对裁剪后的图做
        bg = background_color_ring(np.asarray(img), content_box)
        rgba_out = transparent_background(rgb_out, bg, args.threshold)
        # 裁掉四周完全透明的边带，让 PNG 只包含内容
        rgba_out = crop_transparent_borders(rgba_out)

    out = rgba_out if args.transparent else rgb_out
    path = None
    if getattr(args, "out", None):
        out.save(args.out)
        path = args.out
        print(f"已保存到 {args.out}")
    if getattr(args, "clipboard", True):
        copy_to_clipboard(out)
        print(f"已复制到剪贴板 ({out.width} x {out.height})")

    return out, path


def run_daemon(args):
    def log(msg):
        log_write(msg)

    # 单实例锁：已驻留则直接退出，避免重复注册抢走 Ctrl+Alt+Q
    kernel32.CreateMutexW(None, False, "Global\\Shottrim_SingleInstance")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        print("Shottrim 已在后台运行。右键托盘图标可退出。")
        sys.exit(0)

    try:
        mods, vk = parse_hotkey(args.hotkey)
    except ValueError as e:
        sys.exit(f"快捷键错误: {e}")
    if not user32.RegisterHotKey(None, HOTKEY_ID, mods, vk):
        # 尝试 Ctrl+Alt+Q 作为备选
        mods_ctrl_alt, vk_q = parse_hotkey("ctrl+alt+q")
        if user32.RegisterHotKey(None, HOTKEY_ID, mods_ctrl_alt, vk_q):
            log(f"Alt+Q 被占用，已自动切换到 Ctrl+Alt+Q")
            args.hotkey = "ctrl+alt+q"
        else:
            err = ctypes.get_last_error()
            sys.exit(f"Alt+Q 和 Ctrl+Alt+Q 均已被占用（错误码 {err}）。请手动释放后重试。")
    log(f"驻留启动，快捷键 {format_hotkey(mods, vk)} 注册成功")

    tray = Tray()
    tray.add()
    print(f"Shottrim 已驻留后台。快捷键: {format_hotkey(mods, vk)}")
    print("按下快捷键 -> 弹出选框 -> 确认 -> 复制到剪贴板")

    msg = wintypes.MSG()
    try:
        while True:
            ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret == -1:
                log(f"GetMessageW 出错（错误码 {ctypes.get_last_error()}），退出驻留")
                break
            if ret == 0:
                break
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                log("收到热键，开始截图")
                try:
                    res = do_capture(args)
                    if res:
                        out, path = res
                        log(f"截图完成 {out.width}x{out.height}")
                        tray.balloon("Shottrim", f"已复制到剪贴板 ({out.width}×{out.height})")
                    else:
                        log("截图取消或未识别到内容")
                except BaseException as e:
                    import traceback
                    tb = traceback.format_exc()
                    log("截图异常: " + tb)
                    try:
                        tray.balloon("Shottrim", f"截图失败：{e}")
                    except Exception:
                        pass
                    log_write(tb)
            elif (msg.hWnd == tray.hwnd and msg.message == Tray.WM_TRAYICON
                  and msg.lParam in (0x0205, 0x007B)):  # WM_RBUTTONUP / WM_CONTEXTMENU
                tray.show_menu()
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
    finally:
        tray.close()
        user32.UnregisterHotKey(None, HOTKEY_ID)


class Tray:
    NIF_MESSAGE = 0x1
    NIF_ICON = 0x2
    NIF_TIP = 0x4
    NIF_INFO = 0x10
    NIIF_INFO = 0x1
    WM_TRAYICON = 0x8001  # WM_APP + 1
    MENU_EXIT = 1

    def __init__(self):
        self.hwnd = None
        self.nid = None
        self.ok = False

    def add(self):
        try:
            self.hwnd = user32.CreateWindowExW(0, "STATIC", "shottrim", 0, 0, 0, 0, 0,
                                               None, None, None, None)
            nid = self._struct()()
            nid.cbSize = ctypes.sizeof(nid)
            nid.hWnd = self.hwnd
            nid.uID = 1
            nid.uFlags = self.NIF_ICON | self.NIF_TIP | self.NIF_MESSAGE
            nid.uCallbackMessage = self.WM_TRAYICON
            nid.hIcon = user32.LoadIconW(None, 32512)
            nid.szTip = "Shottrim"
            if not shell32.Shell_NotifyIconW(0, ctypes.byref(nid)):
                return
            self.nid = nid
            self.ok = True
        except Exception:
            pass

    def show_menu(self):
        """右键菜单：退出。"""
        if not self.hwnd:
            return
        menu = user32.CreatePopupMenu()
        if not menu:
            return
        user32.AppendMenuW(menu, 0x0000, self.MENU_EXIT, "退出 Shottrim")
        # 让菜单获得前台焦点，否则点击外部无法收起
        user32.SetForegroundWindow(self.hwnd)
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        # TPM_RIGHTBUTTON | TPM_RETURNCMD：右键菜单并返回选中项
        cmd = user32.TrackPopupMenu(menu, 0x0002 | 0x0100, pt.x, pt.y, 0, self.hwnd, None)
        user32.DestroyMenu(menu)
        if cmd == self.MENU_EXIT:
            user32.PostQuitMessage(0)

    def balloon(self, title, message):
        if not self.ok:
            return
        try:
            self.nid.uFlags = self.NIF_INFO
            self.nid.szInfo = message
            self.nid.szInfoTitle = title
            self.nid.dwInfoFlags = self.NIIF_INFO
            shell32.Shell_NotifyIconW(2, ctypes.byref(self.nid))
        except Exception:
            pass

    def close(self):
        if self.nid is not None:
            try:
                shell32.Shell_NotifyIconW(1, ctypes.byref(self.nid))
            except Exception:
                pass
        if self.hwnd:
            try:
                user32.DestroyWindow(self.hwnd)
            except Exception:
                pass

    @staticmethod
    def _struct():
        class NOTIFYICONDATAW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("hWnd", wintypes.HWND),
                ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT),
                ("uCallbackMessage", wintypes.UINT),
                ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128),
                ("dwState", wintypes.DWORD),
                ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256),
                ("uTimeoutOrVersion", wintypes.UINT),
                ("szInfoTitle", wintypes.WCHAR * 64),
                ("dwInfoFlags", wintypes.DWORD),
                ("guidItem", ctypes.c_byte * 16),
                ("hBalloonIcon", wintypes.HICON),
            ]
        return NOTIFYICONDATAW


DEFAULT_CONFIG = {
    "hotkey": "alt+q",
    "threshold": 30,
    "margin": 0,
    "transparent": True,
    "clipboard": True,
    "out": None,
}


def _appdata_dir():
    """用户数据目录：优先 %APPDATA%（装到只读目录时也能写），失败回退脚本目录。"""
    base = os.environ.get("APPDATA") or os.path.dirname(os.path.abspath(__file__))
    d = os.path.join(base, "Shottrim")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        d = os.path.dirname(os.path.abspath(__file__))
    return d


def _config_path():
    return os.path.join(_appdata_dir(), "config.json")


def _log_path():
    base = os.environ.get("LOCALAPPDATA") or os.path.dirname(os.path.abspath(__file__))
    d = os.path.join(base, "Shottrim")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        d = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(d, "shottrim.log")


def log_write(msg):
    """写日志（带时间戳，超过 1MB 轮转备份）。"""
    try:
        p = _log_path()
        if os.path.exists(p) and os.path.getsize(p) > 1_000_000:
            try:
                os.replace(p, p + ".1")
            except Exception:
                pass
        with open(p, "a", encoding="utf-8") as f:
            f.write(time.strftime("[%H:%M:%S] ") + str(msg) + "\n")
    except Exception:
        pass


def load_config():
    """读取配置文件；文件缺失或损坏时回退默认值。"""
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(_config_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for k in DEFAULT_CONFIG:
                if k in data:
                    cfg[k] = data[k]
    except Exception:
        pass
    return cfg


def save_config(cfg):
    """把当前生效配置写入 config.json（install-autostart 时持久化）。"""
    try:
        payload = {k: cfg.get(k, DEFAULT_CONFIG[k]) for k in DEFAULT_CONFIG}
        with open(_config_path(), "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def install_autostart(args):
    # 持久化当前生效配置，daemon 启动时读取
    save_config(vars(args))
    script = os.path.abspath(__file__)
    exe_dir = os.path.dirname(sys.executable)
    pyw = os.path.join(exe_dir, "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable

    # 只传 --daemon，其余参数从 shottrim.json 读取，避免参数散落在 vbs 里
    cmd = f'"{pyw}" "{script}" --daemon'
    vbs = f'Set ws = CreateObject("WScript.Shell")\nws.Run "{cmd.replace(chr(34), chr(34) * 2)}", 0, False\n'
    vbs_path = os.path.join(os.path.dirname(script), "shottrim_daemon.vbs")
    with open(vbs_path, "w", encoding="utf-8") as f:
        f.write(vbs)

    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                         r"Software\Microsoft\Windows\CurrentVersion\Run",
                         0, winreg.KEY_SET_VALUE)
    winreg.SetValueEx(key, "Shottrim", 0, winreg.REG_SZ, f'wscript.exe "{vbs_path}"')
    winreg.CloseKey(key)

    try:
        subprocess.Popen(["wscript.exe", vbs_path])
        started = True
    except Exception:
        started = False

    print("已设置开机自启。")
    print(f"  快捷键: {args.hotkey}")
    print(f"  启动脚本: {vbs_path}")
    print("  已在后台启动。" if started else "  未能立即启动。")


def uninstall_autostart():
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Run",
                             0, winreg.KEY_SET_VALUE)
        winreg.DeleteValue(key, "Shottrim")
        winreg.CloseKey(key)
        print("已从开机自启移除。")
    except FileNotFoundError:
        print("未找到自启项。")
    vbs_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shottrim_daemon.vbs")
    if os.path.exists(vbs_path):
        os.remove(vbs_path)
        print("已删除启动脚本。")


def main():
    cfg = load_config()
    ap = argparse.ArgumentParser(description="精准边缘截图工具")
    ap.add_argument("--rect", nargs=4, type=int, metavar=("X", "Y", "W", "H"),
                    help="直接指定区域")
    ap.add_argument("--delay", type=float, default=0, help="弹出前等待秒数")
    ap.add_argument("--threshold", type=float, default=argparse.SUPPRESS,
                    help=f"背景色判定容差（默认 {cfg['threshold']}，越大越激进）")
    ap.add_argument("--margin", type=int, default=argparse.SUPPRESS,
                    help=f"内容四周额外边距（默认 {cfg['margin']}）")
    ap.add_argument("--transparent", action=argparse.BooleanOptionalAction,
                    default=argparse.SUPPRESS, help="背景做成透明 PNG")
    ap.add_argument("--clipboard", action=argparse.BooleanOptionalAction,
                    default=argparse.SUPPRESS, help="复制到剪贴板")
    ap.add_argument("--out", default=argparse.SUPPRESS, help="保存图片到指定路径")
    ap.add_argument("--daemon", action="store_true", help="后台驻留")
    ap.add_argument("--hotkey", default=argparse.SUPPRESS,
                    help=f"全局快捷键（默认 {cfg['hotkey']}）")
    ap.add_argument("--auto", action="store_true", help="自动截取前台窗口")
    ap.add_argument("--install-autostart", action="store_true", help="注册开机自启")
    ap.add_argument("--uninstall-autostart", action="store_true", help="移除开机自启")
    args = ap.parse_args()

    # 命令行未显式指定的参数，回落到配置文件
    for k, v in cfg.items():
        if not hasattr(args, k):
            setattr(args, k, v)

    if args.uninstall_autostart:
        uninstall_autostart()
    elif args.install_autostart:
        install_autostart(args)
    elif args.daemon:
        run_daemon(args)
    else:
        do_capture(args)


if __name__ == "__main__":
    main()