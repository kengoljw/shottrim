# Shottrim — 精准边缘截图工具

> 按 **Alt+Q**，自动吸附窗口、识别图像边缘，只截取图片本身，去掉窗口背景，结果直接进剪贴板（可选落盘）。

![界面示意](README_demo.png)

## 功能特性

| 特性 | 说明 |
|------|------|
| **全局快捷键** | `Alt+Q` 召唤（被占用时自动切换 `Ctrl+Alt+Q`） |
| **窗口实时吸附** | 蒙层出现前枚举所有窗口，鼠标移动实时高亮鼠标下最小的窗口，单击确认 |
| **边缘识别** | 局部方差 + 形态学 + 连通区域分析检测内容边界，不依赖背景色具体值 |
| **透明背景** | 可选把窗口背景变成透明（PNG alpha 通道），只保留图像本身 |
| **剪贴板输出** | 结果写入剪贴板（PNG + CF_DIB 双格式，保留 alpha），Ctrl+V 即可粘贴 |
| **落盘输出** | `--out` 保存为文件，不依赖剪贴板 |
| **开机自启** | 注册表 `HKCU\...\Run` 项，开机自动后台驻留 |
| **配置持久化** | 参数写入 `shottrim.json`，重启后沿用 |
| **托盘退出** | 右键托盘图标退出驻留 |
| **单实例锁** | 重复启动直接提示已在运行，不抢快捷键 |

## 使用方法

### 1. 安装依赖

```bash
pip install mss pillow numpy scipy
```

程序启动时会自检依赖，缺哪个会给出对应的安装命令。

### 2. 运行

```bash
# 前台运行（调试用）
python shottrim.py

# 后台驻留（推荐）
python shottrim.py --daemon

# 注册开机自启并立即启动（把当前参数写入 shottrim.json）
python shottrim.py --install-autostart

# 取消开机自启
python shottrim.py --uninstall-autostart
```

### 3. 截图流程

1. 切到要截图的窗口（浏览器、图片查看器等）
2. 按 **Alt+Q** → 全屏出现半透明蒙层 + 十字准星
3. 移动鼠标到目标窗口 → 蓝色框实时贴住该窗口，显示尺寸
4. 按 **↑ / ↓** 向内收缩（去掉窗口边框/工具栏），移动鼠标可重新吸附其他窗口
5. **单击** 确认 → 自动识别图像边缘 → 结果写入剪贴板
6. 到目标窗口 **Ctrl+V** 粘贴即可

按住鼠标拖拽可自选矩形区域，松开即截取。

### 4. 命令行参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--hotkey` | `alt+q` | 全局快捷键组合 |
| `--threshold` | `30` | 背景判定容差，同时影响边缘识别与透明化（越大越激进） |
| `--margin` | `0` | 内容四周额外边距（像素） |
| `--transparent` | 开启 | 背景做成透明 PNG |
| `--no-transparent` | — | 关闭透明，保留原背景色 |
| `--clipboard` | 开启 | 结果复制到剪贴板 |
| `--no-clipboard` | — | 不复制剪贴板 |
| `--out PATH` | 无 | 保存图片到指定路径 |
| `--auto` | — | 自动截取整个前台窗口（跳过交互） |
| `--rect X Y W H` | — | 直接指定区域，跳过交互 |
| `--delay N` | `0` | 弹出选区前等待 N 秒 |
| `--daemon` | — | 后台驻留，全局快捷键召唤 |
| `--install-autostart` | — | 注册开机自启并立即启动 |
| `--uninstall-autostart` | — | 移除开机自启 |

### 5. 配置持久化

`--install-autostart` 会把当前生效的 `--hotkey` / `--threshold` / `--margin` / `--transparent` / `--clipboard` / `--out` 写入脚本同目录的 `shottrim.json`，后台驻留启动时读取。命令行显式传参优先于配置文件。

## 技术要点

- **窗口枚举**：`EnumWindows` + `DWMWA_EXTENDED_FRAME_BOUNDS`，蒙层创建前缓存，鼠标移动时找包含鼠标的最小窗口
- **边缘检测**：局部方差 + 形态学闭运算 + 连通区域分析，先降采样到半分辨率做识别再映射回原图，4K 图识别显著提速
- **剪贴板**：PNG（浏览器粘贴）+ `BITMAPV4HEADER`/`BI_BITFIELDS`（原生应用），打开失败自动重试、失败句柄不泄漏
- **后台驻留**：`RegisterHotKey` + `GetMessageW` 消息循环，`pythonw.exe` 无控制台运行，托盘右键退出
- **单实例锁**：`CreateMutexW` 命名互斥量，避免重复驻留抢快捷键

## 文件说明

| 文件 | 说明 |
|------|------|
| `shottrim.py` | 主程序（单文件，Windows 专用） |
| `shottrim.json` | 配置文件（`--install-autostart` 时生成） |
| `shottrim_daemon.vbs` | 开机自启脚本（无窗口启动 pythonw） |
| `.gitignore` | 忽略 `__pycache__`、`.log` 等 |

## 已知限制

- 复杂背景下边缘识别可能不准（可通过 `--threshold` 调整）
- 仅支持 Windows（依赖 Win32 API）

## 许可证

MIT
