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
  <div class="min-h-screen bg-base-200 p-6">
    <div class="max-w-5xl mx-auto space-y-6">
      <div class="text-center py-4">
        <h1 class="text-5xl font-bold">🎬 WhisperSubtitle</h1>
      </div>

      <!-- 手动片段识别状态提示 -->
      <div v-if="manualSegmentStatus" class="alert shadow-lg" :class="{
        'alert-info': isManualProcessing,
        'alert-success': !isManualProcessing && manualSegmentStatus.includes('完成'),
        'alert-error': manualSegmentStatus.includes('失败')
      }">
        <div class="flex items-center gap-3">
          <span v-if="isManualProcessing" class="loading loading-spinner loading-md"></span>
          <span v-else-if="manualSegmentStatus.includes('完成')" class="text-2xl">✅</span>
          <span v-else class="text-2xl">❌</span>
          <span class="text-lg font-semibold">{{ manualSegmentStatus }}</span>
        </div>
      </div>

      <div class="card bg-base-100 shadow-xl">
        <div class="card-body space-y-6">
          <!-- 文件选择区域 -->
          <div
            class="border-2 border-dashed border-accent rounded-xl p-16 text-center cursor-pointer hover:bg-base-200 hover:border-accent-focus transition-all"
            :class="{ 'bg-accent/5 border-accent-focus': fileName }"
            @click="$refs.fileInput.click()"
            @drop="handleDrop"
            @dragover.prevent
          >
            <div class="text-7xl mb-6">{{ fileName ? '✅' : '📁' }}</div>
            <div class="text-xl font-semibold" v-if="!fileName">拖拽文件或点击选择</div>
            <div v-else class="space-y-3">
              <div class="font-bold text-2xl text-accent">{{ fileName }}</div>
              <div class="text-sm opacity-60 mt-2">文件已选择，点击下方按钮开始处理</div>
            </div>
          </div>
          <input ref="fileInput" type="file" class="hidden" @change="handleFileSelect" />

          <!-- 高级设置折叠区域 -->
          <div class="collapse collapse-arrow bg-base-200">
            <input type="checkbox" v-model="showAdvanced" />
            <div class="collapse-title text-lg font-medium">
              ⚙️ 高级设置
            </div>
            <div class="collapse-content">
              <div class="space-y-4 pt-4">
                <!-- 第一行 -->
                <div class="grid grid-cols-2 gap-6">
                  <div class="form-control w-full">
                    <label class="label pb-2">
                      <span class="label-text font-semibold text-base">模型</span>
                    </label>
                    <select v-model="config.model" class="select select-bordered select-accent w-full h-14 text-base px-4">
                      <option value="./models/base">base (快速)</option>
                      <option value="./models/turbo">turbo (推荐)</option>
                    </select>
                  </div>
                  <div class="form-control w-full">
                    <label class="label pb-2">
                      <span class="label-text font-semibold text-base">语言</span>
                    </label>
                    <input v-model="config.language" type="text" placeholder="自动检测 (如: en, zh)" class="input input-bordered input-accent w-full h-14 text-base px-4" />
                  </div>
                </div>

                <!-- 第二行 -->
                <div class="grid grid-cols-2 gap-6">
                  <div class="form-control w-full">
                    <label class="label pb-2">
                      <span class="label-text font-semibold text-base">输出语言过滤</span>
                    </label>
                    <input v-model="config.output" type="text" placeholder="空格分隔 (如: en zh)" class="input input-bordered input-accent w-full h-14 text-base px-4" />
                  </div>
                  <div class="form-control w-full">
                    <label class="label pb-2">
                      <span class="label-text font-semibold text-base">静音阈值 (秒)</span>
                    </label>
                    <input v-model.number="config.silence_threshold" type="number" step="0.1" class="input input-bordered input-accent w-full h-14 text-base px-4" />
                  </div>
                </div>

                <!-- 第三行 -->
                <div class="grid grid-cols-2 gap-6">
                  <div class="form-control w-full">
                    <label class="label pb-2">
                      <span class="label-text font-semibold text-base">语音填充 (毫秒)</span>
                    </label>
                    <input v-model.number="config.speech_pad" type="number" class="input input-bordered input-accent w-full h-14 text-base px-4" />
                  </div>
                </div>

                <!-- 第四行 - 复选框 -->
                <div class="grid grid-cols-2 gap-6 pt-2">
                  <div class="form-control">
                    <label class="label cursor-pointer justify-start gap-4 py-4 hover:bg-base-200 rounded-lg px-2">
                      <input type="checkbox" v-model="config.strict" class="checkbox checkbox-accent checkbox-lg" />
                      <span class="label-text font-semibold text-base">严格模式 (质量过滤)</span>
                    </label>
                  </div>
                  <div class="form-control">
                    <label class="label cursor-pointer justify-start gap-4 py-4 hover:bg-base-200 rounded-lg px-2">
                      <input type="checkbox" v-model="config.force_redetect" class="checkbox checkbox-accent checkbox-lg" />
                      <span class="label-text font-semibold text-base">强制重新检测</span>
                    </label>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- 开始按钮 -->
          <button
            @click="startTranscription"
            class="btn btn-accent w-full text-xl h-20 font-bold shadow-lg hover:shadow-xl transition-all"
            :class="{ 'btn-disabled': !selectedFile || isProcessing }"
            :disabled="!selectedFile || isProcessing"
          >
            <span v-if="isProcessing" class="loading loading-spinner loading-lg"></span>
            <span v-if="!isProcessing" class="text-3xl">🚀</span>
            <span class="text-xl">{{ isProcessing ? '处理中...' : '开始生成字幕' }}</span>
          </button>

          <!-- 状态显示 -->
          <div v-if="taskStatus && taskStatus !== 'completed'" class="mt-6">
            <div class="flex items-center gap-3 justify-center">
              <span class="badge badge-lg" :class="statusBadge.class">{{ statusBadge.text }}</span>
            </div>
          </div>
        </div>
      </div>

      <!-- 字幕编辑器 -->
      <div v-if="audioSegments.length > 0" class="mt-8">
        <SubtitleEditor
          :task-id="taskId"
          :audio-segments="audioSegments"
          @update:segments="handleSegmentsUpdate"
        />
      </div>
    </div>

    <!-- 悬浮按钮 -->
    <div v-if="taskStatus === 'completed'" class="fixed bottom-8 right-8">
      <button 
        @click="showManualModal = true"
        class="btn btn-circle btn-primary btn-lg shadow-xl hover:scale-110 transition-transform"
        title="手动添加片段"
      >
        <span class="text-3xl">➕</span>
      </button>
    </div>

    <!-- 手动添加片段模态框 -->
    <ManualSegmentModal
      :is-open="showManualModal"
      @close="showManualModal = false"
      @submit="handleManualSegmentSubmit"
    />
  </div>
</template>
