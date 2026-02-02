<script setup>
import { ref } from 'vue'

const props = defineProps({
  isOpen: Boolean
})

const emit = defineEmits(['close', 'submit'])

const startTime = ref('')
const endTime = ref('')
const language = ref('')
const isProcessing = ref(false)

// 解析时间戳为秒数
// 支持格式:
// 1. 纯数字: 12.5 -> 12.5
// 2. SRT格式: 00:01:19,347 -> 79.347
// 3. 冒号分隔: 01:19,347 -> 79.347
const parseTimestamp = (timeStr) => {
    if (!timeStr) return null
    timeStr = timeStr.trim()
    
    // 如果是纯数字
    if (/^\d+(\.\d+)?$/.test(timeStr)) {
        return parseFloat(timeStr)
    }
    
    // 处理冒号分隔格式
    try {
        // 将逗号替换为点（处理毫秒）
        const normalized = timeStr.replace(',', '.')
        const parts = normalized.split(':')
        
        let seconds = 0
        if (parts.length === 3) {
            // HH:MM:SS.mmm
            seconds += parseInt(parts[0]) * 3600
            seconds += parseInt(parts[1]) * 60
            seconds += parseFloat(parts[2])
        } else if (parts.length === 2) {
             // MM:SS.mmm
            seconds += parseInt(parts[0]) * 60
            seconds += parseFloat(parts[1])
        } else {
            return null
        }
        
        return seconds
    } catch (e) {
        return null
    }
}

const handleSubmit = async () => {
    if (!startTime.value || !endTime.value) {
        alert('请输入开始和结束时间')
        return
    }
    
    const startSeconds = parseTimestamp(startTime.value)
    const endSeconds = parseTimestamp(endTime.value)
    
    if (startSeconds === null || endSeconds === null) {
        alert('时间格式不正确！\n支持格式：\n1. SRT时间戳 (00:01:19,347)\n2. 分:秒 (01:19.347)\n3. 纯秒数 (79.347)')
        return
    }
    
    if (startSeconds >= endSeconds) {
        alert('开始时间必须小于结束时间')
        return
    }

    emit('submit', {
        start: startSeconds,
        end: endSeconds,
        language: language.value
    })
    
    // reset form
    startTime.value = ''
    endTime.value = ''
    language.value = ''
}

const handleClose = () => {
    emit('close')
}

</script>

<template>
  <div v-if="isOpen" class="modal modal-open animate-in fade-in duration-200">
    <div class="modal-box relative max-w-lg p-0 overflow-hidden rounded-2xl shadow-2xl">
      <!-- Modal Header -->
      <div class="bg-primary/5 p-6 border-b border-base-200">
        <button @click="handleClose" class="btn btn-sm btn-circle btn-ghost absolute right-4 top-4">✕</button>
        <h3 class="text-xl font-bold flex items-center gap-2">
          <span>✂️</span>
          手动识别片段
        </h3>
        <p class="text-base-content/60 text-sm mt-1">精确指定时间范围进行语音识别</p>
      </div>
      
      <!-- Modal Body -->
      <div class="p-8 space-y-6">
        <div class="grid grid-cols-2 gap-6">
          <div class="form-control w-full">
            <label class="label">
              <span class="label-text font-medium">开始时间</span>
            </label>
            <input v-model="startTime" type="text" placeholder="00:01:19,347" class="input input-bordered focus:input-primary w-full" />
          </div>
          
          <div class="form-control w-full">
            <label class="label">
              <span class="label-text font-medium">结束时间</span>
            </label>
            <input v-model="endTime" type="text" placeholder="00:01:21,787" class="input input-bordered focus:input-primary w-full" />
          </div>
        </div>
        
        <div class="form-control w-full">
          <label class="label">
            <span class="label-text font-medium">识别语言 (可选)</span>
          </label>
          <input v-model="language" type="text" placeholder="例如: zh, en, ja" class="input input-bordered focus:input-primary w-full" />
          <label class="label">
            <span class="label-text-alt text-base-content/40">留空将自动检测语言</span>
          </label>
        </div>

        <div class="p-4 bg-base-200/50 rounded-xl space-y-2">
          <p class="text-xs font-bold uppercase tracking-wider opacity-40">支持格式示例</p>
          <div class="grid grid-cols-2 gap-2 text-xs opacity-70">
            <span>SRT: 00:01:19,347</span>
            <span>分秒: 01:19.347</span>
            <span>秒数: 79.347</span>
          </div>
        </div>
      </div>
      
      <!-- Modal Footer -->
      <div class="p-6 border-t border-base-200 flex justify-end gap-3 bg-base-50/30">
        <button @click="handleClose" class="btn btn-ghost px-6">取消</button>
        <button @click="handleSubmit" class="btn btn-primary px-8 shadow-lg shadow-primary/20">开始识别</button>
      </div>
    </div>
    <div class="modal-backdrop bg-black/60 backdrop-blur-sm" @click="handleClose"></div>
  </div>
</template>


