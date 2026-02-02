#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WhisperSubtitle Web 服务端
提供 RESTful API 接口供前端调用
"""

from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import subprocess
import os
import json
import threading
import uuid
import hashlib
from datetime import datetime
from werkzeug.utils import secure_filename

app = Flask(__name__)
CORS(app)

# 上传文件配置
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    print(f"✅ 创建上传目录: {UPLOAD_FOLDER}")

# Temp 文件夹（存放 WAV 音频）
TEMP_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'temp')
if not os.path.exists(TEMP_FOLDER):
    os.makedirs(TEMP_FOLDER, exist_ok=True)
    print(f"✅ 创建临时目录: {TEMP_FOLDER}")

# 任务状态存储
tasks = {}

# 默认配置
DEFAULT_CONFIG = {
    'model': './models/turbo',
    'language': None,
    'output': None,
    'strict': False,
    'silence_threshold': 2.0,
    'speech_pad': 300,
    'force_redetect': False
}


def calculate_file_hash(file_path):
    """计算文件的 MD5 hash 值"""
    hash_md5 = hashlib.md5()
    with open(file_path, "rb") as f:
        # 分块读取，避免大文件占用过多内存
        for chunk in iter(lambda: f.read(4096), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()


def cleanup_task_files(task_id):
    """清理任务相关的上传文件（保留 temp 文件夹用于断点续传）"""
    import shutil

    try:
        # 只清理 uploads 文件夹中的所有文件
        # temp 文件夹保留，用于 vad_transcribe.py 的断点续传功能
        if os.path.exists(UPLOAD_FOLDER):
            for filename in os.listdir(UPLOAD_FOLDER):
                file_path = os.path.join(UPLOAD_FOLDER, filename)
                try:
                    if os.path.isfile(file_path):
                        os.remove(file_path)
                    elif os.path.isdir(file_path):
                        shutil.rmtree(file_path)
                except Exception as e:
                    print(f"⚠️ 删除文件失败 {file_path}: {e}")
            print(f"✅ 已清理 uploads 文件夹（temp 文件夹保留用于断点续传）")

    except Exception as e:
        print(f"⚠️ 清理上传文件失败: {e}")


def run_transcription(task_id, file_path, config):
    """在后台运行转录任务"""
    try:
        tasks[task_id]['status'] = 'running'
        tasks[task_id]['start_time'] = datetime.now().isoformat()

        # 计算文件 hash 值，创建独立的 temp 文件夹
        file_hash = calculate_file_hash(file_path)
        task_temp_dir = os.path.join(TEMP_FOLDER, file_hash)
        os.makedirs(task_temp_dir, exist_ok=True)

        # 保存 temp 目录到任务信息中
        tasks[task_id]['temp_dir'] = task_temp_dir
        tasks[task_id]['file_hash'] = file_hash

        print(f"📁 任务 {task_id} 的临时目录: {task_temp_dir}")
        print(f"🔑 文件 hash: {file_hash}")

        # 构建命令行参数
        cmd = ['./venv/bin/python', 'vad_transcribe.py', file_path]

        # 添加模型参数
        cmd.extend(['--model', config.get('model', DEFAULT_CONFIG['model'])])

        # 添加语言参数
        if config.get('language'):
            cmd.extend(['--language', config['language']])

        # 添加输出语言过滤
        output_languages = config.get('output', [])
        if output_languages:
            cmd.extend(['--output'] + output_languages)

        # 保存输出语言过滤到任务信息（用于前端过滤）
        tasks[task_id]['output_languages'] = output_languages

        # 添加严格模式
        if config.get('strict', False):
            cmd.append('--strict')

        # 添加静音阈值
        silence_threshold = config.get('silence_threshold', DEFAULT_CONFIG['silence_threshold'])
        cmd.extend(['--silence-threshold', str(silence_threshold)])

        # 添加语音 padding
        speech_pad = config.get('speech_pad', DEFAULT_CONFIG['speech_pad'])
        cmd.extend(['--speech-pad', str(speech_pad)])

        # 添加强制重新检测
        if config.get('force_redetect', False):
            cmd.append('--force-redetect')

        # 添加临时目录参数（使用基于文件 hash 的独立 temp 文件夹）
        cmd.extend(['--temp-dir', task_temp_dir])

        # 执行命令
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )
        
        # 实时读取输出
        output_lines = []
        for line in process.stdout:
            output_lines.append(line.rstrip())
            tasks[task_id]['output'] = '\n'.join(output_lines)
        
        process.wait()
        
        # 检查结果
        if process.returncode == 0:
            tasks[task_id]['status'] = 'completed'
            tasks[task_id]['end_time'] = datetime.now().isoformat()

            # 查找生成的 SRT 文件
            base_name = os.path.splitext(file_path)[0]
            srt_file = f"{base_name}.srt"
            if os.path.exists(srt_file):
                tasks[task_id]['srt_file'] = srt_file
                tasks[task_id]['srt_filename'] = os.path.basename(srt_file)

            # 读取 SRT 内容用于编辑器
            if os.path.exists(srt_file):
                with open(srt_file, 'r', encoding='utf-8') as f:
                    tasks[task_id]['srt_content'] = f.read()

            # 查找任务专属 temp 文件夹中的音频片段和 JSON 文件，并转换为 base64
            import base64
            audio_segments = []
            task_temp_dir = tasks[task_id].get('temp_dir', TEMP_FOLDER)
            output_languages = tasks[task_id].get('output_languages', [])  # 获取输出语言过滤

            if os.path.exists(task_temp_dir):
                # 查找所有 segment_XXXX.wav 文件
                segment_files = sorted([f for f in os.listdir(task_temp_dir) if f.startswith('segment_') and f.endswith('.wav')])
                for segment_file in segment_files:
                    segment_num = segment_file.replace('segment_', '').replace('.wav', '')
                    json_file = os.path.join(task_temp_dir, f"segment_{segment_num}.json")
                    wav_file = os.path.join(task_temp_dir, segment_file)

                    # 读取 JSON 文件获取字幕信息
                    if os.path.exists(json_file) and os.path.exists(wav_file):
                        with open(json_file, 'r', encoding='utf-8') as f:
                            segment_data = json.load(f)

                        # 获取 Whisper 检测到的语言
                        detected_language = segment_data.get('language', 'unknown')

                        # 应用输出语言过滤（与 vad_transcribe.py 中的逻辑一致）
                        if output_languages and detected_language not in output_languages:
                            # 跳过不在输出语言列表中的片段
                            print(f"⏭️  跳过片段 {segment_num}（语言: {detected_language}，不在输出语言列表中）")
                            continue

                        # 读取音频文件并转换为 base64
                        with open(wav_file, 'rb') as f:
                            audio_base64 = base64.b64encode(f.read()).decode('utf-8')

                        # 从 all_segments.json 中读取片段的起始时间
                        segment_start_ms = 0
                        segment_end_ms = 0
                        
                        # 判断是否是手动添加的片段
                        is_manual_segment = segment_num.startswith('manual_')
                        
                        if is_manual_segment:
                            # 手动片段：从 segment_data 中读取时间信息
                            segment_start_ms = segment_data.get('segment_start_ms', 0)
                            segment_end_ms = segment_data.get('segment_end_ms', 0)
                            print(f"📌 加载手动片段: {segment_num} ({segment_start_ms}ms - {segment_end_ms}ms)")
                        else:
                            # 普通片段：从 all_segments.json 中查找
                            all_segments_file = os.path.join(task_temp_dir, 'all_segments.json')
                            if os.path.exists(all_segments_file):
                                with open(all_segments_file, 'r', encoding='utf-8') as f:
                                    all_segments_data = json.load(f)
                                    # 查找对应的片段信息
                                    try:
                                        segment_index = int(segment_num)
                                        for seg in all_segments_data:
                                            if seg.get('segment_index') == segment_index:
                                                segment_start_ms = seg.get('segment_start_ms', 0)
                                                segment_end_ms = seg.get('segment_end_ms', 0)
                                                break
                                    except ValueError:
                                        print(f"⚠️  无法解析片段索引: {segment_num}")

                        audio_segments.append({
                            'audio_file': f"segment_{segment_num}.wav",
                            'audio_data': audio_base64,  # base64 编码的音频数据
                            'segment_start_ms': segment_start_ms,  # 片段在原始音频中的起始时间（毫秒）
                            'segment_end_ms': segment_end_ms,      # 片段在原始音频中的结束时间（毫秒）
                            'detected_language': detected_language,  # Whisper 实际识别的语言
                            'segments': segment_data.get('segments', [])
                        })

            tasks[task_id]['audio_segments'] = audio_segments

            # 打印过滤统计
            if output_languages:
                print(f"✅ 输出语言过滤: 只保留 {', '.join(output_languages)} 的片段")
                print(f"   返回给前端的片段数: {len(audio_segments)}")

            # 清理所有临时文件
            cleanup_task_files(task_id)
        else:
            tasks[task_id]['status'] = 'failed'
            tasks[task_id]['error'] = f"Process exited with code {process.returncode}"

    except Exception as e:
        tasks[task_id]['status'] = 'failed'
        tasks[task_id]['error'] = str(e)
        import traceback
        tasks[task_id]['traceback'] = traceback.format_exc()

    finally:
        # 删除上传的原始文件（脚本已经转换成 WAV 了）
        try:
            if os.path.exists(file_path) and file_path.startswith(UPLOAD_FOLDER):
                os.remove(file_path)
                print(f"✅ 已删除上传文件: {file_path}")
        except Exception as e:
            print(f"⚠️ 删除上传文件失败: {e}")


@app.route('/api/config', methods=['GET'])
def get_config():
    """获取默认配置"""
    return jsonify(DEFAULT_CONFIG)


@app.route('/api/transcribe', methods=['POST'])
def transcribe():
    """开始转录任务（接收文件上传）"""
    # 检查是否有文件
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Empty filename'}), 400

    # 保存上传的文件
    filename = secure_filename(file.filename)
    file_path = os.path.join(UPLOAD_FOLDER, f"{uuid.uuid4()}_{filename}")
    file.save(file_path)

    # 获取配置
    config_str = request.form.get('config', '{}')
    config = json.loads(config_str)

    # 创建任务
    task_id = str(uuid.uuid4())
    tasks[task_id] = {
        'id': task_id,
        'file_path': file_path,
        'original_filename': filename,
        'status': 'pending',
        'output': '',
        'created_time': datetime.now().isoformat()
    }

    # 在后台线程中运行
    thread = threading.Thread(target=run_transcription, args=(task_id, file_path, config))
    thread.daemon = True
    thread.start()

    return jsonify({'task_id': task_id})


@app.route('/api/task/<task_id>', methods=['GET'])
def get_task(task_id):
    """获取任务状态"""
    if task_id not in tasks:
        return jsonify({'error': 'Task not found'}), 404

    return jsonify(tasks[task_id])


@app.route('/api/download/srt/<task_id>', methods=['GET'])
def download_srt(task_id):
    """下载 SRT 字幕文件"""
    if task_id not in tasks:
        return jsonify({'error': 'Task not found'}), 404

    task = tasks[task_id]
    if 'srt_file' not in task:
        return jsonify({'error': 'SRT file not found'}), 404

    srt_file = task['srt_file']
    if not os.path.exists(srt_file):
        return jsonify({'error': 'SRT file does not exist'}), 404

    return send_file(
        srt_file,
        as_attachment=True,
        download_name=task.get('srt_filename', 'subtitle.srt'),
        mimetype='text/plain'
    )


# 音频文件端点已移除 - 音频数据现在通过 base64 编码在任务状态中返回
# 前端使用 Blob URL 播放音频，不再需要从后端下载


@app.route('/api/subtitle/<task_id>', methods=['PUT'])
def update_subtitle(task_id):
    """更新字幕内容"""
    if task_id not in tasks:
        return jsonify({'error': 'Task not found'}), 404

    task = tasks[task_id]
    if 'srt_file' not in task:
        return jsonify({'error': 'SRT file not found'}), 404

    data = request.json
    new_content = data.get('content', '')

    # 保存更新后的字幕
    srt_file = task['srt_file']
    with open(srt_file, 'w', encoding='utf-8') as f:
        f.write(new_content)

    task['srt_content'] = new_content

    return jsonify({'success': True, 'message': 'Subtitle updated'})


@app.route('/api/cleanup/temp', methods=['POST'])
def cleanup_temp():
    """手动清理 temp 文件夹（用于释放磁盘空间）"""
    import shutil

    try:
        if os.path.exists(TEMP_FOLDER):
            for filename in os.listdir(TEMP_FOLDER):
                file_path = os.path.join(TEMP_FOLDER, filename)
                try:
                    if os.path.isfile(file_path):
                        os.remove(file_path)
                    elif os.path.isdir(file_path):
                        shutil.rmtree(file_path)
                except Exception as e:
                    print(f"⚠️ 删除文件失败 {file_path}: {e}")
            print(f"✅ 已手动清理 temp 文件夹")
            return jsonify({'success': True, 'message': 'Temp folder cleaned'})
        else:
            return jsonify({'success': False, 'message': 'Temp folder does not exist'}), 404
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/retry-segment/<task_id>', methods=['POST'])
def retry_segment(task_id):
    """重新识别单个片段"""
    try:
        data = request.json
        segment_file = data.get('segment_file')
        language = data.get('language')
        segment_start_ms = data.get('segment_start_ms', 0)
        segment_end_ms = data.get('segment_end_ms', 0)

        if task_id not in tasks:
            return jsonify({'success': False, 'error': 'Task not found'}), 404

        task_temp_dir = tasks[task_id].get('temp_dir', TEMP_FOLDER)
        segment_path = os.path.join(task_temp_dir, segment_file)

        if not os.path.exists(segment_path):
            return jsonify({'success': False, 'error': 'Segment file not found'}), 404

        # 构建命令行参数 - 使用 retry_segment.py 脚本
        cmd = [
            './venv/bin/python', 'retry_segment.py',
            segment_path,
            '--model', DEFAULT_CONFIG['model']
        ]

        # 添加语言参数
        if language:
            cmd.extend(['--language', language])

        # 输出文件路径
        segment_num = segment_file.replace('segment_', '').replace('.wav', '')
        json_file = os.path.join(task_temp_dir, f"segment_{segment_num}.json")
        cmd.extend(['--output', json_file])

        print(f"🔄 重试识别片段: {segment_file}")
        print(f"   语言: {language or '自动检测'}")
        print(f"   命令: {' '.join(cmd)}")

        # 执行命令
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True
        )

        # 等待完成
        stdout, _ = process.communicate()
        print(stdout)

        if process.returncode == 0:
            # 读取识别结果
            if os.path.exists(json_file):
                with open(json_file, 'r', encoding='utf-8') as f:
                    segment_data = json.load(f)

                # 转换时间戳为绝对时间
                # Whisper 返回的时间戳是相对于片段的，需要加上片段在原始音频中的起始时间
                segments = []
                for seg in segment_data.get('segments', []):
                    # 计算绝对时间（秒）
                    absolute_start = segment_start_ms / 1000 + seg['start']
                    absolute_end = segment_start_ms / 1000 + seg['end']

                    segments.append({
                        'start': seg['start'],  # 保留相对时间，前端会自己计算绝对时间
                        'end': seg['end'],
                        'text': seg['text'],
                        'transliterated': seg.get('transliterated', '')  # 包含音译文本
                    })

                return jsonify({
                    'success': True,
                    'segments': segments,
                    'detected_language': segment_data.get('language', 'unknown')
                })
            else:
                return jsonify({'success': False, 'error': 'Result file not found'}), 500
        else:
            return jsonify({'success': False, 'error': f'Process failed with code {process.returncode}'}), 500

    except Exception as e:
        print(f"⚠️ 重试片段失败: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/manual-segment/<task_id>', methods=['POST'])
def manual_segment(task_id):
    """手动添加并识别新的片段"""
    import time  # Fix: import time at the beginning to avoid UnboundLocalError
    try:
        data = request.json
        start_time = data.get('start')  # 秒
        end_time = data.get('end')      # 秒
        language = data.get('language')
        
        if start_time is None or end_time is None:
            return jsonify({'success': False, 'error': 'Missing start or end time'}), 400
            
        if float(start_time) >= float(end_time):
             return jsonify({'success': False, 'error': 'Start time must be less than end time'}), 400

        if task_id not in tasks:
            return jsonify({'success': False, 'error': 'Task not found'}), 404
            
        task = tasks[task_id]
        
        # 确定原始文件路径
        # 注意: 这里的 file_path 是上传时的临时文件路径。
        # 如果任务还在运行中或刚结束，它应该还在。
        # 如果被清理了，我们可能需要报错。
        # 但是根据 cleanup_task_files，uploads 文件夹被清理了，
        # 只有 temp 文件夹被保留。而 extracted_audio.wav 在 temp 文件夹中。
        # 所以我们应该优先使用 temp 文件夹中的 extracted_audio.wav
        
        task_temp_dir = task.get('temp_dir', TEMP_FOLDER)
        source_audio = os.path.join(task_temp_dir, 'extracted_audio.wav')
        
        if not os.path.exists(source_audio):
             # 尝试使用原始上传文件（如果还存在）
             source_audio = task.get('file_path')
             if not source_audio or not os.path.exists(source_audio):
                 return jsonify({'success': False, 'error': 'Source audio file not found'}), 404

        # 生成唯一的片段文件名
        segment_id = f"manual_{int(time.time()*1000)}"
        segment_filename = f"segment_{segment_id}.wav"
        segment_path = os.path.join(task_temp_dir, segment_filename)
        
        # 构建命令行参数
        cmd = [
            './venv/bin/python', 'retry_segment.py',
            source_audio,
            '--model', DEFAULT_CONFIG['model'],
            '--start', str(start_time),
            '--end', str(end_time),
            '--save-audio', segment_path
        ]

        if language:
            cmd.extend(['--language', language])
            
        # 输出 JSON 文件路径
        json_filename = f"segment_{segment_id}.json"
        json_file = os.path.join(task_temp_dir, json_filename)
        cmd.extend(['--output', json_file])
        
        print(f"✂️ 手动切片识别: {start_time}s - {end_time}s")
        print(f"   命令: {' '.join(cmd)}")
        
        # 执行命令
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True
        )
        
        stdout, _ = process.communicate()
        print(stdout)
        
        if process.returncode == 0:
             # 读取结果
             if os.path.exists(json_file):
                 with open(json_file, 'r', encoding='utf-8') as f:
                     segment_data = json.load(f)
                 
                 # 将时间信息添加到 segment_data 中，以便断点续传时使用
                 segment_data['segment_start_ms'] = float(start_time) * 1000
                 segment_data['segment_end_ms'] = float(end_time) * 1000
                 segment_data['is_manual'] = True
                 
                 # 重新保存 JSON 文件（包含时间信息）
                 with open(json_file, 'w', encoding='utf-8') as f:
                     json.dump(segment_data, f, ensure_ascii=False, indent=2)
                 
                 # 读取切片后的音频并转为 base64
                 import base64
                 if os.path.exists(segment_path):
                     with open(segment_path, 'rb') as f:
                         audio_base64 = base64.b64encode(f.read()).decode('utf-8')
                 else:
                     audio_base64 = ""
                 
                 # 构造返回给前端的 segment 对象
                 new_segment = {
                    'audio_file': segment_filename,
                    'audio_data': audio_base64,
                    'segment_start_ms': segment_data['segment_start_ms'],
                    'segment_end_ms': segment_data['segment_end_ms'],
                    'detected_language': segment_data.get('language', 'unknown'),
                    'segments': segment_data.get('segments', []),
                    'is_manual': True
                 }
                 
                 # 更新任务状态中的 audio_segments (可选，如果想持久化)
                 if 'audio_segments' in tasks[task_id]:
                      tasks[task_id]['audio_segments'].append(new_segment)
                      # 重新排序
                      tasks[task_id]['audio_segments'].sort(key=lambda x: x['segment_start_ms'])
                 
                 return jsonify({
                     'success': True,
                     'segment': new_segment
                 })
             else:
                 return jsonify({'success': False, 'error': 'Result file not found'}), 500
        else:
             return jsonify({'success': False, 'error': f'Process failed with code {process.returncode}'}), 500
             
    except Exception as e:
        print(f"⚠️ 手动切片失败: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/transliterate', methods=['POST'])
def transliterate_text_api():
    """
    文本音译API
    接收文本和语言，返回罗马音音译结果
    
    使用统一的 transliteration 模块（支持更多语言）
    """
    try:
        from transliteration import transliterate_text, get_transliteration_method
        
        data = request.get_json()
        text = data.get('text', '')
        language = data.get('language', '')
        
        if not text:
            return jsonify({'success': False, 'error': 'No text provided'}), 400
        
        # 使用统一的音译模块
        result = transliterate_text(text, language)
        method = get_transliteration_method(language)
        
        return jsonify({
            'success': True,
            'original': text,
            'transliterated': result,
            'language': language,
            'method': method
        })
            
    except Exception as e:
        print(f"⚠️ 音译失败: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/transliterate-batch', methods=['POST'])
def transliterate_batch_api():
    """
    批量音译API
    接收多个文本和语言，返回批量音译结果
    
    使用统一的 transliteration 模块（支持更多语言）
    """
    try:
        from transliteration import transliterate_text, get_transliteration_method
        
        data = request.get_json()
        items = data.get('items', [])  # [{"text": "...", "language": "ja"}, ...]
        
        if not items:
            return jsonify({'success': False, 'error': 'No items provided'}), 400
        
        results = []
        
        for item in items:
            text = item.get('text', '')
            language = item.get('language', '')
            
            if not text:
                results.append({'transliterated': '', 'method': 'empty'})
                continue
            
            # 使用统一的音译模块
            result = transliterate_text(text, language)
            method = get_transliteration_method(language)
            
            results.append({
                'transliterated': result,
                'method': method
            })
        
        return jsonify({
            'success': True,
            'results': results
        })
            
    except Exception as e:
        print(f"⚠️ 批量音译失败: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


if __name__ == '__main__':
    print("🚀 WhisperSubtitle Web Server 启动中...")
    print("📍 访问地址: http://localhost:5002")
    print("=" * 60)
    app.run(host='0.0.0.0', port=5002, debug=True)

