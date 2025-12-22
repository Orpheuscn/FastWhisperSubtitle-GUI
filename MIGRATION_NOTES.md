# 从 openai-whisper 迁移到 faster-whisper

## 修改概述

本次更新将语音识别引擎从命令行版本的 `openai-whisper` 迁移到了 Python 库 `faster-whisper`。

## 主要变更

### 1. 依赖变更

**之前：**
- 需要系统级安装 `openai-whisper` 命令行工具
- 通过 `subprocess` 调用命令行

**现在：**
- 使用 `faster-whisper` Python 库
- 直接在 Python 代码中调用 API
- 添加到 `requirements.txt`

### 2. 性能提升

- **速度**：比原版 openai-whisper 快 **4 倍**
- **内存**：内存占用更低
- **GPU 加速**：自动检测并使用 CUDA（如果可用）
- **模型复用**：在处理多个片段时复用同一个模型实例，避免重复加载

### 3. 代码变更

#### 导入语句
```python
# 新增
from faster_whisper import WhisperModel
```

#### transcribe_with_whisper 函数
- 从命令行调用改为 API 调用
- 新增 `whisper_model_instance` 参数，支持模型复用
- 返回格式保持与原来一致（兼容性）

#### main 函数
- 在处理片段前初始化 WhisperModel
- 自动检测设备（CUDA/CPU）和计算类型（float16/int8）
- 将模型实例传递给 transcribe_with_whisper

### 4. API 对比

#### 输入参数映射

| 命令行 whisper | faster-whisper | 说明 |
|---------------|----------------|------|
| `--model base` | `WhisperModel("base")` | 模型名称 |
| `--language en` | `language="en"` | 语言代码 |
| `--output_format json` | 返回 Python 对象 | 输出格式 |
| `--verbose False` | 无需设置 | 日志控制 |

#### 返回结果格式

**faster-whisper 原始返回：**
```python
segments_generator, info = model.transcribe(audio)
# segments_generator: 生成器，包含 Segment 对象
# info: TranscriptionInfo 对象，包含 language 等信息
```

**转换为兼容格式：**
```python
{
    'text': '完整文本',
    'segments': [
        {
            'id': 0,
            'start': 0.0,
            'end': 1.5,
            'text': '文本内容',
            'avg_logprob': -0.3,
            'compression_ratio': 1.2,
            'no_speech_prob': 0.01
        },
        ...
    ],
    'language': 'en'
}
```

### 5. 质量指标

faster-whisper 提供了额外的质量指标（与原版 whisper 一致）：
- `avg_logprob`: 平均对数概率（越高越好）
- `compression_ratio`: 压缩比（太低可能是幻觉）
- `no_speech_prob`: 非语音概率（太高说明可能没有真实语音）

这些指标用于 `--strict` 模式的质量过滤。

## 兼容性

### 保持不变的部分
- 命令行参数完全一致
- 输出 SRT 文件格式一致
- JSON 缓存文件格式一致
- 工作流程和逻辑一致

### 用户无需改变
- 使用方式完全相同
- 命令行参数相同
- 输出结果相同

## 安装说明

### 更新依赖
```bash
# 激活虚拟环境
source venv/bin/activate

# 安装 faster-whisper
pip install faster-whisper

# 或者重新安装所有依赖
pip install -r requirements.txt
```

### GPU 支持（可选）
如果有 NVIDIA GPU，安装 CUDA 库以获得更好的性能：
```bash
# Linux
pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
export LD_LIBRARY_PATH=`python3 -c 'import os; import nvidia.cublas.lib; import nvidia.cudnn.lib; print(os.path.dirname(nvidia.cublas.lib.__file__) + ":" + os.path.dirname(nvidia.cudnn.lib.__file__))'`
```

### 卸载旧版本（可选）
如果之前安装了 openai-whisper 命令行工具，可以卸载：
```bash
# macOS
brew uninstall openai-whisper

# pip 安装的
pip3 uninstall openai-whisper
```

## 测试建议

1. **基本功能测试**
   ```bash
   python vad_transcribe.py test_video.mp4 --model base
   ```

2. **语言识别测试**
   ```bash
   python vad_transcribe.py test_video.mp4 --model base --output en
   ```

3. **质量过滤测试**
   ```bash
   python vad_transcribe.py test_video.mp4 --model base --strict
   ```

4. **断点续传测试**
   - 运行一次，中途中断
   - 再次运行，应该从中断处继续

## 故障排除

### 问题：找不到 faster_whisper 模块
```bash
pip install faster-whisper
```

### 问题：CUDA 相关错误
- 检查是否安装了 CUDA 12 和 cuDNN 9
- 或者让程序使用 CPU（会自动降级）

### 问题：模型下载失败
- 检查网络连接
- 模型会自动从 HuggingFace Hub 下载
- 可以设置 HF_ENDPOINT 环境变量使用镜像

## 参考资料

- [faster-whisper GitHub](https://github.com/SYSTRAN/faster-whisper)
- [faster-whisper 文档](https://github.com/SYSTRAN/faster-whisper#usage)
- [CTranslate2](https://github.com/OpenNMT/CTranslate2)

