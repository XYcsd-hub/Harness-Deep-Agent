/** 工单管理接口。 */

import request from './request'

/** 工单列表 */
export function listTickets(params) {
  return request.get('/tickets', { params })
}

/** 新建工单 */
export function createTicket(data) {
  return request.post('/tickets', data)
}

/** 工单详情 */
export function getTicket(id) {
  return request.get(`/tickets/${id}`)
}

/** 更新工单 */
export function updateTicket(id, data) {
  return request.put(`/tickets/${id}`, data)
}

/** 分配工单 */
export function assignTicket(id, data) {
  return request.post(`/tickets/${id}/assign`, data)
}

/** 变更工单状态 */
export function updateTicketStatus(id, data) {
  return request.post(`/tickets/${id}/status`, data)
}

/** 关闭工单 */
export function closeTicket(id, data) {
  return request.post(`/tickets/${id}/close`, data || {})
}

/** 工单统计概览 */
export function getTicketStats() {
  return request.get('/tickets/stats/overview')
}
