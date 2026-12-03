<template>
  <div class="complaint-detail card">
    <div class="card__head">
      <div class="flex-center">
        <span class="card__title">投诉详情</span>
        <span class="mono text-muted">{{ complaint?.complaint_no || '—' }}</span>
      </div>
      <div class="flex-center">
        <StatusTag v-if="complaint" category="complaint" :status="complaint.status" />
        <StatusTag
          v-if="complaint?.severity"
          category="severity"
          :status="complaint.severity"
        />
        <slot name="actions" />
      </div>
    </div>

    <div v-loading="loading" class="card__body">
      <el-skeleton v-if="loading && !complaint" :rows="5" animated />

      <template v-else-if="complaint">
        <h3 class="complaint-title">{{ complaint.title || '未命名投诉' }}</h3>

        <div class="complaint-meta">
          <el-tag size="small" type="info" round>
            <el-icon><Collection /></el-icon>{{ complaint.category || 'other' }}
          </el-tag>
          <el-tag v-if="complaint.sentiment" size="small" :type="sentimentType" round>
            情绪：{{ sentimentText }}
          </el-tag>
          <span class="text-muted text-small">
            提交于 {{ formatDateTime(complaint.created_at) }}
          </span>
        </div>

        <div class="complaint-content">{{ complaint.content || '无投诉内容' }}</div>

        <div class="detail-grid mt-16">
          <div class="detail-item">
            <div class="detail-item__label">关联客户</div>
            <div class="detail-item__value">
              <router-link v-if="complaint.customer_id" :to="`/customers/${complaint.customer_id}`">
                {{ complaint.customer_name || `#${complaint.customer_id}` }}
              </router-link>
              <span v-else>—</span>
            </div>
          </div>
          <div class="detail-item">
            <div class="detail-item__label">关联订单</div>
            <div class="detail-item__value">
              <router-link v-if="complaint.order_id" :to="`/orders/${complaint.order_id}`">
                #{{ complaint.order_id }}
              </router-link>
              <span v-else>—</span>
            </div>
          </div>
          <div class="detail-item">
            <div class="detail-item__label">关联工单</div>
            <div class="detail-item__value">
              <router-link v-if="complaint.ticket_id" :to="`/tickets/${complaint.ticket_id}`">
                #{{ complaint.ticket_id }}
              </router-link>
              <span v-else>—</span>
            </div>
          </div>
          <div class="detail-item">
            <div class="detail-item__label">处理人</div>
            <div class="detail-item__value">{{ complaint.handler_name || complaint.handler_id || '—' }}</div>
          </div>
          <div class="detail-item">
            <div class="detail-item__label">处理结果</div>
            <div class="detail-item__value">{{ complaint.solution || '待处理' }}</div>
          </div>
          <div class="detail-item">
            <div class="detail-item__label">最近更新</div>
            <div class="detail-item__value">{{ formatDateTime(complaint.updated_at) }}</div>
          </div>
        </div>
      </template>

      <el-empty v-else description="投诉不存在或已被删除" :image-size="80" />
    </div>
  </div>
</template>

<script setup>
/** 投诉详情卡片。 */
import { computed } from 'vue'
import StatusTag from '@/components/common/StatusTag.vue'
import { formatDateTime } from '@/utils/format'

const props = defineProps({
  complaint: { type: Object, default: null },
  loading: { type: Boolean, default: false }
})

const SENTIMENT = {
  positive: '正面',
  neutral: '中性',
  negative: '负面',
  angry: '愤怒'
}

const sentimentText = computed(() => SENTIMENT[props.complaint?.sentiment] || props.complaint?.sentiment || '未知')

const sentimentType = computed(() => {
  const value = props.complaint?.sentiment
  if (['positive'].includes(value)) return 'success'
  if (['negative', 'angry'].includes(value)) return 'danger'
  return 'info'
})
</script>

<style scoped>
.complaint-title {
  margin: 0 0 10px;
  font-size: 17px;
  font-weight: 600;
  color: var(--cs-text);
}

.complaint-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}

.complaint-content {
  padding: 14px 16px;
  border-radius: var(--cs-radius-sm);
  background: #fafbff;
  border-left: 3px solid var(--cs-primary);
  font-size: 14px;
  line-height: 1.8;
  color: var(--cs-text-secondary);
  white-space: pre-wrap;
  word-break: break-all;
}
</style>
