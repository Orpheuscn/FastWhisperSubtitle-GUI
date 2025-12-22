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


def run_transcription(task_id, file_path, config):
    """在后台运行转录任务"""
    try:
        tasks[task_id]['status'] = 'running'
        tasks[task_id]['start_time'] = datetime.now().isoformat()
        
        # 构建命令行参数
        cmd = ['./venv/bin/python', 'vad_transcribe.py', file_path]
        
        # 添加模型参数
        cmd.extend(['--model', config.get('model', DEFAULT_CONFIG['model'])])
        
        # 添加语言参数
        if config.get('language'):
            cmd.extend(['--language', config['language']])
        
        # 添加输出语言过滤
        if config.get('output'):
            cmd.extend(['--output'] + config['output'])
        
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

        # 添加临时目录参数（使用项目根目录的 temp 文件夹）
        cmd.extend(['--temp-dir', TEMP_FOLDER])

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

            # 查找 temp 文件夹中的音频片段和 JSON 文件
            audio_segments = []
            if os.path.exists(TEMP_FOLDER):
                # 查找所有 segment_XXXX.wav 文件
                segment_files = sorted([f for f in os.listdir(TEMP_FOLDER) if f.startswith('segment_') and f.endswith('.wav')])
                for segment_file in segment_files:
                    segment_num = segment_file.replace('segment_', '').replace('.wav', '')
                    json_file = os.path.join(TEMP_FOLDER, f"segment_{segment_num}.json")

                    # 读取 JSON 文件获取字幕信息
                    if os.path.exists(json_file):
                        with open(json_file, 'r', encoding='utf-8') as f:
                            segment_data = json.load(f)
                            audio_segments.append({
                                'audio_file': f"segment_{segment_num}.wav",
                                'segments': segment_data.get('segments', [])
                            })

            tasks[task_id]['audio_segments'] = audio_segments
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


@app.route('/api/audio/<task_id>/<segment_file>', methods=['GET'])
def get_audio(task_id, segment_file):
    """获取音频片段文件"""
    if task_id not in tasks:
        return jsonify({'error': 'Task not found'}), 404

    # 验证文件名格式（防止路径遍历攻击）
    if not segment_file.startswith('segment_') or not segment_file.endswith('.wav'):
        return jsonify({'error': 'Invalid segment file name'}), 400

    wav_file = os.path.join(TEMP_FOLDER, segment_file)
    if not os.path.exists(wav_file):
        return jsonify({'error': 'Audio file does not exist'}), 404

    return send_file(
        wav_file,
        mimetype='audio/wav'
    )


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


if __name__ == '__main__':
    print("🚀 WhisperSubtitle Web Server 启动中...")
    print("📍 访问地址: http://localhost:5002")
    print("=" * 60)
    app.run(host='0.0.0.0', port=5002, debug=True)

