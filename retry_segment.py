#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
重新识别单个音频片段
直接调用 Whisper，不使用 VAD
"""

import argparse
import json
import os
import sys
import torch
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

try:
    from transliterate import translit
    TRANSLITERATE_AVAILABLE = True
except ImportError:
    TRANSLITERATE_AVAILABLE = False

def transliterate_text(text: str, language: str) -> str:
    """根据语言将文本转换为罗马音"""
    if not text:
        return ""
    
    # 日语使用 pykakasi
    if language in ['ja', 'jp', 'japanese'] and PYKAKASI_AVAILABLE:
        try:
            kks = get_kakasi()
            result = kks.convert(text)
            return ' '.join([item['hepburn'] for item in result])
        except:
            pass
    
    # 俄语等西里尔字母语言
    if language in ['ru', 'uk', 'be'] and TRANSLITERATE_AVAILABLE:
        try:
            return translit(text, language, reversed=True)
        except:
            pass
    
    # 其他非拉丁语言
    if TRANSLITERATE_AVAILABLE and any(ord(c) > 127 for c in text):
        try:
            return translit(text, reversed=True)
        except:
            pass
    
    return ""


def transcribe_segment(audio_file: str, language: str = None, model: str = './models/turbo', output_file: str = None):
    """
    使用 faster-whisper 识别单个音频片段
    
    参数:
        audio_file: 音频文件路径
        language: 语言代码（如 'en', 'zh'），None 表示自动检测
        model: 模型名称或路径
        output_file: 输出 JSON 文件路径（可选）
    
    返回:
        识别结果字典
    """
    print(f"🎤 正在识别音频片段: {audio_file}")
    print(f"📦 使用模型: {model}")
    
    if language:
        print(f"🌍 指定语言: {language}")
    else:
        print(f"🌍 自动检测语言")
    
    try:
        # 自动选择设备和计算类型
        device = "cuda" if torch.cuda.is_available() else "cpu"
        compute_type = "float16" if device == "cuda" else "int8"
        
        print(f"💻 设备: {device}")
        print(f"🔢 计算类型: {compute_type}")
        
        # 加载模型
        print(f"⏳ 加载 Whisper 模型...")
        whisper_model = WhisperModel(model, device=device, compute_type=compute_type)
        
        # 转录
        print(f"⏳ 开始识别...")
        transcribe_kwargs = {
            'audio': audio_file,
            'language': language.lower() if language else None,
            'beam_size': 5,
            'vad_filter': False
        }
        
        segments_generator, info = whisper_model.transcribe(**transcribe_kwargs)
        
        # 将生成器转换为列表
        segments_list = []
        full_text_parts = []
        
        for segment in segments_generator:
            # 生成音译
            transliterated = transliterate_text(segment.text, info.language)
            
            # 调试日志（第一条字幕）
            if len(segments_list) == 0:
                print(f"🔍 音译调试:")
                print(f"   语言: {info.language}")
                print(f"   原文: {segment.text[:50]}...")
                print(f"   音译: {transliterated[:50] if transliterated else '(空)'}")
            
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
        
        # 构建结果
        result = {
            'text': ''.join(full_text_parts),
            'segments': segments_list,
            'language': info.language
        }
        
        print(f"✅ 识别完成!")
        print(f"   检测语言: {info.language}")
        print(f"   字幕片段数: {len(segments_list)}")
        
        # 保存到文件
        if output_file:
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            print(f"💾 结果已保存到: {output_file}")
        
        return result
        
    except Exception as e:
        print(f"❌ 识别失败: {e}")
        import traceback
        traceback.print_exc()
        return None


def main():
    parser = argparse.ArgumentParser(description='重新识别单个音频片段')
    parser.add_argument('audio_file', help='音频文件路径')
    parser.add_argument('--language', '-l', help='语言代码（如：en, zh, ja）')
    parser.add_argument('--model', '-m', default='./models/turbo', help='Whisper 模型（默认：./models/turbo）')
    parser.add_argument('--output', '-o', help='输出 JSON 文件路径（默认：覆盖原文件）')
    
    args = parser.parse_args()
    
    if not os.path.exists(args.audio_file):
        print(f"❌ 文件不存在: {args.audio_file}")
        sys.exit(1)
    
    # 如果没有指定输出文件，使用默认路径
    if not args.output:
        # 替换 .wav 为 .json
        args.output = args.audio_file.replace('.wav', '.json')
    
    result = transcribe_segment(
        audio_file=args.audio_file,
        language=args.language,
        model=args.model,
        output_file=args.output
    )
    
    if result:
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == '__main__':
    main()

