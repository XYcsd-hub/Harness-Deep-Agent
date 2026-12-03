/** 认证接口：注册、登录、刷新令牌、登出、当前用户。 */

import request from './request'

/** 注册新账号 */
export function register(data) {
  return request.post('/auth/register', data)
}

/** 账号密码登录 */
export function login(data) {
  return request.post('/auth/login', data)
}

/** 刷新访问令牌 */
export function refreshToken(data) {
  return request.post('/auth/refresh', data)
}

/** 退出登录 */
export function logout() {
  return request.post('/auth/logout')
}

/** 获取当前登录用户信息 */
export function getCurrentUser() {
  return request.get('/auth/me')
}
