<template>
  <div class="page">
    <div class="page__head">
      <div>
        <h2 class="page__title">投诉详情</h2>
        <p class="page__desc">投诉内容、智能分析结果与处理记录。</p>
      </div>
      <div class="page__actions">
        <el-button @click="router.push('/complaints')">
          <el-icon><Back /></el-icon>返回列表
        </el-button>
        <el-button :loading="analyzing" @click="analyze">
          <el-icon><MagicStick /></el-icon>智能分析
        </el-button>
        <el-button type="primary" @click="openHandle">
          <el-icon><Select /></el-icon>处理投诉
        </el-button>
      </div>
    </div>

    <el-skeleton v-if="loading && !complaint" :rows="6" animated class="card card--pad" />

    <template v-else>
      <el-empty v-if="!complaint" description="投诉不存在">
        <el-button type="primary" @click="router.push('/complaints')">返回投诉列表</el-button>
      </el-empty>

      <div v-else class="complaint-detail__grid">
        <ComplaintDetail :complaint="complaint" :loading="loading" />

        <div class="complaint-detail__side">
          <ComplaintAnalysis
            :analysis="complaint.analysis"
            :sentiment="complaint.sentiment"
            :severity="complaint.severity"
            :loading="analyzing"
            @analyze="analyze"
          />

          <div class="card">
            <div class="card__head">
              <span class="card__title">处理记录</span>
            </div>
            <div class="card__body">
              <el-timeline>
                <el-timeline-item :timestamp="formatDateTime(complaint.created_at)" placement="top">
                  客户提交投诉
                </el-timeline-item>
                <el-timeline-item
                  v-if="complaint.solution"
                  :timestamp="formatDateTime(complaint.updated_at)"
                  type="success"
                  placement="top"
                >
                  客服已处理：{{ complaint.solution }}
                </el-timeline-item>
                <el-timeline-item v-else :timestamp="formatDateTime(complaint.updated_at)" placement="top">
                  等待处理中
                </el-timeline-item>
              </el-timeline>
            </div>
          </div>
        </div>
      </div>
    </template>

    <el-dialog v-model="handleVisible" title="处理投诉" width="520px">
      <el-form :model="handleForm" label-width="90px">
        <el-form-item label="处理状态">
          <el-select v-model="handleForm.status" style="width: 100%">
            <el-option label="处理中" value="processing" />
            <el-option label="已解决" value="resolved" />
            <el-option label="已关闭" value="closed" />
          </el-select>
        </el-form-item>
        <el-form-item label="解决方案">
          <el-input
            v-model="handleForm.solution"
            type="textarea"
            :rows="4"
            maxlength="500"
            show-word-limit
            placeholder="记录补偿方案、沟通结果等"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="handleVisible = false">取消</el-button>
        <el-button type="primary" :loading="handling" @click="submitHandle">提交处理</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
/** 投诉详情：信息卡片 + 分析结果 + 处理提交。 */
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import ComplaintDetail from '@/components/complaint/ComplaintDetail.vue'
import ComplaintAnalysis from '@/components/complaint/ComplaintAnalysis.vue'
import * as complaintApi from '@/api/complaint'
import { errorText, formatDateTime } from '@/utils/format'

const route = useRoute()
const router = useRouter()

const complaintId = computed(() => route.params.id)
const complaint = ref(null)
const loading = ref(false)
const analyzing = ref(false)
const handleVisible = ref(false)
const handling = ref(false)
const handleForm = reactive({ status: 'resolved', solution: '' })

async function load() {
  loading.value = true
  try {
    complaint.value = await complaintApi.getComplaint(complaintId.value)
  } catch {
    complaint.value = null
  } finally {
    loading.value = false
  }
}

async function analyze() {
  if (!complaintId.value) return
  analyzing.value = true
  try {
    const data = await complaintApi.analyzeComplaint(complaintId.value)
    if (data && complaint.value) {
      complaint.value = {
        ...complaint.value,
        analysis: data.analysis || data,
        sentiment: data.sentiment || complaint.value.sentiment,
        severity: data.severity || complaint.value.severity
      }
    }
    ElMessage.success('分析完成')
    load()
  } catch (error) {
    ElMessage.error(errorText(error, '分析失败，请确认 LLM 服务可用'))
  } finally {
    analyzing.value = false
  }
}

function openHandle() {
  handleForm.status = complaint.value?.status === 'open' ? 'processing' : 'resolved'
  handleForm.solution = complaint.value?.solution || ''
  handleVisible.value = true
}

async function submitHandle() {
  if (!handleForm.solution.trim()) {
    ElMessage.warning('请填写解决方案')
    return
  }
  handling.value = true
  try {
    await complaintApi.handleComplaint(complaintId.value, { ...handleForm })
    ElMessage.success('处理结果已提交')
    handleVisible.value = false
    load()
  } catch (error) {
    ElMessage.error(errorText(error, '提交失败'))
  } finally {
    handling.value = false
  }
}

watch(complaintId, load, { immediate: true })
</script>

<style scoped>
.complaint-detail__grid {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.complaint-detail__side {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

@media (max-width: 1100px) {
  .complaint-detail__grid {
    grid-template-columns: 1fr;
  }
}
</style>
