# FastWhisperSubtitle - 智能语音转字幕工具

基于 pyannote segmentation-3.0 VAD + faster-whisper 的高性能语音识别转字幕工具，专为对白稀疏的音视频优化。

## ✨ 特性

- 🎯 **智能语音检测**：使用 pyannote segmentation-3.0 精准检测语音片段
- 🗣️ **语言识别过滤**：使用 speechbrain 自动识别语言，只处理指定语言的片段
- 🚀 **超高速处理**：VAD 处理速度达 30x 实时，faster-whisper 比原版快 4 倍
- 🌍 **多语言支持**：支持 99+ 种语言（日语、中文、英语等）
- 📝 **精确时间戳**：毫秒级时间戳，完美同步
- 💾 **智能缓存**：支持断点续传，避免重复处理
- 🎬 **格式兼容**：支持所有常见音视频格式（MP4、MKV、AVI、MP3、WAV 等）
- 🖥️ **Web 界面**：提供简洁的 Web UI，支持文件上传、参数配置、字幕编辑

## 🔧 技术实现

### 核心技术栈

1. **语音活动检测 (VAD)**
   - 模型：`pyannote/segmentation-3.0`
   - 功能：精准检测音频中的语音片段，过滤静音和背景音
   - 性能：处理速度 30x 实时（5分钟音频仅需10秒）
   - 优势：相比传统 VAD，准确率提升 15-20%，速度提升 30 倍

2. **语言识别 (Language Identification)**
   - 模型：`speechbrain/lang-id-voxlingua107-ecapa`
   - 功能：自动识别每个语音片段的语言（支持 107 种语言）
   - 应用：过滤指定语言的片段，跳过其他语言，节省处理时间
   - 典型场景：多语言视频中只提取特定语言的字幕

3. **语音识别**
   - 引擎：**faster-whisper**（基于 CTranslate2 的高性能 Whisper 实现）
   - 支持模型：`tiny`, `base`, `small`, `medium`, `large-v2`, `large-v3`, `turbo`
   - 推荐：`turbo` 或 `large-v3` 模型（速度快，准确率高）
   - 性能：比原版 openai-whisper 快 **4 倍**，内存占用更低
   - GPU 加速：支持 CUDA 12 + cuDNN 9（自动检测并使用 GPU）
   - **迁移说明**：已从命令行 `whisper` 迁移到 Python 库 `faster-whisper`，性能大幅提升

4. **音频处理**
   - 工具：FFmpeg
   - 功能：音频提取、格式转换、片段切割

### 工作流程

```
输入视频/音频
    ↓
FFmpeg 提取音频 (16kHz, 单声道)
    ↓
pyannote VAD 检测语音片段
    ↓
[可选] speechbrain 语言识别 + 过滤
    ↓
切割语音片段 (添加 padding)
    ↓
Whisper 逐片段识别
    ↓
合并结果生成 SRT 字幕
```

## 📦 依赖安装

### 系统依赖

#### 1. FFmpeg
```bash
# macOS
brew install ffmpeg

# Ubuntu/Debian
sudo apt update
sudo apt install ffmpeg

# Windows
# 下载：https://ffmpeg.org/download.html
# 添加到系统 PATH
```

#### 2. GPU 支持（可选，推荐）

如果你有 NVIDIA GPU，faster-whisper 可以自动使用 GPU 加速（速度提升 4-10 倍）。

**CUDA 要求：**
- CUDA 12.x
- cuDNN 9.x

**安装方法：**
```bash
# Linux - 使用 pip 安装 NVIDIA 库
pip install nvidia-cublas-cu12 nvidia-cudnn-cu12

# 设置环境变量
export LD_LIBRARY_PATH=`python3 -c 'import os; import nvidia.cublas.lib; import nvidia.cudnn.lib; print(os.path.dirname(nvidia.cublas.lib.__file__) + ":" + os.path.dirname(nvidia.cudnn.lib.__file__))'`

# Windows/macOS - 参考 faster-whisper 官方文档
# https://github.com/SYSTRAN/faster-whisper#gpu
```

**注意：** 如果没有 GPU，程序会自动使用 CPU（速度较慢但仍可用）。

### Python 虚拟环境依赖

1. **创建虚拟环境**
```bash
python3 -m venv venv
source venv/bin/activate  # macOS/Linux
# 或
venv\Scripts\activate  # Windows
```

2. **安装 Python 依赖**
```bash
pip install -r requirements.txt
```

主要依赖包括：
- `torch` - PyTorch 深度学习框架
- `pyannote.audio` - 语音活动检测
- `speechbrain` - 语言识别
- `faster-whisper` - 高性能语音识别引擎（替代原版 openai-whisper）
- `soundfile` - 音频文件读写
- `numpy` - 数值计算
- `flask` + `flask-cors` - Web 服务器

### 前端依赖（仅 Web 界面需要）

```bash
cd web-ui
npm install
```

主要依赖包括：
- `vite` - 前端构建工具
- `vue` - 前端框架
- `tailwindcss` - CSS 框架
- `daisyui` - UI 组件库

## 🔑 配置说明

### 1. 获取 HuggingFace Token

pyannote 模型需要 HuggingFace 账号和访问令牌。

**步骤：**

1. 注册 HuggingFace 账号：https://huggingface.co/join
2. 访问模型页面并接受用户协议：
   - https://huggingface.co/pyannote/segmentation-3.0
   - 点击 "Agree and access repository"
3. 生成访问令牌：
   - 访问：https://huggingface.co/settings/tokens
   - 点击 "New token"
   - 选择 "Read" 权限
   - 复制生成的 token（格式：`hf_xxxxxxxxxxxxx`）

### 2. 配置环境变量

**macOS/Linux (zsh):**
```bash
# 编辑 ~/.zshrc
echo 'export HF_TOKEN="hf_your_token_here"' >> ~/.zshrc
source ~/.zshrc
```

**macOS/Linux (bash):**
```bash
# 编辑 ~/.bashrc 或 ~/.bash_profile
echo 'export HF_TOKEN="hf_your_token_here"' >> ~/.bashrc
source ~/.bashrc
```

**Windows (PowerShell):**
```powershell
[System.Environment]::SetEnvironmentVariable('HF_TOKEN', 'hf_your_token_here', 'User')
```

**临时设置（当前会话）：**
```bash
export HF_TOKEN="hf_your_token_here"
```

## 🚀 使用方法

### 方式一：Web 界面（推荐）

**快速启动：**
```bash
# macOS/Linux - 双击启动脚本
./start.command

# 或手动启动
chmod +x start.command
./start.command
```

启动脚本会自动：
1. 启动后端服务器（Flask，端口 5002）
2. 启动前端开发服务器（Vite，端口 5173）
3. 在浏览器中打开 Web 界面

**Web 界面功能：**
- 📤 **文件上传**：拖拽或点击选择音视频文件
- ⚙️ **参数配置**：
  - 模型选择（默认 turbo）
  - 语言设置（可选）
  - 输出语言过滤
  - 静音阈值、语音填充等高级参数
- 📝 **字幕编辑器**：
  - 🎵 音频片段播放
  - ✏️ 实时编辑字幕文本
  - 🗑️ 删除不需要的字幕
  - 💾 下载编辑后的 SRT 文件
- 📊 **实时进度**：显示处理状态

**停止服务：**
- 在终端按 `Ctrl+C` 停止所有服务

### 方式二：命令行

**基本用法：**

```bash
# 激活虚拟环境
source venv/bin/activate

# 运行脚本（完整参数）
python vad_transcribe.py <视频文件> --language <语言代码> --model <模型名称>

# 使用参数简称
python vad_transcribe.py <视频文件> -l <语言代码> -m <模型名称> -s <静音阈值>
```

### 命令行参数说明

**常用参数（支持简称）：**

- `<视频文件>`：输入的音视频文件路径（必需）
- `-l, --language`：语言代码（可选）（多语言视频中，可以不加语言参数，通过模型检测语言类型再自动匹配到 Whisper 的语言参数中。）
  - **不指定**（推荐）：启用语言识别辅助模式
    - 使用 `speechbrain/lang-id-voxlingua107-ecapa` 模型检测每个片段的语言
    - 置信度 ≥ 0.5：使用检测到的语言告诉 Whisper
    - 置信度 < 0.5：不传递语言参数，让 Whisper 自动识别
    - 支持 107 种语言（详见 [VoxLingua107](https://huggingface.co/speechbrain/lang-id-voxlingua107-ecapa)）
  - **指定语言代码**：跳过语言检测，强制使用该语言识别所有片段
    - `ja` - 日语
    - `zh` - 中文
    - `en` - 英语
    - 更多语言代码见 [Whisper 文档](https://github.com/openai/whisper#available-models-and-languages)
- `-m, --model`：Whisper 模型（可选，默认 `base`）
  - `tiny` - 最快，准确率较低
  - `base` - 平衡
  - `small` - 较好
  - `medium` - 很好
  - `large` - 最佳准确率
  - `turbo` - **推荐**，速度快且准确率高
- `-s, --silence-threshold`：静音阈值（秒），超过此时长视为片段分隔（可选，默认 `2.0`）
  - 对于语音稀疏的影片或音频，2.0 秒是合适的选择
  - 对于语音密集的，需要缩短这个时间

**其他参数（使用全称）：**

- `--output`：输出字幕的语言过滤（可选）
  - 可指定一个或多个语言代码（如：`--output en fr`）
  - **工作原理**（仅在未指定 `--language` 时生效）：
    1. **识别阶段过滤**：只处理以下片段
       - 高置信度（≥ 0.5）且匹配目标语言的片段
       - 低置信度（< 0.5）的片段（让 Whisper 自动识别）
    2. **语言过滤**：只保留 Whisper 识别出的指定语言的字幕
  - 不指定时保留所有语言的字幕
  - 适用于多语言混合视频，只提取特定语言的字幕
- `--strict`：启用严格质量过滤模式（可选）
  - 基于 Whisper 返回的质量指标过滤低质量字幕
  - **过滤条件**（必须同时满足以下所有条件才保留）：
    - `avg_logprob > -0.4`：平均对数概率，确保识别置信度
    - `compression_ratio > 1.0`：压缩比，排除幻觉和重复文本
    - `no_speech_prob < 6.0`：非语音概率，确保有真实语音
  - 不指定时不进行质量过滤，保留所有识别结果
  - 适用于需要高质量字幕的场景，可有效过滤噪音、音乐、背景声等
- `--speech-pad`：语音片段前后扩展的毫秒数，防止截断（可选，默认 `300`）
- `--force-redetect`：强制重新进行 VAD 检测，忽略缓存的片段信息（可选，默认 `False`）
- `--temp-dir`：临时文件目录（可选，默认为输入文件父目录下的 `temp` 文件夹）


### 命令行使用示例

**自动语言识别模式（推荐）：**
```bash
# 使用完整参数
python vad_transcribe.py video.mp4 --model turbo

# 使用简称
python vad_transcribe.py video.mp4 -m turbo
```
不指定 `--language` 参数时，会自动使用语言识别辅助模式：
- 高置信度片段（≥ 0.5）：使用检测到的语言告诉 Whisper
- 低置信度片段（< 0.5）：让 Whisper 自动识别
- 适合多语言混合视频，准确率最高

**强制使用指定语言：**
```bash
# 日语视频（使用简称）
python vad_transcribe.py video.mkv -l ja -m turbo

# 中文音频（使用简称）
python vad_transcribe.py audio.mp3 -l zh -m turbo

# 英文视频（使用完整参数）
python vad_transcribe.py video.mp4 --language en --model turbo
```
指定 `-l/--language` 参数后，会跳过语言检测，强制使用该语言识别所有片段。

**使用 large 模型获得最高准确率：**
```bash
# 使用简称
python vad_transcribe.py video.mkv -m large

# 使用完整参数
python vad_transcribe.py video.mkv --model large
```

**调整静音阈值：**
```bash
# 语音密集的视频，缩短静音阈值（使用简称）
python vad_transcribe.py video.mp4 -s 1.0 -m turbo

# 语音稀疏的视频，使用默认值 2.0 秒
python vad_transcribe.py video.mp4 -m turbo
```

**多语言视频只提取特定语言字幕：**
```bash
# 只保留英文字幕（使用简称）
python vad_transcribe.py video.mp4 --output en -m turbo

# 只保留英文和法文字幕
python vad_transcribe.py video.mp4 --output en fr -m turbo

# 只保留中文字幕
python vad_transcribe.py video.mp4 --output zh -m turbo
```
工作流程:
1. 语言识别检测所有片段的语言
2. 只处理高置信度匹配目标语言的片段 + 低置信度片段
3. 跳过高置信度但非目标语言的片段（节省时间）
4. Whisper 识别保留的片段
5. 语言过滤: 只保留目标语言的字幕

**启用严格质量过滤：**
```bash
# 启用质量过滤，过滤低质量字幕（使用简称）
python vad_transcribe.py video.mp4 --strict -m turbo

# 结合语言过滤和质量过滤
python vad_transcribe.py video.mp4 --output en --strict -m turbo
```
质量过滤会自动过滤掉:
- Whisper 误识别的噪音、音乐、背景声
- 低置信度的幻觉文本
- 重复或无意义的文本

## 🖥️ Web 界面详细说明

### 技术栈

- **后端**：Flask + Flask-CORS
- **前端**：Vite + Vue 3 + Tailwind CSS + DaisyUI
- **架构**：前后端分离，RESTful API

### 功能特性

1. **文件上传**
   - 支持拖拽上传
   - 支持点击选择文件
   - 支持所有音视频格式（通过 FFmpeg 处理）

2. **参数配置**
   - 模型选择（默认 turbo）
   - 语言设置（可选，支持手动输入任意语言代码）
   - 输出语言过滤（多语言支持）
   - 高级参数（可折叠）：
     - 静音阈值
     - 语音填充
     - 严格模式
     - 强制重新检测

3. **字幕编辑器**
   - **音频片段播放**：每个语音片段独立播放器
   - **字幕列表**：按片段分组显示所有字幕
   - **实时编辑**：点击字幕即可编辑文本
   - **删除功能**：删除不需要的字幕条目
   - **自动保存**：编辑后自动保存到后端
   - **下载功能**：下载编辑后的 SRT 文件

4. **实时进度**
   - 显示处理状态（处理中/完成/失败）
   - 自动轮询任务状态

### API 端点

- `POST /api/transcribe` - 提交转录任务
- `GET /api/task/:task_id` - 查询任务状态
- `GET /api/audio/:task_id/:segment_file` - 获取音频片段
- `GET /api/download/srt/:task_id` - 下载 SRT 文件
- `PUT /api/subtitle/:task_id` - 更新字幕内容
- `GET /api/config` - 获取默认配置

### 开发模式

```bash
# 后端开发
./venv/bin/python web_server.py

# 前端开发
cd web-ui
npm run dev
```

### 输出文件

脚本会生成以下文件：

1. **SRT 字幕文件**：`<输入文件名>.srt`
   - 标准 SRT 格式，可直接用于视频播放器

2. **临时文件夹**：`temp/`
   - `extracted_audio.wav` - 提取的音频文件
   - `segment_*.wav` - 各个语音片段
   - `segment_*.json` - 各个片段的识别结果
   - `language_detection_results.json` - 语言检测结果（未指定 `--language` 时生成）
     ```json
     {
       "total_segments": 5,
       "high_confidence_segments": 3,
       "low_confidence_segments": 2,
       "confidence_threshold": 0.5,
       "detection_results": [
         {
           "segment_index": 1,
           "start_time": 3.58,
           "end_time": 180.69,
           "duration": 177.11,
           "language_code": "en",
           "language_name": "en: English",
           "confidence": 0.68,
           "low_confidence": false
         }
       ]
     }
     ```
   - `low_confidence_segments/` - 低置信度片段（未指定 `--language` 时生成）
     - 包含所有低置信度（< 0.5）的音频片段
     - 这些片段会由 Whisper 自动识别语言
   - 支持断点续传，可手动删除以重新处理

### 性能优化建议

1. **首次运行**：
   - pyannote segmentation-3.0 模型会自动下载（约 6MB）
   - speechbrain lang-id 模型会自动下载（约 20MB，未指定 `--language` 时）
   - Whisper 模型会自动下载（turbo 约 1.5GB）
   - 下载完成后会缓存，后续运行无需重新下载

2. **处理速度**：
   - **VAD 检测**：30x 实时速度（5分钟音频仅需10秒）
   - **整体处理**：对白稀疏的视频约为实时的 3-8 倍
   - 使用 `turbo` 模型可获得最佳速度/准确率平衡

3. **磁盘空间**：
   - 临时文件夹大小约为原音频的 1-2 倍
   - 处理完成后可删除 `temp/` 文件夹
   - segmentation-3.0 模型仅 6MB，相比 speaker-diarization 节省大量空间

4. **语言识别辅助模式**（未指定 `--language` 时）：
   - **自动执行语言检测**：使用 speechbrain 模型检测每个片段的语言
   - **置信度阈值 0.5**：
     - 置信度 ≥ 0.5：使用检测到的语言告诉 Whisper
     - 置信度 < 0.5：不传递语言参数，让 Whisper 自动识别
   - **优势**：结合了语言识别和 Whisper 自动检测的优点，准确率最高

5. **字幕质量过滤**（使用 `--strict` 启用）：
   - **自动过滤低质量字幕**：基于 Whisper 返回的质量指标
   - **过滤条件**（必须同时满足以下所有条件才保留）：
     - `avg_logprob > -0.4`：平均对数概率，确保识别置信度
     - `compression_ratio > 1.0`：压缩比，排除幻觉和重复文本
     - `no_speech_prob < 6.0`：非语音概率，确保有真实语音
   - **优势**：有效过滤 Whisper 误识别的噪音、音乐、背景声等，提高字幕质量
   - **注意**：不使用 `--strict` 时不进行质量过滤，保留所有识别结果

## 📊 性能对比

| 模型 | 速度 | 准确率 | 推荐场景 |
|------|------|--------|----------|
| tiny | ⭐⭐⭐⭐⭐ | ⭐⭐ | 快速预览 |
| base | ⭐⭐⭐⭐ | ⭐⭐⭐ | 日常使用 |
| small | ⭐⭐⭐ | ⭐⭐⭐⭐ | 平衡选择 |
| medium | ⭐⭐ | ⭐⭐⭐⭐ | 高质量 |
| large | ⭐ | ⭐⭐⭐⭐⭐ | 最高质量 |
| **turbo** | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | **推荐** |

## 🔧 故障排除

### 问题：pyannote 模型加载失败

**错误信息**：`401 Client Error: Unauthorized`

**解决方法**：
1. 确认已接受模型用户协议：https://huggingface.co/pyannote/segmentation-3.0
2. 检查 HF_TOKEN 环境变量是否正确设置
3. 验证 token：`echo $HF_TOKEN`

### 问题：Whisper 命令未找到

**错误信息**：`whisper: command not found`

**解决方法**：
```bash
# macOS
brew install openai-whisper

# 其他系统
pip3 install -U openai-whisper
```

### 问题：FFmpeg 未安装

**错误信息**：`ffmpeg: command not found`

**解决方法**：
```bash
# macOS
brew install ffmpeg

# Ubuntu/Debian
sudo apt install ffmpeg
```

### 问题：虚拟环境依赖冲突

**解决方法**：
```bash
# 删除虚拟环境
rm -rf venv

# 重新创建
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## 📝 许可证

MIT License

## 🙏 致谢

- [OpenAI Whisper](https://github.com/openai/whisper) - 强大的语音识别模型
- [pyannote.audio](https://github.com/pyannote/pyannote-audio) - 优秀的语音活动检测
- [FFmpeg](https://ffmpeg.org/) - 音视频处理工具

## 📮 联系方式

如有问题或建议，欢迎提交 Issue 或 Pull Request。

