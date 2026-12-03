/** 投诉管理接口。 */

import request from './request'

/** 投诉列表 */
export function listComplaints(params) {
  return request.get('/complaints', { params })
}

/** 新建投诉 */
export function createComplaint(data) {
  return request.post('/complaints', data)
}

/** 投诉详情 */
export function getComplaint(id) {
  return request.get(`/complaints/${id}`)
}

/** 触发投诉智能分析（情绪/严重度/建议方案） */
export function analyzeComplaint(id) {
  return request.post(`/complaints/${id}/analyze`)
}

/** 提交投诉处理结果 */
export function handleComplaint(id, data) {
  return request.post(`/complaints/${id}/handle`, data)
}
