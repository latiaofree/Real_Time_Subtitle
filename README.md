<h1 align="center">Real-Time Subtitle Bar (实时翻译字幕条)</h1>

<p align="center">
  <b>专为低配显卡打造！基于 Faster-Whisper 与 WASAPI Loopback 的极限毫秒级流式桌面双语字幕。</b>
</p>

## 🚀 核心看点 (Why it's Fast?)

这款应用专门为了能在老旧的 **GTX 1050Ti (4GB 显存)** 或同等低配设备上实现“边说边出字”而开发。
通过一套硬核的“三步榨干延迟”架构，它甚至能在某些场景下比原生商业软件还要快：

1. **底层听诊器级录音**：彻底抛弃高层的通用库抓取，使用 `pyaudiowpatch` 直接在系统底层拦截 **WASAPI Loopback 默认渲染音频(声卡主通道流)**，实现全 Windows 原生声音百分百捕获，无需繁杂的虚拟声卡设置。
2. **变态级微秒断句 (VAD)**：将 `Silero-VAD` 的静息感知极限压缩至 **0.15 秒**！只要视频里的说话人稍微喘一口气，哪怕只是断了零点一秒，这段被保存了上下文的切片音频立刻就被砸进 GPU。如果语速极快不换气，系统也会每 **1.5 秒强制斩断**一次，实现纯正的像素级伪流式滚字！
3. **极速零样本泛化翻译 (Zero-shot Translation)**：通过直接调用 `Whisper` 内部大模型的 `task="translate"` 参数设定，它不仅能光速听懂并上屏英语，**当侦测到音频是德语、法语甚至韩语动漫时**，它会在内部转录途中将其顺带转换为纯正英语！随后由基于 `httpx` Session 连接池秒发的 Google Trans 在 0.1秒内翻译出纯正中文！

> **运行表现：** 4G显存在运行 `tiny + int8` 精度时游刃有余，显卡占用极低。您不仅能看懂无字视频，甚至还能同时玩游戏。

---

## 📸 界面特性 (UI)

- **无感沉浸：**纯透黑底，永远置顶，无论切到哪里都停靠在屏幕下方。
- **防鬼影点穿：**真正的幽灵窗口，您的鼠标点上去会直接穿透到背后的游戏或网页上，完全不影响您的任何电脑操作！
- **发光描边阴影：**即便背后的视频纯白耀眼，也能看清黄白交错的立体双语字体。

---

## 🛠️ 安装与运行指南 (Quick Start)

为了避免污染您的全局环境，请一定使用虚拟环境 (如 `conda`或 `venv`)：

**1. 准备 CUDA 加速框架 (千万不要漏看)**
在安装项目前，请根据您的老旧显卡，前往 [PyTorch 官网](https://pytorch.org/) 选取符合您的平台和CUDA版本，安装带 GPU 的 torch。
例如 (针对老黄 CUDA 11.8):
```bash
pip3 install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
```

**2. 安装本项目极速依赖**
```bash
git clone https://github.com/latiaofree/Real_Time_Subtitle.git
cd Real_Time_Subtitle
pip install -r requirements.txt
```

**3. 开动雷达！**
```bash
python main.py
```
> 现在，随便打开一部浏览器中没有字幕的英语或者德语法语短片，您将体验到“弹无虚发”的出字快感！

---

## 📦 架构说明 (Architecture)

```text
[ Win系统混音器 ] -> [ WASAPI 底层 Loopback 抓取 ] -> (多声道降维+16kHz硬重采样)
       ↓
[ Silero-VAD 探测 ] -> (0.15秒静息断句 / 1.5秒强切) -> 张量化 (Tensor)
       ↓
[ Whisper Tiny(int8) ] -> (自动判断语种 / 零样本直翻为英文)
       ↓
[ asyncio 并发池 ] -> (基于长连接的 googletrans) -> 简体中文
       ↓
[ PySide6 渲染 ] -> Qt Signal 安全更新 -> <无边框点击穿透窗口>
```

---

## 📜 许可证 (License)

本项目基于 [MIT 许可证](LICENSE) 发布，您可以自由地研究、修改这款为低显存挣扎的极客小工具！

*If you got any issue just open it, happy hacking!*
