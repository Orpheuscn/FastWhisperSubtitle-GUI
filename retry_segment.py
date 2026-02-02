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
import shutil
import torch
from faster_whisper import WhisperModel

# 导入音译模块
from transliteration import transliterate_text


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
    parser.add_argument('--start', type=float, help='切割开始时间（秒）')
    parser.add_argument('--end', type=float, help='切割结束时间（秒）')
    parser.add_argument('--save-audio', help='保存切割后的音频到指定路径')
    
    args = parser.parse_args()
    
    if not os.path.exists(args.audio_file):
        print(f"❌ 文件不存在: {args.audio_file}")
        sys.exit(1)
    
    # 根据 start/end 是否存在，决定是否先切割音频
    target_audio = args.audio_file
    temp_segment_file = None
    
    if args.start is not None and args.end is not None:
        try:
            import subprocess
            import uuid
            
            # 创建临时文件
            temp_dir = os.path.dirname(args.output) if args.output else os.path.dirname(args.audio_file)
            temp_segment_file = os.path.join(temp_dir, f"temp_slice_{uuid.uuid4()}.wav")
            
            print(f"✂️  正在切割音频: {args.start}s - {args.end}s")
            
            # 使用 ffmpeg 切割
            # -ss position (seek to position) -t duration (duration of the clip) or -to position (end position)
            # 注意：放在 -i 之前会更快，但是可能不精确。放在 -i 之后更精确。这里我们需要精确。
            cmd = [
                'ffmpeg', '-y',
                '-i', args.audio_file,
                '-ss', str(args.start),
                '-to', str(args.end),
                '-c:a', 'pcm_s16le', '-ar', '16000', '-ac', '1',  # 转换为标准格式
                temp_segment_file
            ]
            
            subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            target_audio = temp_segment_file
            print(f"✅ 音频切割完成: {temp_segment_file}")
            
        except Exception as e:
            print(f"❌ 音频切割失败: {e}")
            sys.exit(1)

    # 如果没有指定输出文件，使用默认路径
    if not args.output:
        # 替换 .wav 为 .json
        if args.start is not None:
            # 如果是切割模式，生成一个新的名字
            base = os.path.splitext(args.audio_file)[0]
            args.output = f"{base}_{args.start}_{args.end}.json"
        else:
            args.output = args.audio_file.replace('.wav', '.json')
    
    try:
        result = transcribe_segment(
            audio_file=target_audio,
            language=args.language,
            model=args.model,
            output_file=args.output
        )
        
        # 清理临时切片文件
        if temp_segment_file and os.path.exists(temp_segment_file):
            # 注意：在这个场景下，或许我们希望保留这个WAV文件？
            # 这里的逻辑是：如果用户通过API调用，可能会希望保留这个切片WAV作为新的资源。
            # 但 retry_segment.py 作为一个工具脚本，它的主要职责是“识别”。
            # 前端/API层应该负责资源管理。
            # 为了简单起见，如果是在API中调用，我们会传入一个特定的 output 路径，
            # 我们可以约定：如果命令行参数指定了 keep-audio，就不删除。
            # 或者，简单点，我们在 API 层处理切割，这里只负责单纯的识别？
            # 不，根据 plan，是在这里处理切割。
            
            # 修改策略：不删除 target_audio，如果它是临时生成的，打印出来路径供调用者使用？
            # 或者，调用者应该知道生成的路径？
            # 让我们简单点：如果 args.sliced_audio_output 指定了路径，我们就把切好的文件移动过去，否则删除。
             if args.save_audio:
                 shutil.move(temp_segment_file, args.save_audio)
                 print(f"💾 切片音频已保存: {args.save_audio}")
             else:
                 os.remove(temp_segment_file)
                 pass

        if result:
            sys.exit(0)
        else:
            sys.exit(1)
            
    except Exception as e:
        print(f"❌ 处理失败: {e}")
        if temp_segment_file and os.path.exists(temp_segment_file):
            os.remove(temp_segment_file)
        sys.exit(1)


if __name__ == '__main__':
    main()

