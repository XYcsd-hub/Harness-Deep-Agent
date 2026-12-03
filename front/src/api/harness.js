/** Harness 管理接口（Runtime / 生命周期 / 工具 / 权限 / 记忆 / 技能 / 事件 / 状态）。 */

import request from './request'

/** Harness 总览 */
export function getOverview() {
  return request.get('/harness/overview')
}

/** Runtime 运行时状态（config 可传 { silent: true } 关闭全局错误提示） */
export function getRuntime(config = {}) {
  return request.get('/harness/runtime', { timeout: 8000, ...config })
}

/** 生命周期状态 */
export function getLifecycle() {
  return request.get('/harness/lifecycle')
}

/** 工具注册表 */
export function getTools() {
  return request.get('/harness/tools')
}

/** 权限策略快照 */
export function getPermissions() {
  return request.get('/harness/permissions')
}

/** 记忆快照 */
export function getMemory() {
  return request.get('/harness/memory')
}

/** 技能列表 */
export function getSkills() {
  return request.get('/harness/skills')
}

/** 近期事件 */
export function getEvents(params) {
  return request.get('/harness/events', { params })
}

/** 状态与检查点 */
export function getState() {
  return request.get('/harness/state')
}
