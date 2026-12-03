<template>
  <div class="page">
    <div class="page__head">
      <div>
        <h2 class="page__title">物流详情</h2>
        <p class="page__desc">运单基础信息、实时轨迹与异常处理。</p>
      </div>
      <div class="page__actions">
        <el-button @click="router.push('/logistics')">
          <el-icon><Back /></el-icon>返回列表
        </el-button>
        <el-button @click="load">
          <el-icon><Refresh /></el-icon>刷新轨迹
        </el-button>
      </div>
    </div>

    <el-skeleton v-if="loading && !logistics" :rows="5" animated class="card card--pad" />

    <template v-else>
      <el-empty v-if="!logistics" description="物流单不存在">
        <el-button type="primary" @click="router.push('/logistics')">返回物流列表</el-button>
      </el-empty>

      <template v-else>
        <LogisticsAlert :logistics="logistics" @report="openReport" @call="callCarrier" />

        <div class="card">
          <div class="card__head">
            <div class="flex-center">
              <span class="card__title">运单信息</span>
              <span class="mono text-muted">{{ logistics.tracking_no }}</span>
            </div>
            <StatusTag category="logistics" :status="logistics.status" />
          </div>
          <div class="card__body">
            <div class="detail-grid">
              <div class="detail-item">
                <div class="detail-item__label">承运商</div>
                <div class="detail-item__value">{{ logistics.carrier || '—' }}</div>
              </div>
              <div class="detail-item">
                <div class="detail-item__label">承运商电话</div>
                <div class="detail-item__value">{{ logistics.carrier_phone || '—' }}</div>
              </div>
              <div class="detail-item">
                <div class="detail-item__label">关联订单</div>
                <div class="detail-item__value">
                  <router-link v-if="logistics.order_id" :to="`/orders/${logistics.order_id}`">
                    #{{ logistics.order_id }}
                  </router-link>
                  <span v-else>—</span>
                </div>
              </div>
              <div class="detail-item">
                <div class="detail-item__label">当前位置</div>
                <div class="detail-item__value">{{ logistics.current_location || '—' }}</div>
              </div>
              <div class="detail-item">
                <div class="detail-item__label">预计送达</div>
                <div class="detail-item__value">{{ formatDateTime(logistics.estimated_delivery_at) }}</div>
              </div>
              <div class="detail-item">
                <div class="detail-item__label">签收时间</div>
                <div class="detail-item__value">{{ formatDateTime(logistics.delivered_at) }}</div>
              </div>
            </div>
          </div>
        </div>

        <LogisticsTimeline
          :events="events"
          :status="logistics.status"
          :loading="loading"
          @refresh="load"
        />
      </template>
    </template>

    <el-dialog v-model="reportVisible" title="上报物流异常" width="460px">
      <el-form label-width="80px">
        <el-form-item label="运单号">
          <span class="mono">{{ logistics?.tracking_no || '—' }}</span>
        </el-form-item>
        <el-form-item label="异常类型">
          <el-select v-model="reportForm.issue_type" style="width: 100%">
            <el-option label="长时间未更新" value="stale" />
            <el-option label="包裹破损" value="damaged" />
            <el-option label="配送超时" value="delay" />
            <el-option label="丢件" value="lost" />
            <el-option label="其他" value="other" />
          </el-select>
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="reportForm.description" type="textarea" :rows="3" maxlength="200" show-word-limit />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="reportVisible = false">取消</el-button>
        <el-button type="danger" :loading="reporting" @click="submitReport">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
/** 物流详情：异常提醒 + 运单信息 + 轨迹时间线。 */
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import LogisticsAlert from '@/components/logistics/LogisticsAlert.vue'
import LogisticsTimeline from '@/components/logistics/LogisticsTimeline.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import * as logisticsApi from '@/api/logistics'
import { errorText, formatDateTime, pickItems } from '@/utils/format'

const route = useRoute()
const router = useRouter()

const logisticsId = computed(() => route.params.id)
const logistics = ref(null)
const events = ref([])
const loading = ref(false)

const reportVisible = ref(false)
const reporting = ref(false)
const reportForm = reactive({ issue_type: 'stale', description: '' })

async function load() {
  loading.value = true
  try {
    const data = await logisticsApi.getLogistics(logisticsId.value)
    logistics.value = data || null
    events.value = pickItems(data?.events || data)
  } catch {
    logistics.value = null
    events.value = []
  } finally {
    loading.value = false
  }
}

function openReport() {
  reportForm.issue_type = 'stale'
  reportForm.description = ''
  reportVisible.value = true
}

async function submitReport() {
  if (!logistics.value?.id) return
  if (!reportForm.description.trim()) {
    ElMessage.warning('请填写异常描述（后端要求必填）')
    return
  }
  reporting.value = true
  try {
    await logisticsApi.reportIssue(logistics.value.id, { ...reportForm })
    ElMessage.success('异常已上报')
    reportVisible.value = false
    load()
  } catch (error) {
    ElMessage.error(errorText(error, '上报失败'))
  } finally {
    reporting.value = false
  }
}

function callCarrier() {
  if (logistics.value?.carrier_phone) {
    window.location.href = `tel:${logistics.value.carrier_phone}`
  }
}

watch(logisticsId, load, { immediate: true })
</script>
