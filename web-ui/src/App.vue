<script setup>
import { ref, computed } from 'vue'
import SubtitleEditor from './components/SubtitleEditor.vue'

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
  let srtIndex = 1
  const srtBlocks = []

  for (const audioSegment of audioSegments) {
    for (const segment of audioSegment.segments) {
      const start = secondsToTime(segment.start)
      const end = secondsToTime(segment.end)
      srtBlocks.push(`${srtIndex}\n${start} --> ${end}\n${segment.text}`)
      srtIndex++
    }
  }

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
</script>

<template>
  <div class="min-h-screen bg-base-200 p-6">
    <div class="max-w-5xl mx-auto space-y-6">
      <div class="text-center py-4">
        <h1 class="text-5xl font-bold">🎬 WhisperSubtitle</h1>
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
  </div>
</template>
