<template>
  <div class="ticket-timeline card">
    <div class="card__head">
      <span class="card__title">处理时间线</span>
      <el-tag size="small" type="info" round>共 {{ records.length }} 条</el-tag>
    </div>

    <div v-loading="loading" class="card__body">
      <el-timeline v-if="records.length">
        <el-timeline-item
          v-for="(item, index) in records"
          :key="item.id || index"
          :timestamp="formatDateTime(item.created_at || item.time || item.timestamp)"
          :type="index === 0 ? 'primary' : 'info'"
          :hollow="index !== 0"
          placement="top"
        >
          <div class="timeline-row">
            <span class="timeline-row__title">{{ item.title || item.action || '状态更新' }}</span>
            <StatusTag v-if="item.status" category="ticket" :status="item.status" />
          </div>
          <p v-if="item.content || item.description" class="timeline-row__desc">
            {{ item.content || item.description }}
          </p>
          <p v-if="item.operator || item.operator_name" class="timeline-row__operator">
            操作人：{{ item.operator || item.operator_name }}
          </p>
        </el-timeline-item>
      </el-timeline>

      <el-empty v-else description="暂无处理记录" :image-size="76" />
    </div>
  </div>
</template>

<script setup>
/** 工单处理时间线。 */
import { computed } from 'vue'
import StatusTag from '@/components/common/StatusTag.vue'
import { formatDateTime, pickItems } from '@/utils/format'

const props = defineProps({
  records: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false }
})

const records = computed(() => pickItems(props.records))
</script>

<style scoped>
.timeline-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.timeline-row__title {
  font-size: 14px;
  font-weight: 500;
  color: var(--cs-text);
}

.timeline-row__desc {
  margin: 4px 0 0;
  font-size: 13px;
  line-height: 1.7;
  color: var(--cs-text-secondary);
  white-space: pre-wrap;
}

.timeline-row__operator {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--cs-text-muted);
}
</style>
