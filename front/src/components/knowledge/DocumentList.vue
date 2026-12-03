<template>
  <div class="document-list card">
    <div class="card__head">
      <div class="card__title">
        文档列表
        <el-tag size="small" type="info" round>{{ documents.length }} 个</el-tag>
      </div>
      <el-button text size="small" :loading="loading" @click="load">
        <el-icon><Refresh /></el-icon>刷新
      </el-button>
    </div>

    <div v-loading="loading" class="card__body card__body--flush">
      <el-table v-if="documents.length" :data="documents" size="small" border>
        <el-table-column prop="doc_id" label="文档 ID" min-width="180">
          <template #default="{ row }">
            <span class="mono">{{ row.doc_id || row.id || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="name" label="文档名称" min-width="220">
          <template #default="{ row }">
            {{ row.name || row.title || row.filename || '未命名文档' }}
          </template>
        </el-table-column>
        <el-table-column prop="chunks" label="切片数" width="90" align="center">
          <template #default="{ row }">{{ row.chunks ?? row.chunk_count ?? '—' }}</template>
        </el-table-column>
        <el-table-column prop="size" label="大小" width="110" align="right">
          <template #default="{ row }">{{ formatSize(row.size) }}</template>
        </el-table-column>
        <el-table-column prop="created_at" label="上传时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="100" align="center" fixed="right">
          <template #default="{ row }">
            <el-button text size="small" type="danger" @click="remove(row)">
              <el-icon><Delete /></el-icon>删除
            </el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无知识文档" :image-size="76" />
        </template>
      </el-table>

      <el-empty v-else :description="error || '暂无知识文档，请先上传或导入'" :image-size="80" />
    </div>
  </div>
</template>

<script setup>
/** 知识文档列表：展示切片情况并支持删除。 */
import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as knowledgeApi from '@/api/knowledge'
import { errorText, formatDateTime, pickItems } from '@/utils/format'

const emit = defineEmits(['changed'])

const documents = ref([])
const loading = ref(false)
const error = ref('')

function formatSize(size) {
  const bytes = Number(size)
  if (!Number.isFinite(bytes) || bytes <= 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    documents.value = pickItems(await knowledgeApi.listDocuments())
  } catch (err) {
    documents.value = []
    error.value = '文档列表加载失败，请确认后端知识库接口已启动'
  } finally {
    loading.value = false
  }
}

async function remove(row) {
  const docId = row.doc_id || row.id
  try {
    await ElMessageBox.confirm(`确认删除文档「${row.name || row.title || docId}」？`, '删除文档', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消'
    })
  } catch {
    return
  }
  try {
    await knowledgeApi.deleteDocument(docId)
    ElMessage.success('文档已删除')
    documents.value = documents.value.filter((item) => (item.doc_id || item.id) !== docId)
    emit('changed')
  } catch (err) {
    ElMessage.error(errorText(err, '删除失败'))
  }
}

defineExpose({ load })

load()
</script>
