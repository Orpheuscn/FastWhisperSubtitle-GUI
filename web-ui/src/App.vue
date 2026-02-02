<script setup>
import { ref, computed } from 'vue'
import SubtitleEditor from './components/SubtitleEditor.vue'
import ManualSegmentModal from './components/ManualSegmentModal.vue'

const API_BASE = 'http://localhost:5002/api'

const selectedFile = ref(null)
const fileName = ref('')
const showAdvanced = ref(false)
const config = ref({
  model: './models/turbo',
  language: '',
  output: '',
  strict: false,
  silence_threshold: 2.0,
  speech_pad: 300,
  force_redetect: false
})

const taskId = ref('')
const taskStatus = ref('')
const audioSegments = ref([])  // 音频片段列表
const isProcessing = ref(false)
const fileInput = ref(null)

const handleFileSelect = (event) => {
  const file = event.target.files[0]
  if (!file) return
  selectedFile.value = file
  fileName.value = file.name
}

const handleDrop = (event) => {
  event.preventDefault()
  const file = event.dataTransfer.files[0]
  if (!file) return
  selectedFile.value = file
  fileName.value = file.name
}

const startTranscription = async () => {
  if (!selectedFile.value) return alert('请先选择文件')
  isProcessing.value = true
  audioSegments.value = []

  try {
    const formData = new FormData()
    formData.append('file', selectedFile.value)

    // 处理配置参数
    const requestConfig = { ...config.value }
    if (!requestConfig.language) delete requestConfig.language
    if (requestConfig.output) {
      requestConfig.output = requestConfig.output.split(/\s+/).filter(Boolean)
    } else {
      delete requestConfig.output
    }

    formData.append('config', JSON.stringify(requestConfig))

    const response = await fetch(`${API_BASE}/transcribe`, {
      method: 'POST',
      body: formData
    })

    const data = await response.json()
    if (response.ok) {
      taskId.value = data.task_id
      pollTask()
    } else {
      alert(`错误: ${data.error}`)
      isProcessing.value = false
    }
  } catch (error) {
    alert(`请求失败: ${error.message}`)
    isProcessing.value = false
  }
}

let pollInterval = null
const pollTask = () => {
  if (pollInterval) clearInterval(pollInterval)
  pollInterval = setInterval(async () => {
    try {
      const response = await fetch(`${API_BASE}/task/${taskId.value}`)
      const task = await response.json()
      taskStatus.value = task.status

      if (task.status === 'completed') {
        // 获取音频片段列表
        if (task.audio_segments) {
          audioSegments.value = task.audio_segments
        }

        clearInterval(pollInterval)
        isProcessing.value = false
      } else if (task.status === 'failed') {
        alert(`处理失败: ${task.error || '未知错误'}`)
        clearInterval(pollInterval)
        isProcessing.value = false
      }
    } catch (error) {
      console.error('轮询失败:', error)
    }
  }, 1000)
}

// 更新字幕（从子组件接收更新）
const handleSegmentsUpdate = async (updatedSegments) => {
  audioSegments.value = updatedSegments

  // 重新生成 SRT 并保存到后端
  const srtContent = segmentsToSRT(updatedSegments)

  try {
    await fetch(`${API_BASE}/subtitle/${taskId.value}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content: srtContent })
    })
  } catch (error) {
    console.error('保存字幕失败:', error)
  }
}

// 音频片段转 SRT 格式
const segmentsToSRT = (audioSegments) => {
  // 收集所有字幕，计算绝对时间
  const allSubtitles = []

  for (const audioSegment of audioSegments) {
    // 获取片段在原始音频中的起始时间（毫秒）
    const segmentStartMs = audioSegment.segment_start_ms || 0

    for (const segment of audioSegment.segments) {
      // Whisper 的时间戳是相对于当前片段的秒数
      // 需要加上当前片段在原始音频中的起始位置
      const absoluteStartSeconds = segmentStartMs / 1000 + segment.start
      const absoluteEndSeconds = segmentStartMs / 1000 + segment.end

      allSubtitles.push({
        start: absoluteStartSeconds,
        end: absoluteEndSeconds,
        text: segment.text
      })
    }
  }

  // 按照开始时间排序所有字幕
  allSubtitles.sort((a, b) => a.start - b.start)

  // 生成 SRT 格式
  const srtBlocks = allSubtitles.map((subtitle, index) => {
    const start = secondsToTime(subtitle.start)
    const end = secondsToTime(subtitle.end)
    return `${index + 1}\n${start} --> ${end}\n${subtitle.text}`
  })

  return srtBlocks.join('\n\n')
}

// 秒数转 SRT 时间格式
const secondsToTime = (seconds) => {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  const ms = Math.floor((seconds % 1) * 1000)
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')},${String(ms).padStart(3, '0')}`
}

const statusBadge = computed(() => {
  const badges = {
    pending: { text: '等待中', class: 'badge-warning' },
    running: { text: '处理中', class: 'badge-info' },
    completed: { text: '完成', class: 'badge-success' },
    failed: { text: '失败', class: 'badge-error' }
  }
  return badges[taskStatus.value] || { text: '', class: '' }
})

const showManualModal = ref(false)
const manualSegmentStatus = ref('')  // 手动片段识别状态
const isManualProcessing = ref(false)  // 是否正在处理手动片段

const handleManualSegmentSubmit = async (data) => {
  // 立即关闭浮窗并显示处理状态
  showManualModal.value = false
  isManualProcessing.value = true
  manualSegmentStatus.value = '正在识别片段...'
  
  try {
    const response = await fetch(`${API_BASE}/manual-segment/${taskId.value}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(data)
    })
    
    const result = await response.json()
    
    if (result.success) {
      console.log('✅ 手动片段识别成功:', result)
      console.log('   新片段数据:', result.segment)
      console.log('   - 语言:', result.segment.detected_language)
      console.log('   - 字幕数:', result.segment.segments?.length || 0)
      console.log('   - 有 audio_data:', !!result.segment.audio_data)
      
      // 手动转换新片段的 audio_data 为 Blob URL
      const newSegment = result.segment
      if (newSegment.audio_data) {
        console.log('   🔄 转换音频数据为 Blob URL...')
        try {
          const byteCharacters = atob(newSegment.audio_data)
          const byteNumbers = new Array(byteCharacters.length)
          for (let i = 0; i < byteCharacters.length; i++) {
            byteNumbers[i] = byteCharacters.charCodeAt(i)
          }
          const byteArray = new Uint8Array(byteNumbers)
          const blob = new Blob([byteArray], { type: 'audio/wav' })
          const blobUrl = URL.createObjectURL(blob)
          
          // 将转换后的 Blob URL 添加到 segment 对象
          newSegment.audioBlobUrl = blobUrl
          console.log('   ✅ 音频数据转换完成')
        } catch (e) {
          console.error('   ❌ 音频数据转换失败:', e)
        }
      }
      
      // 创建新数组（包含现有片段和新片段），然后排序
      const newSegments = [...audioSegments.value, newSegment]
      newSegments.sort((a, b) => a.segment_start_ms - b.segment_start_ms)
      
      // 找到新片段在排序后的位置（第几个）
      const segmentIndex = newSegments.findIndex(seg => 
        seg.segment_start_ms === newSegment.segment_start_ms && 
        seg.audio_file === newSegment.audio_file
      )
      const segmentNumber = segmentIndex + 1
      
      // 用新数组替换旧数组，触发响应式更新
      audioSegments.value = newSegments
      
      console.log('   更新后总片段数:', audioSegments.value.length)
      console.log('   新片段位置:', segmentNumber)
      
      // 显示成功状态
      manualSegmentStatus.value = `片段 ${segmentNumber} 识别完成！`
      
      // 3秒后清除状态
      setTimeout(() => {
        manualSegmentStatus.value = ''
        isManualProcessing.value = false
      }, 3000)
    } else {
      manualSegmentStatus.value = `识别失败: ${result.error}`
      isManualProcessing.value = false
      // 3秒后清除错误状态
      setTimeout(() => {
        manualSegmentStatus.value = ''
      }, 3000)
    }
  } catch (error) {
    console.error('手动添加片段失败:', error)
    manualSegmentStatus.value = `请求失败: ${error.message}`
    isManualProcessing.value = false
    // 3秒后清除错误状态
    setTimeout(() => {
      manualSegmentStatus.value = ''
    }, 3000)
  }
}
</script>

<template>
  <div class="min-h-screen bg-base-200 p-4 md:p-8">
    <div class="max-w-5xl mx-auto space-y-8">
      <!-- Header Section -->
      <header class="text-center space-y-2 py-8">
        <h1 class="text-5xl font-black bg-gradient-to-r from-primary to-accent bg-clip-text text-transparent">
          FastWhisperSubtitle
        </h1>
        <p class="text-base-content/60 text-lg">快速、精准的高级字幕生成工具</p>
      </header>

      <!-- Status Alerts -->
      <div v-if="manualSegmentStatus" class="alert shadow-lg border-none" :class="{
        'alert-info': isManualProcessing,
        'alert-success': !isManualProcessing && manualSegmentStatus.includes('完成'),
        'alert-error': manualSegmentStatus.includes('失败')
      }">
        <span v-if="isProcessing" class="loading loading-spinner"></span>
        <svg v-else xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" class="stroke-current shrink-0 w-6 h-6">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
        </svg>
        <div>
          <h3 class="font-bold">{{ manualSegmentStatus }}</h3>
        </div>
      </div>

      <main class="card bg-base-100 shadow-2xl overflow-visible">
        <div class="card-body p-6 md:p-10 space-y-8">
          <!-- File Selection Area -->
          <div
            class="group relative border-2 border-dashed border-primary/30 rounded-3xl p-12 text-center cursor-pointer hover:border-primary hover:bg-primary/5 transition-all duration-300"
            :class="{ 'bg-primary/10 border-primary': fileName }"
            @click="$refs.fileInput.click()"
            @drop="handleDrop"
            @dragover.prevent
          >
            <div class="flex flex-col items-center gap-4">
              <div class="w-20 h-20 rounded-2xl bg-primary/10 flex items-center justify-center text-4xl group-hover:scale-110 transition-transform duration-300">
                {{ fileName ? '📄' : '📤' }}
              </div>
              <div v-if="!fileName" class="space-y-1">
                <p class="text-xl font-bold">点击或拖拽音频文件</p>
                <p class="text-sm opacity-50">支持 MP3, WAV, MP4, MKV 等常见格式</p>
              </div>
              <div v-else class="space-y-1">
                <p class="text-xl font-bold text-primary">{{ fileName }}</p>
                <p class="text-sm opacity-50">已选择，点击可更换</p>
              </div>
            </div>
          </div>
          <input ref="fileInput" type="file" class="hidden" @change="handleFileSelect" />

          <!-- Advanced Settings -->
          <div class="collapse collapse-arrow bg-base-200 rounded-2xl">
            <input type="checkbox" v-model="showAdvanced" />
            <div class="collapse-title text-lg font-bold flex items-center gap-2">
              <span>⚙️</span>
              配置与选项
            </div>
            <div class="collapse-content">
              <div class="grid grid-cols-1 md:grid-cols-2 gap-6 pt-4">
                <div class="form-control w-full">
                  <label class="label">
                    <span class="label-text font-bold">识别语言</span>
                    <span class="label-text-alt opacity-50">留空则自动检测</span>
                  </label>
                  <input v-model="config.language" type="text" placeholder="例如: en, zh" class="input input-bordered focus:input-primary w-full" />
                </div>

                <div class="form-control w-full">
                  <label class="label">
                    <span class="label-text font-bold">Whisper 模型</span>
                  </label>
                  <select v-model="config.model" class="select select-bordered focus:select-primary w-full">
                    <option value="./models/base">Base (超快)</option>
                    <option value="./models/turbo">Turbo (平衡 - 推荐)</option>
                    <option value="./models/large-v3">Large V3 (最精准)</option>
                  </select>
                </div>

                <div class="form-control w-full">
                  <label class="label">
                    <span class="label-text font-bold">输出语言过滤</span>
                    <span class="label-text-alt opacity-50">仅保留特定语言</span>
                  </label>
                  <input v-model="config.output" type="text" placeholder="空格分隔 (如: en zh)" class="input input-bordered focus:input-primary w-full" />
                </div>

                <div class="form-control w-full">
                  <label class="label">
                    <span class="label-text font-bold">静音阈值 (秒)</span>
                  </label>
                  <input v-model.number="config.silence_threshold" type="number" step="0.1" class="input input-bordered focus:input-primary w-full" />
                </div>

                <div class="form-control w-full">
                  <label class="label">
                    <span class="label-text font-bold">语音填充 (毫秒)</span>
                  </label>
                  <input v-model.number="config.speech_pad" type="number" class="input input-bordered focus:input-primary w-full" />
                </div>

                <div class="flex flex-col gap-3 justify-center">
                  <label class="label cursor-pointer justify-start gap-4 p-0 group/check">
                    <input type="checkbox" v-model="config.strict" class="checkbox checkbox-primary border-2 border-primary/50" />
                    <span class="label-text font-medium group-hover/check:text-primary transition-colors">严格模式 (质量过滤)</span>
                  </label>
                  <label class="label cursor-pointer justify-start gap-4 p-0 group/check">
                    <input type="checkbox" v-model="config.force_redetect" class="checkbox checkbox-primary border-2 border-primary/50" />
                    <span class="label-text font-medium group-hover/check:text-primary transition-colors">强制重新检测</span>
                  </label>
                </div>
              </div>
            </div>
          </div>

          <!-- Action Button -->
          <div class="card-actions">
            <button
              @click="startTranscription"
              class="btn btn-primary btn-lg btn-block h-16 text-lg font-bold gap-3 shadow-lg shadow-primary/20"
              :class="{ 'loading': isProcessing }"
              :disabled="!selectedFile || isProcessing"
            >
              <span v-if="!isProcessing" class="text-2xl">⚡</span>
              {{ isProcessing ? '处理中... 请稍候' : '一键生成字幕' }}
            </button>
          </div>

          <!-- Progress / Status bar -->
          <div v-if="taskStatus && taskStatus !== 'completed'" class="flex flex-col items-center gap-3 py-4">
            <div class="flex items-center gap-2">
               <span class="loading loading-dots loading-md text-primary"></span>
               <span class="badge badge-lg font-medium" :class="statusBadge.class">{{ statusBadge.text }}</span>
            </div>
            <progress class="progress progress-primary w-full max-w-md" v-if="taskStatus === 'running'"></progress>
          </div>
        </div>
      </main>

      <!-- Editor Section -->
      <section v-if="audioSegments.length > 0" class="animate-in fade-in slide-in-from-bottom-5 duration-500">
        <SubtitleEditor
          :task-id="taskId"
          :audio-segments="audioSegments"
          @update:segments="handleSegmentsUpdate"
        />
      </section>
    </div>

    <!-- Floating Action Button -->
    <div v-if="taskStatus === 'completed'" class="fixed bottom-10 right-10">
      <div class="tooltip tooltip-left" data-tip="手动添加片段">
        <button 
          @click="showManualModal = true"
          class="btn btn-circle btn-accent btn-lg shadow-2xl hover:scale-110 transition-transform"
        >
          <svg xmlns="http://www.w3.org/2000/svg" class="h-8 w-8" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
          </svg>
        </button>
      </div>
    </div>

    <!-- Modals -->
    <ManualSegmentModal
      :is-open="showManualModal"
      @close="showManualModal = false"
      @submit="handleManualSegmentSubmit"
    />
  </div>
</template>

