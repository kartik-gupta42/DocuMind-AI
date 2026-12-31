import { createContext, useContext } from 'react'
import { api } from '../api/client'

export const Auth = createContext(null)
export const useAuth = () => useContext(Auth)

export function authRequest(action, data) {
  return api.request({
    url: '/auth/' + action,
    method: data ? (action === 'me' ? 'patch' : 'post') : 'get',
    data,
    headers: data ? { 'X-DocuMind-CSRF': '1' } : {},
    withCredentials: true,
    timeout: 12000,
  })
}

export function authError(error, login = false) {
  const status = error.response?.status
  if (status === 401)
    return login
      ? 'Incorrect email or password.'
      : 'Your session expired. Log in again.'
  if (status === 403)
    return error.response?.data.code === 'http_403'
      ? 'Check your current password.'
      : 'Request blocked. Reopen the app from its configured address.'
  if (status === 409)
    return 'This email is unavailable. Try another email or log in.'
  if (status === 422) return 'Check your name, email and password requirements.'
  if (status === 429)
    return (
      'Too many attempts. Try again in ' +
      (Number(error.response.headers['retry-after']) || 60) +
      ' seconds.'
    )
  return 'Account service unavailable. Check your connection and try again.'
}
export function passwordError(password, confirmation) {
  if (
    !password.trim() ||
    [...password].length < 12 ||
    [...password].length > 128
  )
    return 'Use 12 to 128 characters for your password.'
  if (password !== confirmation) return 'Passwords do not match.'
  return ''
}
