<template>
  <div class="page">
    <div class="page__head">
      <div>
        <h2 class="page__title">工单详情</h2>
        <p class="page__desc">工单信息、处理时间线与状态流转。</p>
      </div>
      <div class="page__actions">
        <el-button @click="router.push('/tickets')">
          <el-icon><Back /></el-icon>返回列表
        </el-button>
        <el-button @click="load">
          <el-icon><Refresh /></el-icon>刷新
        </el-button>
      </div>
    </div>

    <el-skeleton v-if="loading && !ticket" :rows="6" animated class="card card--pad" />

    <template v-else>
      <el-empty v-if="!ticket" description="工单不存在">
        <el-button type="primary" @click="router.push('/tickets')">返回工单列表</el-button>
      </el-empty>

      <template v-else>
        <TicketDetail :ticket="ticket" :loading="loading">
          <template #actions>
            <el-button size="small" @click="assignVisible = true">
              <el-icon><User /></el-icon>分配
            </el-button>
            <el-dropdown trigger="click" @command="changeStatus">
              <el-button size="small" type="primary">
                变更状态<el-icon><ArrowDown /></el-icon>
              </el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item
                    v-for="item in statusOptionsWithoutCurrent"
                    :key="item.value"
                    :command="item.value"
                  >
                    {{ item.label }}
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-button
              size="small"
              type="danger"
              plain
              :disabled="ticket.status === 'closed'"
              @click="closeTicket"
            >
              关闭工单
            </el-button>
          </template>
        </TicketDetail>

        <div class="ticket-detail__grid">
          <TicketTimeline :records="timeline" :loading="loading" />

          <div class="card">
            <div class="card__head">
              <span class="card__title">快捷操作</span>
            </div>
            <div class="card__body">
              <div class="quick-actions">
                <el-button
                  v-for="item in flowActions"
                  :key="item.value"
                  :type="item.type"
                  plain
                  class="quick-actions__item"
                  @click="changeStatus(item.value)"
                >
                  {{ item.label }}
                </el-button>
              </div>

              <el-divider />

              <div class="related-links">
                <router-link v-if="ticket.customer_id" :to="`/customers/${ticket.customer_id}`">
                  <el-icon><User /></el-icon>查看客户画像
                </router-link>
                <router-link v-if="ticket.order_id" :to="`/orders/${ticket.order_id}`">
                  <el-icon><Goods /></el-icon>查看关联订单
                </router-link>
                <router-link to="/monitor/events">
                  <el-icon><Connection /></el-icon>在事件追踪中查看
                </router-link>
              </div>
            </div>
          </div>
        </div>
      </template>
    </template>

    <TicketAssignDialog v-model="assignVisible" :ticket="ticket" @assigned="onAssigned" />
  </div>
</template>

<script setup>
/** 工单详情：信息 + 时间线 + 分配/状态流转/关闭。 */
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import TicketDetail from '@/components/ticket/TicketDetail.vue'
import TicketTimeline from '@/components/ticket/TicketTimeline.vue'
import TicketAssignDialog from '@/components/ticket/TicketAssignDialog.vue'
import * as ticketApi from '@/api/ticket'
import { TICKET_STATUS_OPTIONS } from '@/utils/constants'
import { errorText, pickItems } from '@/utils/format'

const route = useRoute()
const router = useRouter()

const ticketId = computed(() => route.params.id)
const ticket = ref(null)
const loading = ref(false)
const assignVisible = ref(false)

/** 与后端 ticket_service._ALLOWED_TRANSITIONS 保持一致 */
const ALLOWED_TRANSITIONS = {
  open: ['assigned', 'in_progress', 'pending_customer', 'resolved', 'closed'],
  assigned: ['open', 'in_progress', 'pending_customer', 'resolved', 'closed'],
  in_progress: ['pending_customer', 'resolved', 'closed'],
  pending_customer: ['in_progress', 'resolved', 'closed'],
  resolved: ['closed', 'in_progress'],
  closed: []
}

const statusOptionsWithoutCurrent = computed(() => {
  const allowed = ALLOWED_TRANSITIONS[ticket.value?.status] || []
  return TICKET_STATUS_OPTIONS.filter(
    (item) => item.value !== ticket.value?.status && allowed.includes(item.value)
  )
})

const flowActions = computed(() => {
  const allowed = ALLOWED_TRANSITIONS[ticket.value?.status] || []
  return [
    { label: '标记已分配', value: 'assigned', type: 'warning' },
    { label: '开始处理', value: 'in_progress', type: 'primary' },
    { label: '等待客户反馈', value: 'pending_customer', type: 'warning' },
    { label: '标记已解决', value: 'resolved', type: 'success' },
    { label: '关闭工单', value: 'closed', type: 'info' }
  ].filter((item) => allowed.includes(item.value))
})

/** 优先使用后端返回的 timeline/history，其次用时间字段拼装 */
const timeline = computed(() => {
  const value = ticket.value
  if (!value) return []
  const records = pickItems(value.timeline || value.history || value.events || [])
  if (records.length) return records
  const list = []
  if (value.created_at) {
    list.push({ title: '工单创建', status: 'open', created_at: value.created_at, operator: value.creator_name })
  }
  if (value.assignee_id) {
    list.push({
      title: `分配给 ${value.assignee_name || `#${value.assignee_id}`}`,
      status: 'assigned',
      created_at: value.updated_at || value.created_at
    })
  }
  if (value.resolved_at) {
    list.push({ title: '问题已解决', status: 'resolved', created_at: value.resolved_at })
  }
  if (value.closed_at) {
    list.push({ title: '工单关闭', status: 'closed', created_at: value.closed_at })
  }
  return list
})

async function load() {
  loading.value = true
  try {
    ticket.value = await ticketApi.getTicket(ticketId.value)
  } catch {
    ticket.value = null
  } finally {
    loading.value = false
  }
}

async function changeStatus(status) {
  if (!ticket.value?.id || status === ticket.value.status) return
  try {
    await ticketApi.updateTicketStatus(ticket.value.id, {
      status,
      remark: `客服后台将状态变更为 ${status}`
    })
    ElMessage.success('状态已更新')
    load()
  } catch (error) {
    ElMessage.error(errorText(error, '状态更新失败'))
  }
}

async function closeTicket() {
  try {
    await ElMessageBox.confirm('确认关闭该工单？关闭后不可继续流转。', '关闭工单', {
      type: 'warning',
      confirmButtonText: '关闭',
      cancelButtonText: '取消'
    })
  } catch {
    return
  }
  try {
    await ticketApi.closeTicket(ticket.value.id)
    ElMessage.success('工单已关闭')
    load()
  } catch (error) {
    ElMessage.error(errorText(error, '关闭失败'))
  }
}

function onAssigned() {
  load()
}

watch(ticketId, load, { immediate: true })
</script>

<style scoped>
.ticket-detail__grid {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.quick-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.quick-actions__item {
  margin-left: 0 !important;
}

.related-links {
  display: flex;
  flex-direction: column;
  gap: 10px;
  font-size: 13px;
}

.related-links a {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

@media (max-width: 1024px) {
  .ticket-detail__grid {
    grid-template-columns: 1fr;
  }
}
</style>
