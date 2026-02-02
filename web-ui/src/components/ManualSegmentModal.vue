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
  <div v-if="isOpen" class="modal modal-open">
    <div class="modal-box relative">
      <label @click="handleClose" class="btn btn-sm btn-circle absolute right-2 top-2">✕</label>
      <h3 class="text-lg font-bold mb-4">✂️ 手动添加片段</h3>
      
      <div class="form-control w-full mb-4">
        <label class="label">
          <span class="label-text">开始时间</span>
        </label>
        <input v-model="startTime" type="text" placeholder="例如: 00:01:19,347 或 12.5" class="input input-bordered w-full font-mono" />
      </div>
      
      <div class="form-control w-full mb-4">
        <label class="label">
          <span class="label-text">结束时间</span>
        </label>
        <input v-model="endTime" type="text" placeholder="例如: 00:01:21,787 或 15.0" class="input input-bordered w-full font-mono" />
      </div>
      
      <div class="form-control w-full mb-6">
        <label class="label">
          <span class="label-text">语言 (可选)</span>
        </label>
        <input v-model="language" type="text" placeholder="例如: zh, en" class="input input-bordered w-full" />
      </div>
      
      <div class="modal-action">
        <button @click="handleSubmit" class="btn btn-primary">识别片段</button>
      </div>
    </div>
  </div>
</template>
