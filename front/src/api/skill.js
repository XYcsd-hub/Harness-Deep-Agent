/** 技能管理接口。 */

import request from './request'

/** 技能列表 */
export function listSkills() {
  return request.get('/skills')
}

/** 技能详情 */
export function getSkill(name) {
  return request.get(`/skills/${name}`)
}

/** 重新加载技能目录 */
export function reloadSkills() {
  return request.post('/skills/reload')
}
