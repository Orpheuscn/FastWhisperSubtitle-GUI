<template>
  <div class="card bg-base-100 shadow-xl">
    <div class="card-body">
      <h2 class="card-title text-2xl mb-4">
        <span class="text-accent">📝</span>
        字幕编辑器
      </h2>

      <!-- 音频片段列表 -->
      <div class="space-y-6 max-h-[800px] overflow-y-auto">
        <!-- 每个音频片段 -->
        <div
          v-for="(audioSegment, segmentIndex) in segments"
          :key="segmentIndex"
          class="card bg-base-200"
        >
          <div class="card-body p-0">
            <!-- 音频片段标题和播放器 (Sticky Header) -->
            <div class="sticky top-0 z-10 bg-base-200 p-4 pb-2 shadow-md">
              <div class="flex items-center gap-4">
                <span class="badge badge-accent badge-lg">片段 {{ segmentIndex + 1 }}</span>
                <span class="badge badge-info">{{ audioSegment.detected_language || 'unknown' }}</span>
                <audio
                  :ref="el => audioPlayers[segmentIndex] = el"
                  :src="audioSegment.audioBlobUrl"
                  controls
                  class="flex-1"
                ></audio>
                <!-- 重试按钮和语言输入框 -->
                <div class="flex items-center gap-2">
                  <input
                    v-model="retryLanguages[segmentIndex]"
                    type="text"
                    placeholder="语言代码"
                    class="input input-bordered input-sm w-20"
                    :disabled="retryingSegments[segmentIndex]"
                  />
                  <button
                    @click="retrySegment(segmentIndex)"
                    class="btn btn-sm btn-primary"
                    :disabled="retryingSegments[segmentIndex]"
                  >
                    <span v-if="retryingSegments[segmentIndex]" class="loading loading-spinner loading-xs"></span>
                    <span v-else>🔄 重试</span>
                  </button>
                </div>
              </div>
            </div>

            <!-- 该片段的字幕列表 -->
            <div class="space-y-3 ml-4 p-4 pt-2">
              <div
                v-for="(subtitle, subIndex) in audioSegment.segments"
                :key="subIndex"
                class="card bg-base-300 hover:bg-base-100 transition-all"
              >
                <div class="card-body p-3">
                  <!-- 时间轴 -->
                  <div class="flex items-center gap-3 mb-2">
                    <div class="text-xs font-mono text-base-content/70">
                      {{ formatAbsoluteTime(audioSegment, subtitle.start) }} → {{ formatAbsoluteTime(audioSegment, subtitle.end) }}
                    </div>
                    <button
                      @click="deleteSubtitle(segmentIndex, subIndex)"
                      class="btn btn-circle btn-xs btn-error ml-auto"
                    >
                      🗑️
                    </button>
                  </div>

                  <!-- 字幕文本 -->
                  <div v-if="!isEditing(segmentIndex, subIndex)" @click="startEdit(segmentIndex, subIndex)" class="cursor-pointer">
                    <p class="text-sm leading-relaxed">{{ subtitle.text }}</p>
                    <!-- 音译文本显示（后端生成） -->
                    <p v-if="subtitle.transliterated" 
                       class="text-xs leading-relaxed text-base-content/50 italic mt-1 pl-2 border-l-2 border-base-content/20">
                      {{ subtitle.transliterated }}
                    </p>
                  </div>
                  <div v-else class="space-y-2">
                    <textarea
                      v-model="editingText"
                      class="textarea textarea-bordered textarea-accent w-full h-20 text-sm px-3"
                      @keydown.esc="cancelEdit"
                    ></textarea>
                    <div class="flex gap-2">
                      <button @click="saveEdit(segmentIndex, subIndex)" class="btn btn-xs btn-accent">
                        💾 保存
                      </button>
                      <button @click="cancelEdit" class="btn btn-xs btn-ghost">
                        ❌ 取消
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- 下载按钮 -->
      <div class="card-actions justify-end mt-6">
        <button
          @click="downloadSubtitle"
          class="btn btn-accent btn-lg"
        >
          <span class="text-xl">💾</span>
          下载字幕
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, computed } from 'vue'

const props = defineProps({
  taskId: String,
  audioSegments: Array
})

const emit = defineEmits(['update:segments'])

const segments = ref([])
const audioPlayers = ref([])
const editingSegmentIndex = ref(-1)
const editingSubIndex = ref(-1)
const editingText = ref('')
const audioBlobUrls = ref([])
const retryLanguages = ref({})  // 每个片段的重试语言
const retryingSegments = ref({})  // 正在重试的片段

// API基础URL
const API_BASE = 'http://localhost:5002/api'

// 将 base64 音频数据转换为 Blob URL
const convertAudioSegments = () => {
  if (!props.audioSegments) return

  let totalSubtitles = 0
  let subtitlesWithTransliteration = 0

  segments.value = props.audioSegments.map((segment, index) => {
    // 将 base64 转换为 Blob
    const audioData = segment.audio_data
    if (audioData) {
      const byteCharacters = atob(audioData)
      const byteNumbers = new Array(byteCharacters.length)
      for (let i = 0; i < byteCharacters.length; i++) {
        byteNumbers[i] = byteCharacters.charCodeAt(i)
      }
      const byteArray = new Uint8Array(byteNumbers)
      const blob = new Blob([byteArray], { type: 'audio/wav' })
      const blobUrl = URL.createObjectURL(blob)
      audioBlobUrls.value.push(blobUrl)

      const detectedLang = segment.detected_language || 'unknown'
      
      // 统计音译数据
      segment.segments.forEach(sub => {
        totalSubtitles++
        if (sub.transliterated) {
          subtitlesWithTransliteration++
        }
      })
      
      // 调试信息
      console.log(`[片段 ${index + 1}] 语言: ${detectedLang}, 字幕数: ${segment.segments.length}`)
      // 检查第一条字幕
      if (segment.segments.length > 0) {
        const firstSub = segment.segments[0]
        console.log(`  第一条字幕: "${firstSub.text.substring(0, 30)}..."`)
        console.log(`  是否有音译: ${!!firstSub.transliterated}`)
        if (firstSub.transliterated) {
          console.log(`  音译内容: "${firstSub.transliterated.substring(0, 50)}..."`)
        }
      }

      return {
        audio_file: segment.audio_file,
        audioBlobUrl: blobUrl,
        segment_start_ms: segment.segment_start_ms || 0,
        segment_end_ms: segment.segment_end_ms || 0,
        detected_language: detectedLang,
        segments: segment.segments
      }
    }
    return segment
  })
  
  console.log(`━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━`)
  console.log(`📊 音译数据统计:`)
  console.log(`   总字幕数: ${totalSubtitles}`)
  console.log(`   有音译的: ${subtitlesWithTransliteration}`)
  console.log(`   没有音译的: ${totalSubtitles - subtitlesWithTransliteration}`)
  if (subtitlesWithTransliteration === 0) {
    console.error(`❌ 所有字幕都没有音译数据！`)
    console.error(`   原因: 您使用的是旧的识别结果（在添加音译功能之前生成的）`)
    console.error(`   解决: 重新识别音频，或点击"🔄 重试"按钮重新识别某个片段`)
  }
  console.log(`━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━`)
}

// 组件挂载时转换音频数据
onMounted(() => {
  convertAudioSegments()
})

// 组件卸载时释放 Blob URL
onUnmounted(() => {
  audioBlobUrls.value.forEach(url => {
    URL.revokeObjectURL(url)
  })
})

// 格式化时间
const formatTime = (seconds) => {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  const ms = Math.floor((seconds % 1) * 1000)
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')},${String(ms).padStart(3, '0')}`
}

// 格式化绝对时间（考虑片段起始时间）
const formatAbsoluteTime = (audioSegment, relativeSeconds) => {
  const segmentStartMs = audioSegment.segment_start_ms || 0
  const absoluteSeconds = segmentStartMs / 1000 + relativeSeconds
  return formatTime(absoluteSeconds)
}

// 判断是否正在编辑
const isEditing = (segmentIndex, subIndex) => {
  return editingSegmentIndex.value === segmentIndex && editingSubIndex.value === subIndex
}

// 开始编辑
const startEdit = (segmentIndex, subIndex) => {
  editingSegmentIndex.value = segmentIndex
  editingSubIndex.value = subIndex
  editingText.value = segments.value[segmentIndex].segments[subIndex].text
}




// 保存编辑
const saveEdit = (segmentIndex, subIndex) => {
  segments.value[segmentIndex].segments[subIndex].text = editingText.value
  emit('update:segments', segments.value)
  cancelEdit()
}

// 取消编辑
const cancelEdit = () => {
  editingSegmentIndex.value = -1
  editingSubIndex.value = -1
  editingText.value = ''
}

// 删除字幕
const deleteSubtitle = (segmentIndex, subIndex) => {
  segments.value[segmentIndex].segments.splice(subIndex, 1)
  emit('update:segments', segments.value)
}

// 重试识别片段
const retrySegment = async (segmentIndex) => {
  const segment = segments.value[segmentIndex]
  const language = retryLanguages.value[segmentIndex] || ''

  if (!segment || !segment.audio_file) {
    console.error('无法找到片段信息')
    return
  }

  // 设置重试状态
  retryingSegments.value[segmentIndex] = true

  try {
    const response = await fetch(`http://localhost:5002/api/retry-segment/${props.taskId}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        segment_file: segment.audio_file,
        language: language || null,
        segment_start_ms: segment.segment_start_ms,
        segment_end_ms: segment.segment_end_ms
      })
    })

    const result = await response.json()

    if (result.success) {
      // 更新片段数据
      segments.value[segmentIndex].segments = result.segments
      segments.value[segmentIndex].detected_language = result.detected_language
      
      // 输出调试信息
      console.log('✅ 重试成功！')
      console.log(`   检测语言: ${result.detected_language}`)
      console.log(`   字幕数量: ${result.segments.length}`)
      if (result.segments.length > 0 && result.segments[0].transliterated) {
        console.log(`   音译示例: ${result.segments[0].transliterated.substring(0, 50)}`)
      }
    } else {
      console.error(`❌ 重试失败: ${result.error}`)
    }
  } catch (error) {
    console.error('❌ 重试失败:', error)
  } finally {
    retryingSegments.value[segmentIndex] = false
  }
}

// 下载字幕
const downloadSubtitle = () => {
  // 从当前的 segments 生成 SRT 内容
  const srtContent = segmentsToSRT(segments.value)

  // 创建 Blob 并下载
  const blob = new Blob([srtContent], { type: 'text/plain;charset=utf-8' })
  const url = window.URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `subtitle_${Date.now()}.srt`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  window.URL.revokeObjectURL(url)
}

// 音频片段转 SRT 格式
const segmentsToSRT = (audioSegments) => {
  let srtIndex = 1
  const srtBlocks = []

  for (const audioSegment of audioSegments) {
    // 获取片段在原始音频中的起始时间（毫秒）
    const segmentStartMs = audioSegment.segment_start_ms || 0

    for (const segment of audioSegment.segments) {
      // Whisper 的时间戳是相对于当前片段的秒数
      // 需要加上当前片段在原始音频中的起始位置
      const absoluteStartSeconds = segmentStartMs / 1000 + segment.start
      const absoluteEndSeconds = segmentStartMs / 1000 + segment.end

      const start = formatTime(absoluteStartSeconds)
      const end = formatTime(absoluteEndSeconds)
      srtBlocks.push(`${srtIndex}\n${start} --> ${end}\n${segment.text}`)
      srtIndex++
    }
  }

  return srtBlocks.join('\n\n')
}
</script>
