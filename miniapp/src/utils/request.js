export const BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api'
let pending = 0

export function notice(title) {
  uni.showToast({ title, icon: 'none' })
}

export function getToken() {
  return uni.getStorageSync('auth_token') || ''
}

export function request(path, method = 'GET', data, label = '加载中', opts = {}) {
  if (label && ++pending === 1) {
    uni.showLoading({ title: label, mask: opts.mask === true })
  }
  const token = getToken()
  const header = {}
  if (token) header.Authorization = 'Bearer ' + token

  return new Promise((resolve, reject) => {
    uni.request({
      url: BASE_URL + path,
      method,
      data,
      header,
      timeout: 60000,
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data)
          return
        }
        if (res.statusCode === 401 && !opts.silent401) {
          uni.removeStorageSync('auth_token')
        }
        const msg =
          typeof res.data?.detail === 'string'
            ? res.data.detail
            : '请求未完成，请检查输入后重试'
        reject(Object.assign(new Error(msg), { statusCode: res.statusCode }))
      },
      fail: () => reject(new Error('连接失败，请检查后端服务和网络设置')),
      complete() {
        if (label && --pending === 0) uni.hideLoading()
      }
    })
  }).catch((error) => {
    if (!opts.silent) {
      if (opts.modal) {
        uni.showModal({
          title: '提示',
          content: error.message,
          showCancel: false
        })
      } else {
        uni.showToast({ title: error.message, icon: 'none', duration: 2600 })
      }
    }
    throw error
  })
}
