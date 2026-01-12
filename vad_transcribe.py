#!/usr/bin/env python3
"""
连续语音识别脚本 - 针对对白稀疏的音频（改进版）
检测连续语音片段，分别识别后合并字幕
使用 pyannote segmentation-3.0 VAD + faster-whisper 进行语音识别

注意：需要在虚拟环境中运行以使用 pyannote 和 faster-whisper
"""
import argparse
import subprocess
import os
import json
import time
import sys
import shutil
from pathlib import Path
from typing import List, Tuple, Dict

# 导入虚拟环境的 torch 和 pyannote
import torch
from pyannote.audio import Model
from pyannote.audio.pipelines import VoiceActivityDetection
from speechbrain.inference.classifiers import EncoderClassifier

# 导入 faster-whisper
from faster_whisper import WhisperModel

# 多语言音译支持
try:
    from pykakasi import kakasi
    PYKAKASI_AVAILABLE = True
    _kakasi_instance = None
    def get_kakasi():
        global _kakasi_instance
        if _kakasi_instance is None:
            _kakasi_instance = kakasi()
        return _kakasi_instance
except ImportError:
    PYKAKASI_AVAILABLE = False
    print("⚠️  pykakasi 未安装，日语音译功能将不可用")

try:
    from transliterate import translit
    TRANSLITERATE_AVAILABLE = True
except ImportError:
    TRANSLITERATE_AVAILABLE = False
    print("⚠️  transliterate 未安装，部分语言音译功能将不可用")

def transliterate_text(text: str, language: str) -> str:
    """
    根据语言将文本转换为罗马音
    :param text: 原文本
    :param language: 语言代码（如 'ja', 'zh', 'ru' 等）
    :return: 罗马音文本
    """
    if not text:
        return ""
    
    # 日语使用 pykakasi（最准确）
    if language in ['ja', 'jp', 'japanese'] and PYKAKASI_AVAILABLE:
        try:
            kks = get_kakasi()
            result = kks.convert(text)
            romaji = ' '.join([item['hepburn'] for item in result])
            return romaji
        except Exception as e:
            print(f"⚠️  日语音译失败: {e}")
            import traceback
            traceback.print_exc()
    
    # 俄语、乌克兰语等西里尔字母语言
    if language in ['ru', 'uk', 'be'] and TRANSLITERATE_AVAILABLE:
        try:
            return translit(text, language, reversed=True)
        except Exception as e:
            print(f"⚠️  {language} 音译失败: {e}")
    
    # 其他语言使用通用方法（如果包含非拉丁字符）
    if TRANSLITERATE_AVAILABLE and any(ord(c) > 127 for c in text):
        try:
            # 尝试自动检测并音译
            return translit(text, reversed=True)
        except Exception as e:
            pass
    
    return ""


def extract_audio(input_file: str, output_audio: str) -> None:
    """从视频或音频中提取音频，ffmpeg会自动处理所有格式"""
    print(f"正在提取音频（ffmpeg自动检测格式）...")
    cmd = [
        'ffmpeg', '-i', input_file,
        '-vn', '-ar', '16000', '-ac', '1', '-c:a', 'pcm_s16le',
        '-y', output_audio
    ]
    subprocess.run(cmd, check=True)


def detect_continuous_speech_segments(audio_file: str,
                                      silence_threshold_sec: float = 2.0,
                                      speech_pad_ms: int = 300) -> List[Tuple[float, float]]:
    """
    使用 pyannote segmentation-3.0 VAD 检测连续语音片段

    参数:
        silence_threshold_sec: 静音阈值（秒），超过此时长视为片段分隔
        speech_pad_ms: 语音片段前后扩展的毫秒数，避免截断

    返回:
        连续语音片段列表 [(开始ms, 结束ms), ...]
    """
    print(f"正在检测连续语音片段（静音阈值: {silence_threshold_sec}秒）...")

    # 加载 pyannote segmentation-3.0 VAD 模型
    print("正在加载 pyannote segmentation-3.0 VAD 模型...")
    try:
        # 加载 segmentation 模型（token 通过环境变量 HF_TOKEN 自动读取）
        model = Model.from_pretrained(
            "pyannote/segmentation-3.0",
            use_auth_token=os.environ.get("HF_TOKEN")
        )

        # 创建 VAD pipeline
        vad_pipeline = VoiceActivityDetection(segmentation=model)

        # 设置超参数
        HYPER_PARAMETERS = {
            # 移除短于此秒数的语音片段
            "min_duration_on": 0.0,
            # 填充短于此秒数的非语音片段
            "min_duration_off": 0.0
        }
        vad_pipeline.instantiate(HYPER_PARAMETERS)

        print("模型加载完成\n")
    except Exception as e:
        print(f"加载模型失败: {e}")
        print("提示: 如果需要 HuggingFace token，请设置环境变量 HF_TOKEN")
        print("请访问 https://huggingface.co/pyannote/segmentation-3.0 接受用户条件")
        raise

    # 读取音频文件（使用 soundfile 以兼容 pyannote）
    print(f"正在分析音频文件...")
    import soundfile as sf
    import numpy as np

    # 读取音频数据
    waveform, sample_rate = sf.read(audio_file)

    # 如果是立体声，转换为单声道
    if len(waveform.shape) > 1:
        waveform = np.mean(waveform, axis=1)

    audio_length = len(waveform) / sample_rate
    audio_length_ms = audio_length * 1000
    print(f"音频读取完成，总长度: {audio_length:.2f}秒\n")

    # 使用 pyannote 进行语音检测
    print("=" * 60)
    print("使用 pyannote segmentation-3.0 检测语音片段")
    print("=" * 60)

    # 准备音频数据（pyannote 需要的格式）
    audio_data = {
        "waveform": torch.from_numpy(waveform[np.newaxis, :]).float(),
        "sample_rate": sample_rate
    }

    # 运行 VAD
    vad_result = vad_pipeline(audio_data)

    # 提取语音片段
    speech_segments = []
    for segment, _, label in vad_result.itertracks(yield_label=True):
        start_ms = segment.start * 1000  # 转换为毫秒
        end_ms = segment.end * 1000

        # 添加 padding
        start_ms = max(0, start_ms - speech_pad_ms)
        end_ms = min(audio_length_ms, end_ms + speech_pad_ms)

        speech_segments.append((start_ms, end_ms))

    if not speech_segments:
        print("未检测到任何语音")
        return []

    print(f"检测到 {len(speech_segments)} 个语音片段")

    # 合并相近的语音片段
    merged_segments = merge_speech_segments_from_tuples(
        speech_segments,
        silence_threshold_sec
    )

    print(f"\n合并后: {len(merged_segments)} 个连续语音片段")
    for i, (start_ms, end_ms) in enumerate(merged_segments):
        print(f"  片段{i+1}: {start_ms/1000:.2f}s - {end_ms/1000:.2f}s "
              f"(时长: {(end_ms-start_ms)/1000:.2f}s)")

    print(f"\n" + "=" * 60)
    print(f"检测完成！总计: {len(merged_segments)} 个连续语音片段")
    print("=" * 60)

    return merged_segments


def merge_speech_segments_from_tuples(segments: List[Tuple[float, float]],
                                     silence_threshold_sec: float) -> List[Tuple[float, float]]:
    """合并tuple格式的语音片段"""
    if not segments:
        return []
    
    # 先按开始时间排序
    segments = sorted(segments, key=lambda x: x[0])
    
    silence_threshold_ms = silence_threshold_sec * 1000
    merged_segments = []
    
    current_start, current_end = segments[0]
    
    for i in range(1, len(segments)):
        next_start, next_end = segments[i]
        
        # 如果间隔小于阈值，合并
        if (next_start - current_end) < silence_threshold_ms:
            current_end = max(current_end, next_end)
        else:
            # 保存当前片段
            merged_segments.append((current_start, current_end))
            current_start, current_end = next_start, next_end
    
    # 添加最后一个片段
    merged_segments.append((current_start, current_end))
    
    return merged_segments


def detect_language_for_segments(audio_file: str,
                                 segments: List[Tuple[float, float]],
                                 temp_dir: str = None,
                                 confidence_threshold: float = 0.5) -> List[Dict]:
    """
    使用 speechbrain/lang-id-voxlingua107-ecapa 检测每个语音片段的语言

    此函数作为辅助工具,为 Whisper 提供语言提示:
    - 置信度 >= 0.5: 返回检测到的语言代码,传递给 Whisper
    - 置信度 < 0.5: 不提供语言代码,让 Whisper 自动识别

    参数:
        audio_file: 音频文件路径
        segments: 语音片段列表 [(开始ms, 结束ms), ...]
        temp_dir: 临时目录路径,用于保存语言检测结果 JSON 文件
        confidence_threshold: 置信度阈值,默认 0.5

    返回:
        包含语言信息的片段列表 [{'segment': (start_ms, end_ms), 'language': 'en', 'confidence': 0.95, 'low_confidence': False}, ...]
    """
    if not segments:
        return []

    # 检查模型是否已下载
    model_dir = "tmp_lid_model"
    model_exists = os.path.exists(model_dir) and os.path.exists(os.path.join(model_dir, "hyperparams.yaml"))

    if model_exists:
        print(f"\n正在加载语言识别模型 speechbrain/lang-id-voxlingua107-ecapa...")
    else:
        print(f"\n首次使用语言识别功能，正在下载模型...")
        print(f"模型: speechbrain/lang-id-voxlingua107-ecapa")
        print(f"大小: 约 20MB")
        print(f"下载位置: {model_dir}/")
        print(f"正在下载，请稍候...\n")

    try:
        # 临时修复 huggingface_hub 兼容性问题
        import huggingface_hub
        from huggingface_hub.errors import RemoteEntryNotFoundError
        original_download = huggingface_hub.hf_hub_download

        def patched_download(*args, **kwargs):
            # 将 use_auth_token 替换为 token
            if 'use_auth_token' in kwargs:
                kwargs['token'] = kwargs.pop('use_auth_token')

            # 如果是 custom.py 文件且不存在,创建一个空文件
            try:
                return original_download(*args, **kwargs)
            except RemoteEntryNotFoundError as e:
                if 'custom.py' in str(e):
                    # custom.py 是可选的,创建一个空文件
                    custom_py_path = os.path.join(model_dir, 'custom.py')
                    os.makedirs(model_dir, exist_ok=True)
                    with open(custom_py_path, 'w') as f:
                        f.write("# Empty custom.py file\n")
                    return custom_py_path
                raise

        huggingface_hub.hf_hub_download = patched_download

        language_id = EncoderClassifier.from_hparams(
            source="speechbrain/lang-id-voxlingua107-ecapa",
            savedir=model_dir
        )

        # 恢复原始函数
        huggingface_hub.hf_hub_download = original_download

        if model_exists:
            print("✓ 语言识别模型加载成功\n")
        else:
            print("\n✓ 模型下载并加载成功（后续运行将直接使用缓存）\n")
    except Exception as e:
        print(f"✗ 加载语言识别模型失败: {e}")
        import traceback
        traceback.print_exc()
        raise

    import soundfile as sf
    import numpy as np
    import tempfile

    # 读取完整音频
    waveform, sample_rate = sf.read(audio_file)
    if len(waveform.shape) > 1:
        waveform = np.mean(waveform, axis=1)

    segments_with_language = []
    all_language_results = []  # 存储所有片段的语言检测结果

    print("=" * 60)
    print("正在检测每个语音片段的语言")
    print("=" * 60)

    for i, (start_ms, end_ms) in enumerate(segments):
        # 提取片段音频
        start_sample = int(start_ms * sample_rate / 1000)
        end_sample = int(end_ms * sample_rate / 1000)
        segment_audio = waveform[start_sample:end_sample]

        # 保存临时音频文件用于语言识别
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp_file:
            tmp_path = tmp_file.name
            sf.write(tmp_path, segment_audio, sample_rate)

        try:
            # 进行语言识别
            prediction = language_id.classify_file(tmp_path)
            # prediction 返回 (scores_tensor, score_tensor, index_tensor, [language_code])
            # 例如: (tensor([...]), tensor([0.9850]), tensor([94]), ['th: Thai'])
            language_code_str = prediction[3][0]  # 获取语言代码字符串,如 'en: English'

            # 提取语言代码的前缀部分(如 'en')
            lang_prefix = language_code_str.split(':')[0].strip()

            # 获取置信度分数
            # prediction[1] 是 log-likelihood,需要 exp() 转换为概率
            confidence = float(prediction[1].exp()[0])  # 转换为线性概率

            # 判断是否为低置信度
            low_confidence = confidence < confidence_threshold

            # 排除拉丁语（SpeechBrain 经常误识别为拉丁语）
            if lang_prefix in ('la', 'cy'):
                low_confidence = True
                print(f"  ⚠️  检测到拉丁语或威尔士语（可能是误识别），将由 Whisper 自动识别")

            segment_info = {
                'segment': (start_ms, end_ms),
                'language': lang_prefix,
                'language_full': language_code_str,
                'confidence': confidence,
                'low_confidence': low_confidence
            }

            # 保存所有片段的语言检测结果(用于JSON输出)
            all_language_results.append({
                'segment_index': i + 1,
                'start_time': start_ms / 1000,
                'end_time': end_ms / 1000,
                'duration': (end_ms - start_ms) / 1000,
                'language_code': lang_prefix,
                'language_name': language_code_str,
                'confidence': float(confidence),
                'low_confidence': low_confidence
            })

            # 所有片段都保留,不过滤
            segments_with_language.append(segment_info)

            # 显示状态
            if low_confidence:
                status = "⚠️ 低置信度(Whisper自动识别)"
            else:
                status = f"✓ 将使用 {lang_prefix}"

            print(f"  片段{i+1}: {start_ms/1000:.2f}s-{end_ms/1000:.2f}s | "
                  f"语言: {language_code_str} | 置信度: {confidence:.2f} | {status}")

        finally:
            # 删除临时文件
            os.remove(tmp_path)

    print("=" * 60)
    low_conf_count = len([r for r in all_language_results if r['low_confidence']])
    high_conf_count = len(all_language_results) - low_conf_count
    print(f"语言检测完成!")
    print(f"高置信度片段: {high_conf_count} (将使用检测到的语言)")
    if low_conf_count > 0:
        print(f"低置信度片段: {low_conf_count} (将由 Whisper 自动识别)")
    print("=" * 60 + "\n")

    # 保存语言检测结果到 JSON 文件
    if temp_dir and all_language_results:
        json_path = os.path.join(temp_dir, 'language_detection_results.json')
        low_conf_count = len([r for r in all_language_results if r['low_confidence']])
        high_conf_count = len(all_language_results) - low_conf_count
        json_data = {
            'total_segments': len(segments),
            'high_confidence_segments': high_conf_count,
            'low_confidence_segments': low_conf_count,
            'confidence_threshold': confidence_threshold,
            'detection_results': all_language_results
        }
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(json_data, f, ensure_ascii=False, indent=2)
        print(f"语言检测结果已保存到: {json_path}\n")

    return segments_with_language


def cut_audio_segment_memory(waveform: 'np.ndarray', sample_rate: int,
                            start_ms: float, end_ms: float,
                            output_file: str) -> 'np.ndarray':
    """
    在内存中切割音频片段并保存到文件

    参数:
        waveform: 完整音频的 numpy 数组
        sample_rate: 采样率
        start_ms: 开始时间（毫秒）
        end_ms: 结束时间（毫秒）
        output_file: 输出文件路径

    返回:
        切割后的音频片段 numpy 数组
    """
    import soundfile as sf
    import numpy as np

    # 计算样本索引
    start_sample = int(start_ms * sample_rate / 1000)
    end_sample = int(end_ms * sample_rate / 1000)

    # 确保索引在有效范围内
    start_sample = max(0, start_sample)
    end_sample = min(len(waveform), end_sample)

    # 切割音频片段
    segment = waveform[start_sample:end_sample]

    # 保存到文件（用于人工检查）
    sf.write(output_file, segment, sample_rate)

    return segment


def check_segment_completed(segment_index: int, output_dir: str) -> bool:
    """检查片段是否已经识别完成"""
    json_file = os.path.join(output_dir, f"segment_{segment_index:04d}.json")
    return os.path.exists(json_file) and os.path.getsize(json_file) > 0


def load_existing_result(segment_index: int, output_dir: str) -> Dict:
    """加载已存在的识别结果"""
    json_file = os.path.join(output_dir, f"segment_{segment_index:04d}.json")
    try:
        with open(json_file, 'r', encoding='utf-8') as f:
            result = json.load(f)
        segment_count = len(result.get('segments', []))
        print(f"    ✓ 使用已有结果: {segment_count} 个字幕片段")
        return result
    except Exception as e:
        print(f"    ⚠️ 读取已有结果失败: {e}")
        return {'segments': []}


def transcribe_with_whisper(audio_file: str, language: str, model: str,
                           output_dir: str, whisper_model_instance: WhisperModel = None,
                           max_retries: int = 3, audio_array: 'np.ndarray' = None) -> Dict:
    """使用 faster-whisper Python 库转录音频，支持重试

    参数:
        audio_file: 音频文件路径（如果 audio_array 为 None）
        language: 语言代码（如 'en', 'zh'），None 表示自动检测
        model: 模型名称（如 'base', 'large-v3'）
        output_dir: 输出目录（用于保存 JSON 文件）
        whisper_model_instance: 已加载的 WhisperModel 实例（可选，用于复用模型）
        max_retries: 最大重试次数
        audio_array: 音频 numpy 数组（可选，优先使用此参数以提升性能）

    返回:
        与命令行 whisper 兼容的字典格式:
        {
            'text': '完整文本',
            'segments': [{'start': 0.0, 'end': 1.0, 'text': '...', ...}, ...],
            'language': 'en'
        }
    """
    # 如果提供了 audio_array，使用内存数据；否则使用文件路径
    if audio_array is not None:
        print(f"    使用 faster-whisper 识别: {os.path.basename(audio_file)} (内存模式)")
        print(f"    音频时长: {len(audio_array)/16000:.1f}秒")
    else:
        print(f"    使用 faster-whisper 识别: {os.path.basename(audio_file)}")
        # 显示音频时长信息
        try:
            import wave
            with wave.open(audio_file, 'rb') as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                duration = frames / float(rate)
            print(f"    音频时长: {duration:.1f}秒")
        except Exception:
            pass

    for attempt in range(max_retries):
        if attempt > 0:
            print(f"    重试 {attempt}/{max_retries}...")

        try:
            # 如果没有传入模型实例，则创建新实例
            if whisper_model_instance is None:
                # 自动选择设备和计算类型
                device = "cuda" if torch.cuda.is_available() else "cpu"
                compute_type = "float16" if device == "cuda" else "int8"
                whisper_model = WhisperModel(model, device=device, compute_type=compute_type)
            else:
                whisper_model = whisper_model_instance

            # 添加语言参数
            if language:
                print(f"    使用指定语言: {language}")
            else:
                print(f"    使用自动语言检测")

            # 使用 faster-whisper 进行转录
            # beam_size=5 与原来的默认值一致
            # 优先使用 audio_array（内存模式），否则使用文件路径
            transcribe_kwargs = {
                'audio': audio_array if audio_array is not None else audio_file,
                'language': language.lower() if language else None,
                'beam_size': 5,
                'vad_filter': False  # 我们已经用 pyannote 做了 VAD，这里不需要再做
            }

            segments_generator, info = whisper_model.transcribe(**transcribe_kwargs)

            # 将生成器转换为列表，并构建与命令行 whisper 兼容的格式
            segments_list = []
            full_text_parts = []

            for segment in segments_generator:
                # faster-whisper 的 segment 对象包含以下属性:
                # - start: float (秒)
                # - end: float (秒)
                # - text: str
                # - avg_logprob: float
                # - compression_ratio: float
                # - no_speech_prob: float
                # - words: List (如果启用了 word_timestamps)

                # 生成音译
                transliterated = transliterate_text(segment.text, info.language)
                
                # 调试日志（只在第一条字幕时输出）
                if len(segments_list) == 0:
                    print(f"    🔍 音译调试:")
                    print(f"       语言: {info.language}")
                    print(f"       原文: {segment.text[:50]}...")
                    print(f"       音译: {transliterated[:50] if transliterated else '(空)'}")
                    print(f"       音译长度: {len(transliterated) if transliterated else 0}")
                
                segment_dict = {
                    'id': len(segments_list),
                    'start': segment.start,
                    'end': segment.end,
                    'text': segment.text,
                    'transliterated': transliterated,  # 音译文本
                    'avg_logprob': segment.avg_logprob,
                    'compression_ratio': segment.compression_ratio,
                    'no_speech_prob': segment.no_speech_prob
                }

                segments_list.append(segment_dict)
                full_text_parts.append(segment.text)

            # 构建与命令行 whisper 兼容的结果格式
            transcription_result = {
                'text': ''.join(full_text_parts),
                'segments': segments_list,
                'language': info.language
            }

            # 保存 JSON 文件（与原来的行为一致）
            audio_basename = os.path.basename(audio_file).replace('.wav', '')
            json_file = os.path.join(output_dir, f"{audio_basename}.json")

            with open(json_file, 'w', encoding='utf-8') as f:
                json.dump(transcription_result, f, ensure_ascii=False, indent=2)

            segment_count = len(segments_list)
            detected_language = info.language
            print(f"    ✓ 识别完成: {segment_count} 个字幕片段 | 检测语言: {detected_language}")

            return transcription_result

        except Exception as e:
            print(f"    ⚠️ faster-whisper 识别失败: {e}")
            import traceback
            traceback.print_exc()
            if attempt < max_retries - 1:
                time.sleep(5)
            continue

    print(f"    ✗ 识别失败，已重试{max_retries}次")
    return {'segments': [], 'language': 'unknown', 'text': ''}


def milliseconds_to_srt_time(ms: float) -> str:
    """将毫秒转换为SRT时间格式 HH:MM:SS,mmm"""
    hours = int(ms // 3600000)
    ms %= 3600000
    minutes = int(ms // 60000)
    ms %= 60000
    seconds = int(ms // 1000)
    milliseconds = int(ms % 1000)
    
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"


def is_quality_segment(segment: Dict) -> bool:
    """检查字幕片段质量是否合格

    基于 Whisper 返回的质量指标进行过滤:
    - avg_logprob: 平均对数概率，越高越好
    - compression_ratio: 压缩比，太低可能是幻觉/重复
    - no_speech_prob: 非语音概率，太高说明可能没有真实语音

    参数:
        segment: Whisper 返回的单个字幕片段

    返回:
        True 表示质量合格，False 表示应该过滤掉
    """
    # 检查平均对数概率：必须大于 -0.4
    if segment.get('avg_logprob', 0) < -0.4:
        return False

    # 检查压缩比：必须大于 1.0，以排除幻觉/重复
    if segment.get('compression_ratio', 0) < 1.0:
        return False

    # 检查非语音概率：必须小于 6.0，以确保有真实语音
    if segment.get('no_speech_prob', 1.0) > 6.0:
        return False

    # 所有条件都满足，保留该片段
    return True


def generate_srt(all_segments: List[Dict], output_file: str, output_languages: List[str] = None,
                enable_quality_filter: bool = False) -> None:
    """生成SRT字幕文件

    参数:
        all_segments: 所有片段的识别结果
        output_file: 输出文件路径
        output_languages: 要输出的语言列表（如 ['en', 'fr']），None 表示输出所有语言
        enable_quality_filter: 是否启用质量过滤
    """
    print("\n正在生成SRT字幕文件...")

    if output_languages:
        print(f"语言过滤: 只保留 {', '.join(output_languages)} 的字幕")

    if enable_quality_filter:
        print("质量过滤: 启用质量检查 (avg_logprob > -0.4, compression_ratio > 1.0, no_speech_prob < 6.0)")
    else:
        print("质量过滤: 已禁用")

    subtitle_index = 1
    filtered_by_language = 0
    filtered_by_quality = 0
    language_stats = {}  # 统计各语言的字幕数量

    with open(output_file, 'w', encoding='utf-8') as f:
        for seg_info in all_segments:
            segment_start_ms = seg_info['segment_start_ms']
            whisper_result = seg_info['whisper_result']

            # 获取 Whisper 检测到的语言
            detected_language = whisper_result.get('language', 'unknown')

            # 如果指定了输出语言过滤，检查是否匹配
            if output_languages and detected_language not in output_languages:
                filtered_by_language += len(whisper_result.get('segments', []))
                continue

            # 处理whisper识别的每个片段
            for segment in whisper_result.get('segments', []):
                # 质量检查（仅在启用时）
                if enable_quality_filter and not is_quality_segment(segment):
                    filtered_by_quality += 1
                    continue

                # whisper的时间戳是相对于当前片段的秒数
                # 需要加上当前片段在原始音频中的起始位置
                start_ms = segment_start_ms + (segment['start'] * 1000)
                end_ms = segment_start_ms + (segment['end'] * 1000)
                text = segment['text'].strip()

                if text:  # 只有非空文本才写入
                    f.write(f"{subtitle_index}\n")
                    f.write(f"{milliseconds_to_srt_time(start_ms)} --> "
                           f"{milliseconds_to_srt_time(end_ms)}\n")
                    f.write(f"{text}\n")
                    f.write("\n")
                    subtitle_index += 1

                    # 统计语言
                    language_stats[detected_language] = language_stats.get(detected_language, 0) + 1

    print(f"SRT字幕已生成: {output_file}")
    print(f"共 {subtitle_index - 1} 条字幕")

    if language_stats:
        print(f"语言分布: {', '.join([f'{lang}: {count}' for lang, count in language_stats.items()])}")

    if filtered_by_language > 0:
        print(f"语言过滤: {filtered_by_language} 条字幕")

    if filtered_by_quality > 0:
        print(f"质量过滤: {filtered_by_quality} 条字幕")


def save_segments_cache(temp_dir: str, segments: List[Tuple[float, float]]):
    """保存片段信息到缓存文件"""
    cache_file = os.path.join(temp_dir, 'segments_cache.json')
    with open(cache_file, 'w', encoding='utf-8') as f:
        json.dump(segments, f, ensure_ascii=False, indent=2)
    print(f"片段信息已保存到缓存")


def load_segments_cache(temp_dir: str) -> List[Tuple[float, float]]:
    """从缓存文件加载片段信息"""
    cache_file = os.path.join(temp_dir, 'segments_cache.json')
    if os.path.exists(cache_file):
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                segments = json.load(f)
            print(f"✓ 从缓存加载了 {len(segments)} 个片段信息")
            return [tuple(seg) for seg in segments]
        except Exception as e:
            print(f"⚠️ 加载缓存失败: {e}")
    return None


def main():
    parser = argparse.ArgumentParser(
        description='连续语音识别（改进版） - 针对对白稀疏的音频，支持断点续传'
    )
    parser.add_argument('input_file', help='输入视频或音频文件')
    parser.add_argument('-l', '--language', default=None,
                       help='语言代码（如：en, zh, ja）。指定后将跳过语言检测，强制使用该语言识别所有片段。'
                            '不指定时会自动使用语言识别模型辅助 Whisper')
    parser.add_argument('--output', nargs='+', default=None,
                       help='输出字幕的语言过滤（如：en fr zh）。只保留指定语言的字幕，基于 Whisper 识别出的实际语言。'
                            '不指定时保留所有语言的字幕')
    parser.add_argument('-m', '--model', default='./models/turbo',
                       help='Whisper模型（默认：./models/turbo）')
    parser.add_argument('--strict', action='store_true',
                       help='启用严格质量过滤模式。过滤低质量字幕 (avg_logprob > -0.4, compression_ratio > 1.0, no_speech_prob < 6.0)')
    parser.add_argument('-s', '--silence-threshold', type=float, default=2.0,
                       help='静音阈值（秒），超过此时长视为片段分隔（默认：2.0）')
    parser.add_argument('--speech-pad', type=int, default=300,
                       help='语音片段前后padding（毫秒），避免截断（默认：300）')
    parser.add_argument('--force-redetect', action='store_true',
                       help='强制重新检测语音片段（忽略缓存）')
    parser.add_argument('--temp-dir', type=str, default=None,
                       help='临时文件目录。不指定则使用输入文件父目录下的temp文件夹')

    args = parser.parse_args()

    if not os.path.exists(args.input_file):
        print(f"错误：文件不存在 - {args.input_file}")
        return

    # 在当前目录创建temp文件夹
    input_path = Path(args.input_file)
    # 如果有 --temp-dir 参数，使用指定的目录；否则使用输入文件的父目录
    if hasattr(args, 'temp_dir') and args.temp_dir:
        temp_dir = args.temp_dir
    else:
        temp_dir = os.path.join(input_path.parent, 'temp')
    os.makedirs(temp_dir, exist_ok=True)
    print(f"临时目录: {temp_dir}")
    print("注意：处理完成后temp文件夹不会自动删除，请手动清理\n")

    # 步骤1: 提取音频
    audio_file = os.path.join(temp_dir, 'extracted_audio.wav')
    if not os.path.exists(audio_file):
        extract_audio(args.input_file, audio_file)
        print()
    else:
        print(f"✓ 使用已提取的音频文件\n")

    # 步骤2: 检测连续语音片段（优先使用缓存，断点续传时跳过重新检测）
    continuous_segments = None
    if not args.force_redetect:
        continuous_segments = load_segments_cache(temp_dir)
        if continuous_segments:
            print(f"✓ 使用缓存的语音片段信息 ({len(continuous_segments)} 个片段)\n")

    if continuous_segments is None:
        print("正在检测连续语音片段...")
        continuous_segments = detect_continuous_speech_segments(
            audio_file,
            args.silence_threshold,
            args.speech_pad
        )
        # 保存到缓存
        save_segments_cache(temp_dir, continuous_segments)
        print()

    if not continuous_segments:
        print("未检测到语音片段")
        return

    # 步骤2.5: 语言识别（仅在未指定 --language 时执行）
    language_info_map = {}  # 存储每个片段的语言信息

    if args.language:
        # 指定了语言,跳过语言检测,强制使用指定语言
        print(f"已指定语言: {args.language}，跳过语言检测\n")
        segments_to_process = continuous_segments
    else:
        # 未指定语言,使用语言识别辅助 Whisper
        print("未指定语言，启用语言识别辅助模式...")
        segments_with_lang = detect_language_for_segments(
            audio_file,
            continuous_segments,
            temp_dir
        )

        # 创建映射以便后续使用
        for info in segments_with_lang:
            language_info_map[info['segment']] = {
                'language': info['language'],
                'language_full': info['language_full'],
                'confidence': info['confidence'],
                'low_confidence': info['low_confidence']
            }

        # 如果指定了 --output，过滤片段
        if args.output:
            print(f"\n启用输出语言过滤: {', '.join(args.output)}")
            print("将处理以下片段:")
            print("  1. 高置信度且匹配目标语言的片段")
            print("  2. 低置信度片段(由 Whisper 自动识别)\n")

            filtered_segments = []
            skipped_high_conf = 0

            for segment in continuous_segments:
                if segment in language_info_map:
                    lang_info = language_info_map[segment]

                    if lang_info['low_confidence']:
                        # 低置信度片段: 保留,让 Whisper 自动识别
                        filtered_segments.append(segment)
                    elif lang_info['language'] in args.output:
                        # 高置信度且匹配目标语言: 保留
                        filtered_segments.append(segment)
                    else:
                        # 高置信度但不匹配目标语言: 跳过
                        skipped_high_conf += 1
                else:
                    # 没有语言信息的片段: 保留
                    filtered_segments.append(segment)

            segments_to_process = filtered_segments
            print(f"过滤结果: 将处理 {len(segments_to_process)} 个片段，跳过 {skipped_high_conf} 个高置信度非目标语言片段\n")
        else:
            segments_to_process = continuous_segments
            print(f"将处理所有 {len(segments_to_process)} 个语音片段\n")

    # 步骤2.8: 初始化 faster-whisper 模型（复用模型实例以提高效率）
    print("正在加载 faster-whisper 模型...")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    compute_type = "float16" if device == "cuda" else "int8"
    print(f"使用设备: {device}, 计算类型: {compute_type}")

    try:
        whisper_model = WhisperModel(args.model, device=device, compute_type=compute_type)
        print(f"✓ 模型 {args.model} 加载成功\n")
    except Exception as e:
        print(f"✗ 模型加载失败: {e}")
        import traceback
        traceback.print_exc()
        return

    # 步骤3 & 4: 切割并识别每个连续片段
    print("开始处理各个连续语音片段...\n")

    # 读取完整音频到内存（用于快速切割）
    print("正在读取完整音频到内存...")
    import soundfile as sf
    import numpy as np
    full_waveform, sample_rate = sf.read(audio_file)
    if len(full_waveform.shape) > 1:
        full_waveform = np.mean(full_waveform, axis=1)
    print(f"✓ 音频已加载到内存 ({len(full_waveform)/sample_rate:.1f}秒)\n")

    all_segments = []

    # 统计信息
    total_segments = len(segments_to_process)
    completed_count = 0
    skipped_count = 0
    failed_count = 0

    for i, (start_ms, end_ms) in enumerate(segments_to_process):
        print(f"【片段 {i+1}/{total_segments}】")
        print(f"  位置: {start_ms/1000:.2f}s - {end_ms/1000:.2f}s")
        print(f"  时长: {(end_ms - start_ms)/1000:.2f}s")

        # 决定使用哪种语言进行识别
        segment_language = None
        is_low_confidence = False

        if args.language:
            # 指定了 --language: 强制使用该语言
            segment_language = args.language
        elif (start_ms, end_ms) in language_info_map:
            # 未指定 --language: 使用语言识别辅助
            lang_info = language_info_map[(start_ms, end_ms)]
            print(f"  检测语言: {lang_info['language_full']} (置信度: {lang_info['confidence']:.2f})")
            is_low_confidence = lang_info['low_confidence']

            if is_low_confidence:
                # 低置信度: 不传递语言参数,让 Whisper 自动识别
                segment_language = None
                print(f"  ⚠️ 低置信度，Whisper 将自动识别语言")
            else:
                # 高置信度: 使用检测到的语言
                segment_language = lang_info['language']
                print(f"  ✓ 将使用检测到的语言: {segment_language}")

        # 检查是否已经识别完成
        if check_segment_completed(i, temp_dir):
            print(f"  ⏭️  片段已识别，跳过")
            whisper_result = load_existing_result(i, temp_dir)
            skipped_count += 1
        else:
            # 切割音频片段（内存模式）
            segment_file = os.path.join(temp_dir, f"segment_{i:04d}.wav")

            # 在内存中切割并保存（快速且保留文件用于人工检查）
            segment_array = cut_audio_segment_memory(
                full_waveform, sample_rate, start_ms, end_ms, segment_file
            )

            # 如果是低置信度片段，复制到单独文件夹
            if is_low_confidence:
                low_conf_dir = os.path.join(temp_dir, 'low_confidence_segments')
                os.makedirs(low_conf_dir, exist_ok=True)
                low_conf_file = os.path.join(low_conf_dir, f"segment_{i:04d}.wav")
                if not os.path.exists(low_conf_file):
                    shutil.copy2(segment_file, low_conf_file)
                    print(f"  💾 低置信度片段已保存到: low_confidence_segments/")

            # 用 faster-whisper 识别（传入模型实例和音频数组以复用和加速）
            whisper_result = transcribe_with_whisper(
                segment_file,
                segment_language,
                args.model,
                temp_dir,
                whisper_model_instance=whisper_model,
                audio_array=segment_array
            )

            if whisper_result.get('segments'):
                completed_count += 1
            else:
                failed_count += 1

        # 保存结果
        all_segments.append({
            'segment_index': i,
            'segment_start_ms': start_ms,
            'segment_end_ms': end_ms,
            'whisper_result': whisper_result
        })

        print()

    # 显示统计信息
    print("\n" + "="*50)
    print("处理统计:")
    print(f"  总片段数: {total_segments}")
    print(f"  新识别: {completed_count}")
    print(f"  跳过(已完成): {skipped_count}")
    print(f"  失败: {failed_count}")
    print("="*50 + "\n")
    
    # 步骤5: 保存 all_segments 数据（供 Web 服务使用）
    all_segments_file = os.path.join(temp_dir, 'all_segments.json')
    with open(all_segments_file, 'w', encoding='utf-8') as f:
        json.dump(all_segments, f, ensure_ascii=False, indent=2)
    print(f"✅ 片段信息已保存到: {all_segments_file}")

    # 步骤6: 生成SRT文件
    output_srt = Path(args.input_file).with_suffix('.srt')
    print(f"\n正在生成SRT字幕文件到: {output_srt}")
    generate_srt(all_segments, str(output_srt), args.output, args.strict)
    
    # 输出统计信息
    total_speech_duration = sum(
        seg['segment_end_ms'] - seg['segment_start_ms'] 
        for seg in all_segments
    ) / 1000
    
    # 读取原始音频总时长
    import wave
    with wave.open(audio_file, 'rb') as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        total_duration = frames / float(rate)
    
    print("\n" + "="*50)
    print("处理完成！")
    print("="*50)
    print(f"原始音频时长: {total_duration:.2f}秒")
    print(f"语音片段总时长: {total_speech_duration:.2f}秒")
    print(f"语音占比: {total_speech_duration/total_duration*100:.1f}%")
    print(f"检测到的语音片段: {len(continuous_segments)}")

    # 统计低置信度片段
    if language_info_map:
        low_conf_count = len([info for info in language_info_map.values() if info.get('low_confidence', False)])
        if low_conf_count > 0:
            print(f"低置信度片段: {low_conf_count} (已保存到 temp/low_confidence_segments/)")
        print(f"语言检测结果: {os.path.join(temp_dir, 'language_detection_results.json')}")

    print(f"处理的片段数量: {len(segments_to_process)}")
    print(f"SRT文件: {output_srt}")
    print(f"临时文件: {temp_dir}")


if __name__ == '__main__':
    main()
